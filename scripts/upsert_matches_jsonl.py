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
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from sports_search.db.entity_aliases import normalize_alias
from sports_search.db.models import EntityAlias, Match, SportEntity
from sports_search.db.session import async_session, init_db


@dataclass
class UpsertStats:
    total: int = 0
    inserted: int = 0
    updated: int = 0
    skipped_invalid: int = 0
    skipped_unresolved: int = 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Upsert matches from JSONL")
    parser.add_argument("--file", required=True, help="Path to JSONL file")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate only; do not write",
    )
    return parser.parse_args()


async def _resolve_entity_name(
    session, name: str, *, entity_type: str | None = None
) -> SportEntity | None:
    normalized = normalize_alias(name)
    stmt = (
        select(SportEntity)
        .join(EntityAlias, EntityAlias.entity_id == SportEntity.id)
        .where(EntityAlias.alias_normalized == normalized)
    )
    if entity_type:
        stmt = stmt.where(SportEntity.entity_type == entity_type)
    entity = await session.scalar(stmt.limit(1))
    if entity:
        return entity

    stmt = select(SportEntity).where(SportEntity.canonical_name == name)
    if entity_type:
        stmt = stmt.where(SportEntity.entity_type == entity_type)
    return await session.scalar(stmt.limit(1))


def _parse_kickoff(value: object) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    return datetime.fromisoformat(text)


async def upsert_file(path: Path, *, dry_run: bool) -> UpsertStats:
    stats = UpsertStats()

    async with async_session() as session:
        with path.open("r", encoding="utf-8") as fp:
            for line_no, raw in enumerate(fp, start=1):
                line = raw.strip()
                if not line:
                    continue
                stats.total += 1

                try:
                    payload = json.loads(line)
                except json.JSONDecodeError:
                    stats.skipped_invalid += 1
                    print(f"line {line_no}: invalid JSON")
                    continue

                if not isinstance(payload, dict):
                    stats.skipped_invalid += 1
                    print(f"line {line_no}: JSON must be an object")
                    continue

                external_id = payload.get("external_id")
                home_name = payload.get("home_team")
                away_name = payload.get("away_team")
                status = payload.get("status")
                if not all(
                    isinstance(v, str) and v.strip()
                    for v in (external_id, home_name, away_name, status)
                ):
                    stats.skipped_invalid += 1
                    print(f"line {line_no}: missing external_id/home_team/away_team/status")
                    continue

                home = await _resolve_entity_name(session, home_name.strip(), entity_type="team")
                away = await _resolve_entity_name(session, away_name.strip(), entity_type="team")
                if not home or not away:
                    stats.skipped_unresolved += 1
                    print(
                        f"line {line_no}: unresolved team "
                        f"(home={home_name!r}, away={away_name!r})"
                    )
                    continue

                competition = None
                competition_name = payload.get("competition")
                if isinstance(competition_name, str) and competition_name.strip():
                    competition = await _resolve_entity_name(
                        session, competition_name.strip()
                    )

                row = {
                    "external_id": external_id.strip(),
                    "home_entity_id": home.id,
                    "away_entity_id": away.id,
                    "competition_entity_id": competition.id if competition else None,
                    "status": status.strip(),
                    "minute": payload.get("minute"),
                    "home_score": payload.get("home_score"),
                    "away_score": payload.get("away_score"),
                    "kickoff_at": _parse_kickoff(payload.get("kickoff_at")),
                    "fields": payload.get("fields")
                    if isinstance(payload.get("fields"), dict)
                    else {},
                }

                existing = await session.scalar(
                    select(Match).where(Match.external_id == row["external_id"])
                )
                if existing is None:
                    stats.inserted += 1
                    if not dry_run:
                        session.add(Match(**row))
                else:
                    stats.updated += 1
                    if not dry_run:
                        for key, value in row.items():
                            setattr(existing, key, value)

        if not dry_run:
            await session.commit()

    return stats


async def main() -> None:
    args = parse_args()
    path = Path(args.file)
    if not path.exists():
        raise FileNotFoundError(path)

    await init_db()
    stats = await upsert_file(path, dry_run=args.dry_run)
    mode = "DRY RUN" if args.dry_run else "UPSERT"
    print(f"[{mode}] file={path}")
    print(f"total={stats.total}")
    print(f"inserted={stats.inserted}")
    print(f"updated={stats.updated}")
    print(f"skipped_invalid={stats.skipped_invalid}")
    print(f"skipped_unresolved={stats.skipped_unresolved}")


if __name__ == "__main__":
    asyncio.run(main())
