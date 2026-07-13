"""Import wiki-like documents from JSONL into PostgreSQL."""

import argparse
import asyncio
import json
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select

from sports_search.db.models import Document
from sports_search.db.session import async_session, init_db


@dataclass
class ImportStats:
    total: int = 0
    inserted: int = 0
    skipped_invalid: int = 0
    skipped_duplicate: int = 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Import JSONL records into documents table"
    )
    parser.add_argument(
        "--file",
        required=True,
        help="Path to JSONL file with document records",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=500,
        help="Batch size for inserts (default: 500)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and count records without inserting",
    )
    return parser.parse_args()


def validate_record(payload: dict, line_no: int) -> tuple[dict | None, str | None]:
    title = payload.get("title")
    body = payload.get("body")
    source_url = payload.get("url") or payload.get("source_url")
    doc_type = payload.get("doc_type")

    if not isinstance(title, str) or not title.strip():
        return None, f"line {line_no}: missing or invalid 'title'"
    if not isinstance(body, str) or not body.strip():
        return None, f"line {line_no}: missing or invalid 'body'"

    return (
        {
            "title": title.strip(),
            "body": body.strip(),
            "source_url": source_url.strip() if isinstance(source_url, str) else None,
            "doc_type": doc_type.strip() if isinstance(doc_type, str) else None,
        },
        None,
    )


async def flush_batch(batch: list[dict], dry_run: bool, stats: ImportStats) -> None:
    if not batch:
        return

    async with async_session() as session:
        incoming_titles = {item["title"] for item in batch}

        existing_titles = set(
            (
                await session.scalars(
                    select(Document.title).where(Document.title.in_(incoming_titles))
                )
            ).all()
        )

        to_insert = [item for item in batch if item["title"] not in existing_titles]
        stats.skipped_duplicate += len(batch) - len(to_insert)

        if dry_run:
            stats.inserted += len(to_insert)
            return

        for item in to_insert:
            session.add(Document(**item))

        await session.commit()
        stats.inserted += len(to_insert)


async def main() -> None:
    args = parse_args()
    file_path = Path(args.file)
    if not file_path.exists():
        raise FileNotFoundError(f"JSONL file not found: {file_path}")

    await init_db()

    stats = ImportStats()
    batch: list[dict] = []

    with file_path.open("r", encoding="utf-8") as fp:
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

            normalized, err = validate_record(payload, line_no)
            if err:
                stats.skipped_invalid += 1
                print(err)
                continue

            batch.append(normalized)

            if len(batch) >= args.batch_size:
                await flush_batch(batch, args.dry_run, stats)
                batch = []

    await flush_batch(batch, args.dry_run, stats)

    mode = "DRY RUN" if args.dry_run else "IMPORT"
    print(f"[{mode}] file={file_path}")
    print(f"total={stats.total}")
    print(f"inserted={stats.inserted}")
    print(f"skipped_invalid={stats.skipped_invalid}")
    print(f"skipped_duplicate={stats.skipped_duplicate}")


if __name__ == "__main__":
    asyncio.run(main())
