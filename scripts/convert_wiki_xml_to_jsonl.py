"""Convert Wikipedia XML dump pages into JSONL documents.

This is a lightweight converter for MVP ingestion:
- reads MediaWiki XML dump (plain .xml)
- filters redirect/non-article pages
- keeps pages likely related to sports using title/category keyword matching
- writes JSONL records suitable for import_documents_jsonl.py
"""

from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

SPORTS_KEYWORDS = {
    # Korean
    "축구",
    "야구",
    "농구",
    "배구",
    "테니스",
    "골프",
    "하키",
    "스포츠",
    "올림픽",
    "리그",
    "선수",
    "경기",
    "클럽",
    # English
    "football",
    "soccer",
    "baseball",
    "basketball",
    "volleyball",
    "tennis",
    "golf",
    "hockey",
    "sport",
    "olympic",
    "league",
    "player",
    "athlete",
    "club",
    "tournament",
}

CATEGORY_PATTERN = re.compile(r"\[\[Category:([^\]|]+)")
FILE_PATTERN = re.compile(r"\[\[(?:File|Image):[^\]]+\]\]", re.IGNORECASE)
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
    return [m.strip() for m in CATEGORY_PATTERN.findall(wikitext)]


def is_noise_title(title: str) -> bool:
    return any(pattern.match(title) for pattern in NOISE_TITLE_PATTERNS)


def looks_sports_related(title: str, categories: list[str], wikitext: str) -> bool:
    bag = f"{title} {' '.join(categories)} {wikitext[:2000]}".lower()
    return any(keyword.lower() in bag for keyword in SPORTS_KEYWORDS)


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


def infer_doc_type(title: str, categories: list[str]) -> str:
    bag = f"{title} {' '.join(categories)}".lower()
    if any(k in bag for k in ["선수", "player", "athlete"]):
        return "player"
    if any(k in bag for k in ["클럽", "club", "fc", "team"]):
        return "team"
    if any(k in bag for k in ["리그", "league", "컵", "cup", "대회", "tournament"]):
        return "competition"
    return "article"


def page_to_record(page: ET.Element, min_body_length: int) -> tuple[dict | None, str | None]:
    title = child_text(page, "title").strip()
    ns = child_text(page, "ns").strip()
    if ns and ns != "0":
        return None, "non_main_ns"

    wikitext = find_revision_text(page)
    if not wikitext:
        return None, "short_body"

    if "#REDIRECT" in wikitext.upper():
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
            "url": None,
            "doc_type": infer_doc_type(title, categories),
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
