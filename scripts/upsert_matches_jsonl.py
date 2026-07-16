"""Upsert match rows from JSONL (Phase E ingest adapter).

Each line is a JSON object:

{
  "external_id": "epl-2026-tot-mci-live",
  "home_team": "토트넘 홋스퍼 FC",
  "away_team": "맨체스터 시티 FC",
  "competition": "프리미어리그",
  "status": "live",
  "minute": 67,
  "home_score": 2,
  "away_score": 1,
  "kickoff_at": "2026-07-10T14:00:00+09:00",
  "fields": {}
}

Team/competition names resolve via entity_aliases (run sync_entities first).
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from sports_search.db.session import async_session, init_db
from sports_search.ingest.matches import upsert_match_rows


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Import JSONL records into matches table"
    )
    parser.add_argument("--file", required=True, help="Path to JSONL file")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and count records without inserting",
    )
    parser.add_argument(
        "--create-missing-entities",
        action="store_true",
        help="Create team/league entities when names are new (default: resolve only)",
    )
    return parser.parse_args()


async def main() -> None:
    args = parse_args()
    path = Path(args.file)
    if not path.exists():
        raise FileNotFoundError(path)

    rows: list[dict] = []
    skipped_invalid = 0
    with path.open("r", encoding="utf-8") as fp:
        for line_no, raw in enumerate(fp, start=1):
            line = raw.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                skipped_invalid += 1
                print(f"line {line_no}: invalid JSON")
                continue
            if not isinstance(payload, dict):
                skipped_invalid += 1
                print(f"line {line_no}: JSON must be an object")
                continue
            rows.append(payload)

    await init_db()
    async with async_session() as session:
        stats = await upsert_match_rows(
            session,
            rows,
            dry_run=args.dry_run,
            create_missing_entities=args.create_missing_entities,
        )

    mode = "DRY RUN" if args.dry_run else "UPSERT"
    print(f"[{mode}] file={path}")
    print(f"total={stats.total}")
    print(f"inserted={stats.inserted}")
    print(f"updated={stats.updated}")
    print(f"skipped_invalid={stats.skipped_invalid + skipped_invalid}")
    print(f"skipped_unresolved={stats.skipped_unresolved}")
    print(f"entities_created={stats.entities_created}")


if __name__ == "__main__":
    asyncio.run(main())
