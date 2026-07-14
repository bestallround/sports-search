"""Resolve query terms to SportEntity rows (shared by profile + match search)."""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from sports_search.config import settings
from sports_search.db.entity_aliases import normalize_alias
from sports_search.db.models import EntityAlias, SportEntity
from sports_search.models.schemas import UnderstoodQuery


def query_terms(understood: UnderstoodQuery) -> list[str]:
    raw: list[str] = []
    for entity in understood.entities:
        raw.append(entity.name)
    raw.extend(understood.keywords)
    raw.append(understood.original_query)

    seen: set[str] = set()
    terms: list[str] = []
    for term in raw:
        cleaned = term.strip()
        if not cleaned:
            continue
        key = normalize_alias(cleaned)
        if key in seen:
            continue
        seen.add(key)
        terms.append(cleaned)
    return terms


async def resolve_entities(
    session: AsyncSession, understood: UnderstoodQuery
) -> list[SportEntity]:
    """Best-effort entity resolution ordered by confidence."""
    terms = query_terms(understood)
    if not terms:
        return []

    found: dict[int, tuple[SportEntity, float]] = {}

    for term in terms:
        normalized = normalize_alias(term)
        exact = (
            await session.execute(
                select(SportEntity)
                .join(EntityAlias, EntityAlias.entity_id == SportEntity.id)
                .where(EntityAlias.alias_normalized == normalized)
                .limit(5)
            )
        ).scalars().all()
        for entity in exact:
            found[entity.id] = (entity, max(found.get(entity.id, (entity, 0.0))[1], 1.0))

    if not found:
        primary = terms[0]
        title_sim = func.similarity(SportEntity.canonical_name, primary)
        alias_sim = func.similarity(EntityAlias.alias, primary)
        fuzzy_score = func.greatest(title_sim, alias_sim).label("score")
        rows = (
            await session.execute(
                select(SportEntity, fuzzy_score)
                .outerjoin(EntityAlias, EntityAlias.entity_id == SportEntity.id)
                .where(
                    or_(
                        SportEntity.canonical_name.op("%")(primary),
                        EntityAlias.alias.op("%")(primary),
                    )
                )
                .order_by(fuzzy_score.desc())
                .limit(settings.search_limit)
            )
        ).all()
        for entity, score in rows:
            best = float(score or 0.0)
            prev = found.get(entity.id)
            if prev is None or best > prev[1]:
                found[entity.id] = (entity, best)

    ranked = sorted(found.values(), key=lambda item: item[1], reverse=True)
    return [entity for entity, _ in ranked]


async def resolve_team_entity_ids(
    session: AsyncSession, understood: UnderstoodQuery
) -> list[int]:
    """Map a live/recent query to team entity ids (direct team or player's club)."""
    entities = await resolve_entities(session, understood)
    team_ids: list[int] = []
    seen: set[int] = set()

    async def add_team_id(team_id: int) -> None:
        if team_id not in seen:
            seen.add(team_id)
            team_ids.append(team_id)

    for entity in entities:
        if entity.entity_type == "team":
            await add_team_id(entity.id)
            continue
        if entity.entity_type == "player":
            team_name = (entity.fields or {}).get("team")
            if not isinstance(team_name, str) or not team_name.strip():
                continue
            team = await _lookup_team_by_name(session, team_name.strip())
            if team:
                await add_team_id(team.id)

    return team_ids


async def _lookup_team_by_name(
    session: AsyncSession, team_name: str
) -> SportEntity | None:
    normalized = normalize_alias(team_name)
    by_alias = await session.scalar(
        select(SportEntity)
        .join(EntityAlias, EntityAlias.entity_id == SportEntity.id)
        .where(
            SportEntity.entity_type == "team",
            EntityAlias.alias_normalized == normalized,
        )
        .limit(1)
    )
    if by_alias:
        return by_alias

    return await session.scalar(
        select(SportEntity)
        .where(
            SportEntity.entity_type == "team",
            SportEntity.canonical_name.op("%")(team_name),
        )
        .order_by(func.similarity(SportEntity.canonical_name, team_name).desc())
        .limit(1)
    )
