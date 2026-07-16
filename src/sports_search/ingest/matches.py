"""Shared helpers to upsert Match rows into PostgreSQL."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sports_search.db.entity_aliases import derive_aliases, normalize_alias
from sports_search.db.models import EntityAlias, Match, SportEntity


@dataclass
class UpsertStats:
    total: int = 0
    inserted: int = 0
    updated: int = 0
    skipped_invalid: int = 0
    skipped_unresolved: int = 0
    entities_created: int = 0


def parse_kickoff(value: object) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    return datetime.fromisoformat(text)


async def resolve_entity_name(
    session: AsyncSession,
    name: str,
    *,
    entity_type: str | None = None,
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


async def ensure_entity(
    session: AsyncSession,
    *,
    entity_type: str,
    canonical_name: str,
    aliases: list[str] | None = None,
    fields: dict[str, Any] | None = None,
    source_url: str | None = None,
    dry_run: bool = False,
) -> tuple[SportEntity | None, bool]:
    """Find or create an entity. Returns (entity, created)."""
    candidate_names = [canonical_name, *(aliases or [])]
    for name in candidate_names:
        found = await resolve_entity_name(session, name, entity_type=entity_type)
        if found:
            return found, False

    # If any alias is already owned by another entity, reuse that entity
    # instead of creating a parallel English/Korean duplicate.
    for name in candidate_names:
        key = normalize_alias(name)
        if not key:
            continue
        owned = await session.scalar(
            select(EntityAlias).where(EntityAlias.alias_normalized == key)
        )
        if owned is not None:
            existing = await session.get(SportEntity, owned.entity_id)
            if existing and (
                entity_type is None or existing.entity_type == entity_type
            ):
                return existing, False

    if dry_run:
        return None, True

    entity = SportEntity(
        entity_type=entity_type,
        canonical_name=canonical_name,
        fields=fields or {"doc_type": entity_type},
        source_url=source_url,
    )
    session.add(entity)
    await session.flush()

    for alias in derive_aliases(canonical_name, entity_type):
        candidate_names.append(alias)
    seen: set[str] = set()
    for alias in candidate_names:
        key = normalize_alias(alias)
        if not key or key in seen:
            continue
        seen.add(key)
        existing_alias = await session.scalar(
            select(EntityAlias).where(EntityAlias.alias_normalized == key)
        )
        if existing_alias:
            continue
        session.add(
            EntityAlias(
                entity_id=entity.id,
                alias=alias,
                alias_normalized=key,
            )
        )
    return entity, True


async def upsert_match_rows(
    session: AsyncSession,
    rows: list[dict[str, Any]],
    *,
    dry_run: bool = False,
    create_missing_entities: bool = True,
) -> UpsertStats:
    """Upsert matches from normalized dicts.

    Required keys: external_id, home_team, away_team, status
    Optional: competition, minute, home_score, away_score, kickoff_at, fields,
              home_aliases, away_aliases, competition_aliases,
              home_fields, away_fields, competition_fields
    """
    stats = UpsertStats()

    for payload in rows:
        stats.total += 1
        external_id = payload.get("external_id")
        home_name = payload.get("home_team")
        away_name = payload.get("away_team")
        status = payload.get("status")
        if not all(
            isinstance(v, str) and v.strip()
            for v in (external_id, home_name, away_name, status)
        ):
            stats.skipped_invalid += 1
            continue

        home_aliases = list(payload.get("home_aliases") or [])
        away_aliases = list(payload.get("away_aliases") or [])

        if create_missing_entities:
            home, home_created = await ensure_entity(
                session,
                entity_type="team",
                canonical_name=home_name.strip(),
                aliases=home_aliases,
                fields=payload.get("home_fields")
                if isinstance(payload.get("home_fields"), dict)
                else {"doc_type": "team"},
                dry_run=dry_run,
            )
            away, away_created = await ensure_entity(
                session,
                entity_type="team",
                canonical_name=away_name.strip(),
                aliases=away_aliases,
                fields=payload.get("away_fields")
                if isinstance(payload.get("away_fields"), dict)
                else {"doc_type": "team"},
                dry_run=dry_run,
            )
            stats.entities_created += int(home_created) + int(away_created)
        else:
            home = await resolve_entity_name(
                session, home_name.strip(), entity_type="team"
            )
            away = await resolve_entity_name(
                session, away_name.strip(), entity_type="team"
            )

        if dry_run and create_missing_entities and (home is None or away is None):
            # Entities would be created; treat as insert candidate.
            stats.inserted += 1
            continue

        if not home or not away:
            stats.skipped_unresolved += 1
            continue

        competition = None
        competition_name = payload.get("competition")
        if isinstance(competition_name, str) and competition_name.strip():
            if create_missing_entities:
                competition, created = await ensure_entity(
                    session,
                    entity_type="league",
                    canonical_name=competition_name.strip(),
                    aliases=list(payload.get("competition_aliases") or []),
                    fields=payload.get("competition_fields")
                    if isinstance(payload.get("competition_fields"), dict)
                    else {"doc_type": "league"},
                    dry_run=dry_run,
                )
                stats.entities_created += int(created)
            else:
                competition = await resolve_entity_name(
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
            "kickoff_at": parse_kickoff(payload.get("kickoff_at")),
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
