"""Sync SportEntity rows from documents (player/team).

Reads ``documents`` where doc_type is player/team, upserts ``entities`` and
``entity_aliases``. Idempotent — safe to re-run after wiki import.
"""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass

from sqlalchemy import select

from sports_search.db.entity_aliases import derive_aliases, normalize_alias
from sports_search.db.models import Document, EntityAlias, SportEntity
from sports_search.db.session import async_session, init_db
from sports_search.models.schemas import SearchResultItem
from sports_search.pipeline.card_fields import enrich_card_fields


ENTITY_DOC_TYPES = frozenset({"player", "team"})


@dataclass
class SyncStats:
    scanned: int = 0
    inserted: int = 0
    updated: int = 0
    aliases_added: int = 0
    aliases_skipped: int = 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Sync entities + aliases from documents (player/team)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Count planned changes without writing",
    )
    return parser.parse_args()


def _fields_from_document(doc: Document) -> dict:
    item = SearchResultItem(
        id=f"doc:{doc.id}",
        title=doc.title,
        snippet=doc.body,
        score=1.0,
        url=doc.source_url,
        doc_type=doc.doc_type,
    )
    fields = enrich_card_fields(item)
    fields["doc_type"] = doc.doc_type
    return fields


async def _find_entity(
    session, *, doc: Document
) -> SportEntity | None:
    if doc.id is not None:
        by_doc = await session.scalar(
            select(SportEntity).where(SportEntity.source_document_id == doc.id)
        )
        if by_doc:
            return by_doc

    return await session.scalar(
        select(SportEntity).where(
            SportEntity.entity_type == doc.doc_type,
            SportEntity.canonical_name == doc.title,
        )
    )


async def sync_entities(*, dry_run: bool) -> SyncStats:
    stats = SyncStats()

    async with async_session() as session:
        docs = (
            await session.scalars(
                select(Document).where(Document.doc_type.in_(ENTITY_DOC_TYPES))
            )
        ).all()

        for doc in docs:
            if not doc.doc_type:
                continue
            stats.scanned += 1
            fields = _fields_from_document(doc)
            entity = await _find_entity(session, doc=doc)

            if entity is None:
                stats.inserted += 1
                if dry_run:
                    continue
                entity = SportEntity(
                    entity_type=doc.doc_type,
                    canonical_name=doc.title,
                    fields=fields,
                    source_document_id=doc.id,
                    source_url=doc.source_url,
                )
                session.add(entity)
                await session.flush()
            else:
                stats.updated += 1
                if not dry_run:
                    entity.canonical_name = doc.title
                    entity.entity_type = doc.doc_type
                    entity.fields = fields
                    entity.source_document_id = doc.id
                    entity.source_url = doc.source_url

            if dry_run:
                # Approximate alias counts without writes.
                stats.aliases_added += len(
                    derive_aliases(doc.title, doc.doc_type)
                )
                continue

            for alias in derive_aliases(doc.title, doc.doc_type):
                normalized = normalize_alias(alias)
                existing = await session.scalar(
                    select(EntityAlias).where(
                        EntityAlias.alias_normalized == normalized
                    )
                )
                if existing is not None:
                    if existing.entity_id == entity.id:
                        stats.aliases_skipped += 1
                    else:
                        stats.aliases_skipped += 1
                        print(
                            f"alias conflict skipped: {alias!r} "
                            f"owned by entity_id={existing.entity_id}, "
                            f"wanted entity_id={entity.id}"
                        )
                    continue

                session.add(
                    EntityAlias(
                        entity_id=entity.id,
                        alias=alias,
                        alias_normalized=normalized,
                    )
                )
                stats.aliases_added += 1

        if not dry_run:
            await session.commit()

    return stats


async def main() -> None:
    args = parse_args()
    await init_db()
    stats = await sync_entities(dry_run=args.dry_run)
    mode = "DRY RUN" if args.dry_run else "SYNC"
    print(f"[{mode}] scanned={stats.scanned}")
    print(f"inserted={stats.inserted}")
    print(f"updated={stats.updated}")
    print(f"aliases_added={stats.aliases_added}")
    print(f"aliases_skipped={stats.aliases_skipped}")


if __name__ == "__main__":
    asyncio.run(main())
