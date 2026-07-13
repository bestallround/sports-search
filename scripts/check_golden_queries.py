"""Run golden-query checks against the local search pipeline."""

from __future__ import annotations

import argparse
import asyncio
import sys
from dataclasses import dataclass

from sports_search.db.session import async_session, init_db
from sports_search.pipeline.pipeline import SearchPipeline


@dataclass(frozen=True)
class GoldenCase:
    query: str
    expected_intents: tuple[str, ...]
    expected_card: str


# Mirrors docs/golden-queries.md (prototype v1).
GOLDEN_CASES: list[GoldenCase] = [
    GoldenCase("손흥민", ("entity_info",), "player_card"),
    GoldenCase("토트넘 지금 스코어", ("live_match",), "match_card"),
    GoldenCase("프리미어리그", ("general_article", "entity_info"), "article_card"),
    GoldenCase("김민재 최근 경기", ("recent_matches",), "match_card"),
    GoldenCase("메시", ("entity_info",), "player_card"),
    GoldenCase("KBO", ("general_article", "entity_info"), "article_card"),
    GoldenCase("올림픽", ("general_article", "entity_info"), "article_card"),
    GoldenCase("이강인", ("entity_info",), "player_card"),
    GoldenCase("UEFA 챔피언스리그", ("general_article", "entity_info"), "article_card"),
    GoldenCase("서울의 역사", ("unknown", "general_article", "entity_info"), "article_card"),
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check golden queries against search pipeline")
    parser.add_argument(
        "--min-intent-pass",
        type=int,
        default=8,
        help="Minimum intent passes required (default: 8)",
    )
    parser.add_argument(
        "--min-card-pass",
        type=int,
        default=7,
        help="Minimum top-card passes required (default: 7)",
    )
    return parser.parse_args()


async def run_checks(min_intent_pass: int, min_card_pass: int) -> int:
    await init_db()
    pipeline = SearchPipeline()

    intent_pass = 0
    card_pass = 0

    print("Golden query check")
    print("-" * 72)

    async with async_session() as session:
        for index, case in enumerate(GOLDEN_CASES, start=1):
            response = await pipeline.search(session, case.query)
            intent = response.understood.intent
            top_card = response.cards[0].type if response.cards else None
            top_title = response.cards[0].title if response.cards else None

            intent_ok = intent in case.expected_intents
            card_ok = top_card == case.expected_card
            if intent_ok:
                intent_pass += 1
            if card_ok:
                card_pass += 1

            status = "PASS" if intent_ok and card_ok else "FAIL"
            print(
                f"[{index:02d}] {status}  query={case.query!r}\n"
                f"      intent={intent} (expected={list(case.expected_intents)})\n"
                f"      top_card={top_card} (expected={case.expected_card})\n"
                f"      top_title={top_title}\n"
                f"      route={response.meta.route} sources={response.meta.sources}"
            )

    total = len(GOLDEN_CASES)
    print("-" * 72)
    print(f"intent_pass={intent_pass}/{total} (need >= {min_intent_pass})")
    print(f"card_pass={card_pass}/{total} (need >= {min_card_pass})")

    ok = intent_pass >= min_intent_pass and card_pass >= min_card_pass
    print("result=" + ("OK" if ok else "NOT_OK"))
    return 0 if ok else 1


def main() -> None:
    args = parse_args()
    code = asyncio.run(run_checks(args.min_intent_pass, args.min_card_pass))
    sys.exit(code)


if __name__ == "__main__":
    main()
