"""Ingest fixtures from API-Football into matches (quota-safe).

Free tier is typically ~100 requests/day. Default modes use exactly **1** call.

Free-plan caveats (observed):
- ``last`` / ``next`` query params are blocked
- season access is limited (often 2022–2024 only)

Examples (each is 1 API call):

  PYTHONPATH=src python scripts/ingest_api_football.py --mode status
  PYTHONPATH=src python scripts/ingest_api_football.py --mode live
  PYTHONPATH=src python scripts/ingest_api_football.py --mode recent --team-id 47 --season 2024 --limit 2
  PYTHONPATH=src python scripts/ingest_api_football.py --mode fixture --fixture-id 1208401

Never commit API_FOOTBALL_KEY. Keep it in .env only.
"""

from __future__ import annotations

import argparse
import asyncio
import json

from sports_search.config import settings
from sports_search.db.session import async_session, init_db
from sports_search.ingest.football.client import ApiFootballClient
from sports_search.ingest.football.map_fixtures import fixtures_response_to_rows
from sports_search.ingest.matches import upsert_match_rows


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ingest API-Football fixtures with a hard call budget"
    )
    parser.add_argument(
        "--mode",
        required=True,
        choices=("status", "live", "recent", "fixture"),
        help="status/live/recent/fixture — each mode uses 1 API call",
    )
    parser.add_argument(
        "--team-id",
        type=int,
        default=47,
        help="API-Football team id for --mode recent (default: 47 Tottenham)",
    )
    parser.add_argument(
        "--season",
        type=int,
        default=2024,
        help="Season start year for --mode recent (free tier often <=2024; default: 2024)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=2,
        help="After fetch, keep only N newest fixtures locally (default: 2)",
    )
    parser.add_argument(
        "--fixture-id",
        type=int,
        help="Fixture id for --mode fixture",
    )
    parser.add_argument(
        "--live-filter",
        default="all",
        help="Value for fixtures?live= (default: all). Example: 39 for EPL only.",
    )
    parser.add_argument(
        "--max-calls",
        type=int,
        default=1,
        help="Hard cap on API calls this run (default: 1)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch + map, print rows, do not write DB (still consumes API quota)",
    )
    parser.add_argument(
        "--print-raw",
        action="store_true",
        help="Print raw API JSON (truncated) for debugging",
    )
    return parser.parse_args()


def _print_quota(label: str, remaining: str | None, limit: str | None, calls: int) -> None:
    print(f"api_calls_this_run={calls}")
    print(f"quota[{label}] remaining={remaining} limit={limit}")


def _newest(rows: list[dict], limit: int) -> list[dict]:
    ordered = sorted(rows, key=lambda r: r.get("kickoff_at") or "", reverse=True)
    return ordered[: max(0, limit)]


async def main() -> None:
    args = parse_args()
    if args.max_calls < 1:
        raise SystemExit("--max-calls must be >= 1")
    if args.limit < 1 or args.limit > 20:
        raise SystemExit("--limit must be between 1 and 20")

    client = ApiFootballClient()

    if args.mode == "status":
        resp = client.status()
        _print_quota("status", resp.remaining, resp.limit, client.calls_made)
        account = resp.body.get("response") or {}
        if args.print_raw:
            print(json.dumps(resp.body, ensure_ascii=False)[:2000])
        else:
            print(json.dumps(account, ensure_ascii=False, indent=2)[:1500])
        if client.calls_made > args.max_calls:
            raise SystemExit("Exceeded --max-calls")
        return

    if args.mode == "live":
        resp = client.fixtures_live(args.live_filter)
        rows = fixtures_response_to_rows(resp.body)
    elif args.mode == "recent":
        resp = client.fixtures_by_team(args.team_id, season=args.season)
        rows = _newest(fixtures_response_to_rows(resp.body), args.limit)
    elif args.mode == "fixture":
        if args.fixture_id is None:
            raise SystemExit("--fixture-id is required for --mode fixture")
        resp = client.fixture_by_id(args.fixture_id)
        rows = fixtures_response_to_rows(resp.body)
    else:
        raise SystemExit(f"unknown mode: {args.mode}")

    _print_quota(args.mode, resp.remaining, resp.limit, client.calls_made)
    if client.calls_made > args.max_calls:
        raise SystemExit("Exceeded --max-calls")

    if args.print_raw:
        print(json.dumps(resp.body, ensure_ascii=False)[:3000])

    print(f"mapped_rows={len(rows)}")
    for row in rows[:5]:
        print(
            f"  {row['external_id']} {row['home_team']} vs {row['away_team']} "
            f"status={row['status']} score={row.get('home_score')}-{row.get('away_score')}"
        )
    if len(rows) > 5:
        print(f"  ... ({len(rows) - 5} more)")

    await init_db()
    async with async_session() as session:
        stats = await upsert_match_rows(
            session,
            rows,
            dry_run=args.dry_run,
            create_missing_entities=True,
        )

    mode = "DRY RUN" if args.dry_run else "UPSERT"
    print(f"[{mode}] total={stats.total} inserted={stats.inserted} updated={stats.updated}")
    print(
        f"skipped_invalid={stats.skipped_invalid} "
        f"skipped_unresolved={stats.skipped_unresolved} "
        f"entities_created={stats.entities_created}"
    )


if __name__ == "__main__":
    if not settings.api_football_key:
        raise SystemExit("Set API_FOOTBALL_KEY in .env first (do not commit the key).")
    asyncio.run(main())
