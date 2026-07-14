"""Lookup structured player/team entities for entity_info queries."""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from sports_search.config import settings
from sports_search.db.entity_aliases import normalize_alias
from sports_search.db.models import EntityAlias, SportEntity
from sports_search.models.schemas import SearchResultItem, UnderstoodQuery


def _make_snippet_from_fields(entity: SportEntity) -> str:
    fields = entity.fields or {}
    parts: list[str] = []
    if entity.entity_type == "player":
        for key in ("team", "position", "nationality", "league"):
            value = fields.get(key)
            if value:
                parts.append(str(value))
    elif entity.entity_type == "team":
        for key in ("league", "country", "city"):
            value = fields.get(key)
            if value:
                parts.append(str(value))
    if parts:
        return " · ".join(parts)
    return entity.canonical_name


def _query_terms(understood: UnderstoodQuery) -> list[str]:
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


class EntityProfileSearchService:
    """Resolve entity_info queries via aliases, then fuzzy name match."""

    async def search(
        self, session: AsyncSession, understood: UnderstoodQuery
    ) -> list[SearchResultItem]:
        terms = _query_terms(understood)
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
        results: list[SearchResultItem] = []
        for entity, score in ranked[: settings.search_limit]:
            fields = dict(entity.fields or {})
            fields["entity_id"] = entity.id
            fields.setdefault("doc_type", entity.entity_type)
            results.append(
                SearchResultItem(
                    title=entity.canonical_name,
                    snippet=_make_snippet_from_fields(entity),
                    score=round(float(score), 4),
                    url=entity.source_url,
                    doc_type=entity.entity_type,
                    fields=fields,
                )
            )
        return results
