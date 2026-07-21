"""Lookup structured player/team entities for entity_info queries."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from sports_search.config import settings
from sports_search.models.schemas import SearchResultItem, UnderstoodQuery
from sports_search.pipeline.entity_resolution import resolve_entities


def _make_snippet_from_fields(entity) -> str:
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


class EntityProfileSearchService:
    """Resolve entity_info queries via aliases, then fuzzy name match."""

    async def search(
        self, session: AsyncSession, understood: UnderstoodQuery
    ) -> list[SearchResultItem]:
        entities = await resolve_entities(session, understood)
        results: list[SearchResultItem] = []
        for index, entity in enumerate(entities[: settings.search_limit]):
            score = 1.0 - (index * 0.01)
            fields = dict(entity.fields or {})
            fields["entity_id"] = entity.id
            fields.setdefault("doc_type", entity.entity_type)
            results.append(
                SearchResultItem(
                    id=f"entity:{entity.id}",
                    title=entity.canonical_name,
                    snippet=_make_snippet_from_fields(entity),
                    score=round(float(score), 4),
                    url=entity.source_url,
                    doc_type=entity.entity_type,
                    fields=fields,
                )
            )
        return results
