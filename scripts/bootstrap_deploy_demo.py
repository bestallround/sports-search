"""One-shot demo bootstrap for deployed environments (idempotent).

Runs:
1. init_db (extensions, tables, FTS trigger)
2. seed_sample_data (skip if documents exist)
3. sync_entities_from_documents
4. upsert matches_sample.jsonl (skip if matches exist)
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import select

from sports_search.db.models import Document, Match
from sports_search.db.session import async_session, init_db
from sports_search.ingest.matches import upsert_match_rows

ROOT = Path(__file__).resolve().parent.parent
MATCHES_FILE = ROOT / "data" / "matches_sample.jsonl"


def _run_script(script_name: str) -> None:
    env = os.environ.copy()
    env["PYTHONPATH"] = "src"
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / script_name)],
        check=True,
        cwd=ROOT,
        env=env,
    )


async def _seed_documents_if_empty() -> None:
    async with async_session() as session:
        existing = await session.scalar(select(Document.id).limit(1))
    if existing:
        print("Documents already exist, skipping seed.")
        return
    _run_script("seed_sample_data.py")


async def _sync_entities() -> None:
    _run_script("sync_entities_from_documents.py")


async def _seed_matches_if_empty() -> None:
    async with async_session() as session:
        existing = await session.scalar(select(Match.id).limit(1))
    if existing:
        print("Matches already exist, skipping match upsert.")
        return
    if not MATCHES_FILE.exists():
        print(f"No matches file at {MATCHES_FILE}, skipping.")
        return

    rows: list[dict] = []
    with MATCHES_FILE.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))

    async with async_session() as session:
        stats = await upsert_match_rows(session, rows)
        await session.commit()
    print(
        f"Match upsert: total={stats.total} inserted={stats.inserted} "
        f"updated={stats.updated} unresolved={stats.skipped_unresolved}"
    )


async def main() -> None:
    await init_db()
    await _seed_documents_if_empty()
    await _sync_entities()
    await _seed_matches_if_empty()
    print("Deploy bootstrap complete.")


if __name__ == "__main__":
    asyncio.run(main())
