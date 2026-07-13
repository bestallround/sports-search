"""Lightweight field extraction for player/team cards (prototype).

Parses Korean wiki-like snippets with simple regex heuristics.
Not a full NER pipeline — good enough for demo card enrichment.
"""

from __future__ import annotations

import re

from sports_search.models.schemas import SearchResultItem

POSITION_MAP = {
    "공격수": "FW",
    "스트라이커": "FW",
    "미드필더": "MF",
    "수비수": "DF",
    "센터백": "CB",
    "골키퍼": "GK",
    "윙어": "FW",
}

NATIONALITY_PATTERN = re.compile(
    r"(대한민국|한국|아르헨티나|잉글랜드|스페인|브라질|프랑스|독일|포르투갈|일본|중국)"
    r"(?:의)?"
)
TEAM_BEFORE_ESEO = re.compile(r"([가-힣A-Za-z0-9 ·]{2,50}?)\s*에서")
TEAM_AS_CLUB = re.compile(
    r"(?:선수|골키퍼|공격수|스트라이커|미드필더|수비수|센터백|윙어)?로\s+"
    r"([가-힣A-Za-z0-9][가-힣A-Za-z0-9 ·]{1,30}?)(?:와|과|에서)"
)
TEAM_NOISE_PREFIX = re.compile(
    r"^(?:프리미어리그|라리가|세리에\s?A|분데스리가|리그\s?1|"
    r"스페인\s*프로축구\s*(?:1부\s*)?리그|잉글랜드|스페인|프랑스|독일|이탈리아)\s+"
)
TEAM_BAD_TOKENS = ("선수", "대표팀", "활약", "소속")
LEAGUE_PATTERN = re.compile(
    r"(프리미어리그|라리가|세리에\s?A|분데스리가|리그\s?1|K리그|KBO(?:\s?리그)?|"
    r"NBA|MLB|UEFA\s?챔피언스리그|챔피언스리그)"
)
COUNTRY_PATTERN = re.compile(r"(잉글랜드|스페인|이탈리아|독일|프랑스|대한민국|한국|미국|일본)")
CITY_PATTERN = re.compile(r"([가-힣A-Za-z]+)을 연고")


def enrich_card_fields(item: SearchResultItem) -> dict:
    """Build card fields from existing item fields + snippet heuristics."""
    fields = dict(item.fields) if item.fields else {}
    text = f"{item.title} {item.snippet}"

    if item.doc_type == "player":
        fields.setdefault("doc_type", "player")
        if "nationality" not in fields:
            nationality = _first(NATIONALITY_PATTERN, text)
            if nationality:
                fields["nationality"] = "대한민국" if nationality == "한국" else nationality
        if "team" not in fields:
            team = _extract_team(text)
            if team:
                fields["team"] = team
        if "position" not in fields:
            for ko, code in POSITION_MAP.items():
                if ko in text:
                    fields["position"] = code
                    break
        if "league" not in fields:
            league = _first(LEAGUE_PATTERN, text)
            if league:
                fields["league"] = league.replace(" ", "")

    elif item.doc_type == "team":
        fields.setdefault("doc_type", "team")
        if "league" not in fields:
            league = _first(LEAGUE_PATTERN, text)
            if league:
                fields["league"] = league.replace(" ", "")
        if "country" not in fields:
            country = _first(COUNTRY_PATTERN, text)
            if country:
                fields["country"] = "대한민국" if country == "한국" else country
        if "city" not in fields:
            city = _first(CITY_PATTERN, text)
            if city:
                fields["city"] = city

    elif item.doc_type in {"league", "competition"}:
        fields.setdefault("doc_type", item.doc_type)
        if "country" not in fields:
            country = _first(COUNTRY_PATTERN, text)
            if country:
                fields["country"] = "대한민국" if country == "한국" else country
        if "sport" not in fields and "축구" in text:
            fields["sport"] = "축구"
        if "sport" not in fields and ("야구" in text or "KBO" in text):
            fields["sport"] = "야구"

    elif item.doc_type == "match":
        # Match fields are already provided by EntitySearchService mock.
        pass

    else:
        if item.doc_type and "doc_type" not in fields:
            fields["doc_type"] = item.doc_type

    return fields


def _extract_team(text: str) -> str | None:
    for pattern in (TEAM_AS_CLUB, TEAM_BEFORE_ESEO):
        match = pattern.search(text)
        if not match:
            continue
        candidate = match.group(1).strip()
        candidate = re.split(r"[와과]", candidate, maxsplit=1)[0].strip()
        for _ in range(3):
            cleaned = TEAM_NOISE_PREFIX.sub("", candidate).strip()
            if cleaned == candidate:
                break
            candidate = cleaned
        tokens = [t for t in candidate.split() if t and t not in TEAM_BAD_TOKENS]
        # Drop trailing descriptive Korean particles/words.
        tokens = [t for t in tokens if not t.endswith("로") and t != "축구"]
        if not tokens:
            continue
        team = " ".join(tokens[-4:])
        if any(bad in team for bad in TEAM_BAD_TOKENS):
            continue
        return team
    return None


def _first(pattern: re.Pattern[str], text: str) -> str | None:
    match = pattern.search(text)
    return match.group(1) if match else None
