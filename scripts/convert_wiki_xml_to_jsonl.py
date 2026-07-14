"""Convert Wikipedia XML dump pages into JSONL documents.

This is a lightweight converter for MVP ingestion:
- reads MediaWiki XML dump (plain .xml)
- filters redirect/non-article pages
- keeps sports-related pages using Korean/English category + template signals
- writes JSONL records suitable for import_documents_jsonl.py
"""

from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

# Prefer category/title/template signals over weak body keyword matches.
SPORT_NAMES = (
    "축구",
    "야구",
    "농구",
    "배구",
    "테니스",
    "골프",
    "하키",
    "피겨",
    "수영",
    "육상",
    "배드민턴",
    "탁구",
    "씨름",
    "유도",
    "태권도",
    "권투",
    "복싱",
    "사이클",
    "스키",
    "스케이트",
    "핸드볼",
    "럭비",
    "크리켓",
    "레슬링",
    "양궁",
    "체조",
    "수구",
    "펜싱",
    "사격",
    "조정",
    "e스포츠",
    "이스포츠",
    "모터스포츠",
    "football",
    "soccer",
    "baseball",
    "basketball",
    "volleyball",
    "tennis",
    "golf",
    "hockey",
)

TITLE_SPORTS_HINTS = (
    "축구",
    "야구",
    "농구",
    "배구",
    "올림픽",
    "월드컵",
    "프리미어리그",
    "K리그",
    "KBO",
    "NBA",
    "MLB",
    "피겨",
    "수영",
    "육상",
)

# Soft/noisy category fragments that should not count as sports signal.
EXCLUDE_CATEGORY_HINTS = (
    "고등학교",
    "대학교",
    "전수학교",
    "개최 도시",
    "자동차",
    "기상",
    "비디오 게임",
    "게임",
    "학교",
    "고대 올림픽",
    "철도역",
    "전철역",
    "지하철",
)

# Primary non-sports identity: keep only when a sports infobox template is present.
NON_SPORTS_PRIMARY_HINTS = (
    "대통령",
    "황제",
    "정치인",
    "만화가",
    "가수",
    "배우",
    "작곡가",
    "소설가",
    "시인",
    "철학자",
    "수학자",
    "과학자",
    "장군",
    "군인",
    "범죄인",
    "기업인",
    "회사 설립자",
)

SPORTS_TEMPLATE_PATTERN = re.compile(
    r"\{\{\s*(?:"
    r"축구\s*선수\s*정보|야구\s*선수\s*정보|농구\s*선수\s*정보|배구\s*선수\s*정보|"
    r"골프\s*선수\s*정보|테니스\s*선수\s*정보|수영\s*선수\s*정보|"
    r"선수\s*정보|스포츠인\s*정보|"
    r"축구\s*클럽\s*정보|야구\s*팀\s*정보|"
    r"infobox\s*(?:football|baseball|basketball|sport|athlete|club)"
    r")",
    re.IGNORECASE,
)

# Korean wiki uses [[분류:...]], English dumps use [[Category:...]].
CATEGORY_PATTERN = re.compile(r"\[\[(?:분류|Category)\s*:\s*([^\]|#]+)", re.IGNORECASE)
FILE_PATTERN = re.compile(r"\[\[(?:File|Image|파일|그림):[^\]]+\]\]", re.IGNORECASE)
REF_PATTERN = re.compile(r"<ref[^>]*>.*?</ref>", re.IGNORECASE | re.DOTALL)
TAG_PATTERN = re.compile(r"<[^>]+>")
TEMPLATE_PATTERN = re.compile(r"\{\{[^{}]*\}\}")
LINK_PATTERN = re.compile(r"\[\[(?:[^\]|]+\|)?([^\]]+)\]\]")
HEADING_PATTERN = re.compile(r"=+\s*(.*?)\s*=+")
WS_PATTERN = re.compile(r"\s+")

# Calendar/year/list-style pages that pollute sports search results.
NOISE_TITLE_PATTERNS = (
    re.compile(r"^\d+월 \d+일$"),
    re.compile(r"^\d+년$"),
    re.compile(r"^\d+세기$"),
    re.compile(r"^\d+년대$"),
    re.compile(r".+ 목록$"),
    re.compile(r".+ 동음이의$"),
    re.compile(r"^\d+월$"),
    re.compile(r".+역(\s*\([^)]*\))?$"),  # subway/rail stations
    re.compile(r"^FC$"),
)


@dataclass
class ConvertStats:
    total_pages: int = 0
    kept_pages: int = 0
    skipped_redirect: int = 0
    skipped_non_main_ns: int = 0
    skipped_noise_title: int = 0
    skipped_non_sports: int = 0
    skipped_short_body: int = 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Convert Wikipedia XML dump to JSONL")
    parser.add_argument("--input", required=True, help="Path to wiki XML dump file")
    parser.add_argument("--output", required=True, help="Output JSONL path")
    parser.add_argument(
        "--max-pages",
        type=int,
        default=0,
        help="Maximum pages to process (0 means unlimited)",
    )
    parser.add_argument(
        "--min-body-length",
        type=int,
        default=40,
        help="Minimum cleaned body length to keep a record (default: 40)",
    )
    return parser.parse_args()


def local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def child_text(parent: ET.Element, name: str) -> str:
    for child in list(parent):
        if local_name(child.tag) == name:
            return child.text or ""
    return ""


def find_revision_text(page: ET.Element) -> str:
    for child in list(page):
        if local_name(child.tag) != "revision":
            continue
        for rev_child in list(child):
            if local_name(rev_child.tag) == "text":
                return rev_child.text or ""
    return ""


def extract_categories(wikitext: str) -> list[str]:
    return [m.strip() for m in CATEGORY_PATTERN.findall(wikitext) if m.strip()]


def is_noise_title(title: str) -> bool:
    return any(pattern.match(title) for pattern in NOISE_TITLE_PATTERNS)


def _category_excluded(category: str) -> bool:
    return any(hint in category for hint in EXCLUDE_CATEGORY_HINTS)


def _has_non_sports_primary(categories: list[str]) -> bool:
    return any(any(hint in cat for hint in NON_SPORTS_PRIMARY_HINTS) for cat in categories)


def _category_is_strong_sports(category: str) -> bool:
    if _category_excluded(category):
        return False

    # Player categories must include an actual sport name (avoid "참가 선수" alone).
    if "선수" in category and "선수권" not in category:
        if any(sport in category for sport in SPORT_NAMES):
            return True
        return any(
            marker in category
            for marker in (
                "KBO",
                "MLB",
                "NBA",
                "K리그",
                "프리미어",
                "프로 야구",
                "프로 축구",
                "LPGA",
                "PGA",
                "국가대표",
            )
        )

    # Club/team categories
    if any(k in category for k in ("클럽", "구단")):
        return any(sport in category for sport in SPORT_NAMES) or "스포츠" in category

    # League / competition categories (avoid substring traps like 리그베다 / 프리그)
    if _looks_like_league_category(category):
        return True
    if any(k in category for k in ("월드컵", "선수권", "컵 대회", "토너먼트")):
        return True

    # Governing bodies / sport topic categories
    if any(k in category for k in ("스포츠 단체", "스포츠 행정", "스포츠 기구", "스포츠 연맹")):
        return True
    if any(sport in category for sport in SPORT_NAMES) and any(
        k in category for k in ("단체", "협회", "위원회", "기구", "연맹")
    ):
        # Officer roles (회장/총재) are not sports articles by themselves.
        if any(k in category for k in ("회장", "총재", "감독", "코치")):
            return False
        return True
    if any(category.endswith(f"의 {sport}") or category == sport for sport in SPORT_NAMES):
        return True

    # Explicit sport taxonomy pages
    if category in {"스포츠", "올림픽", "동계 올림픽", "하계 올림픽"}:
        return True

    return False


def _looks_like_league_category(category: str) -> bool:
    # Require sports/league context — avoid 아이비 리그 / 프리그 / 리그베다.
    return bool(
        re.search(
            r"(축구|야구|농구|배구|골프|하키|스포츠|프로|메이저|마이너|프리미어|KBO|K리그|1부|2부).{0,12}리그",
            category,
        )
    )

def _title_has_sports_hint(title: str) -> bool:
    core = re.sub(r"\s*\([^)]*\)\s*", " ", title).strip().lower()
    tokens = {t for t in re.split(r"[\s/·_-]+", core) if t}
    # Administrative districts often embed sport substrings (수영구, 시부야구).
    is_district = core.endswith(("구", "군", "시", "동", "면", "읍", "현"))

    for hint in TITLE_SPORTS_HINTS:
        h = hint.lower()
        if h in tokens:
            return True
        if len(h) < 3 or h not in core:
            continue
        if is_district and h in {"수영", "야구", "축구", "농구", "배구", "육상"}:
            continue
        return True

    # Org titles like 한국야구위원회
    if not is_district and any(sport in core for sport in ("야구", "축구", "농구", "배구")):
        if any(k in core for k in ("위원회", "협회", "연맹", "리그", "대회", "선수권")):
            return True
    return False


def looks_sports_related(title: str, categories: list[str], wikitext: str) -> bool:
    has_template = bool(SPORTS_TEMPLATE_PATTERN.search(wikitext[:4000]))
    # Politicians/emperors/artists with a weak sports category need a real sports infobox.
    if _has_non_sports_primary(categories) and not has_template:
        return False

    if any(_category_is_strong_sports(cat) for cat in categories):
        return True
    if has_template:
        return True
    if _title_has_sports_hint(title):
        return True
    if re.search(r"(?:^|\s)FC(?:\s|$)", title) and title.strip() != "FC":
        return True
    return False


def clean_wikitext(wikitext: str) -> str:
    text = wikitext
    text = REF_PATTERN.sub(" ", text)
    text = FILE_PATTERN.sub(" ", text)

    # Remove simple templates iteratively.
    for _ in range(3):
        new_text = TEMPLATE_PATTERN.sub(" ", text)
        if new_text == text:
            break
        text = new_text

    text = HEADING_PATTERN.sub(r" \1 ", text)
    text = LINK_PATTERN.sub(r"\1", text)
    text = TAG_PATTERN.sub(" ", text)
    text = text.replace("'''", " ").replace("''", " ")
    text = text.replace("[[", " ").replace("]]", " ")
    text = text.replace("{{", " ").replace("}}", " ")
    text = WS_PATTERN.sub(" ", text).strip()
    return text


def infer_doc_type(title: str, categories: list[str], wikitext: str) -> str:
    cats = [c for c in categories if not _category_excluded(c)]
    cats_text = " ".join(cats)
    head = wikitext[:2500]
    template_hit = SPORTS_TEMPLATE_PATTERN.search(head)

    if any("선수" in c and "선수권" not in c for c in cats) or (
        template_hit and "선수" in template_hit.group(0)
    ):
        return "player"

    if (
        any(any(k in c for k in ("클럽", "구단")) for c in cats)
        or re.search(r"\bFC\b|FC$", title)
        or (template_hit and any(k in template_hit.group(0) for k in ("클럽", "팀", "club")))
    ):
        return "team"

    if any(_looks_like_league_category(c) for c in cats) or title.endswith("리그"):
        return "league"

    if any(any(k in c for k in ("컵", "대회", "선수권", "월드컵")) for c in cats) or title in {
        "올림픽",
        "동계 올림픽",
        "하계 올림픽",
        "월드컵",
    }:
        return "competition"

    if any(sport in cats_text for sport in SPORT_NAMES):
        return "article"

    return "article"


def page_to_record(page: ET.Element, min_body_length: int) -> tuple[dict | None, str | None]:
    title = child_text(page, "title").strip()
    ns = child_text(page, "ns").strip()
    if ns and ns != "0":
        return None, "non_main_ns"

    wikitext = find_revision_text(page)
    if not wikitext:
        return None, "short_body"

    if "#REDIRECT" in wikitext.upper() or wikitext.lstrip().startswith("#넘겨주기"):
        return None, "redirect"

    if is_noise_title(title):
        return None, "noise_title"

    categories = extract_categories(wikitext)
    if not looks_sports_related(title, categories, wikitext):
        return None, "non_sports"

    cleaned = clean_wikitext(wikitext)
    if len(cleaned) < min_body_length:
        return None, "short_body"

    return (
        {
            "title": title,
            "body": cleaned,
            "url": f"https://ko.wikipedia.org/wiki/{title.replace(' ', '_')}",
            "doc_type": infer_doc_type(title, categories, wikitext),
        },
        None,
    )


def convert(input_path: Path, output_path: Path, max_pages: int, min_body_length: int) -> ConvertStats:
    stats = ConvertStats()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8") as out_fp:
        context = ET.iterparse(input_path, events=("end",))
        for _, elem in context:
            if local_name(elem.tag) != "page":
                continue

            stats.total_pages += 1
            record, skip_reason = page_to_record(elem, min_body_length)

            if record is not None:
                out_fp.write(json.dumps(record, ensure_ascii=False) + "\n")
                stats.kept_pages += 1
            elif skip_reason == "redirect":
                stats.skipped_redirect += 1
            elif skip_reason == "non_main_ns":
                stats.skipped_non_main_ns += 1
            elif skip_reason == "noise_title":
                stats.skipped_noise_title += 1
            elif skip_reason == "non_sports":
                stats.skipped_non_sports += 1
            else:
                stats.skipped_short_body += 1

            elem.clear()

            if max_pages > 0 and stats.total_pages >= max_pages:
                break

    return stats


def main() -> None:
    args = parse_args()
    input_path = Path(args.input)
    output_path = Path(args.output)

    if not input_path.exists():
        raise FileNotFoundError(f"Input XML not found: {input_path}")

    stats = convert(
        input_path=input_path,
        output_path=output_path,
        max_pages=args.max_pages,
        min_body_length=args.min_body_length,
    )

    print(f"input={input_path}")
    print(f"output={output_path}")
    print(f"total_pages={stats.total_pages}")
    print(f"kept_pages={stats.kept_pages}")
    print(f"skipped_redirect={stats.skipped_redirect}")
    print(f"skipped_non_main_ns={stats.skipped_non_main_ns}")
    print(f"skipped_noise_title={stats.skipped_noise_title}")
    print(f"skipped_non_sports={stats.skipped_non_sports}")
    print(f"skipped_short_body={stats.skipped_short_body}")


if __name__ == "__main__":
    main()
