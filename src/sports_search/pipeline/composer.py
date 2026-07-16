from sports_search.models.schemas import (
    SearchCard,
    SearchMeta,
    SearchResponse,
    SearchResultItem,
    UnderstoodQuery,
)
from sports_search.pipeline.card_fields import enrich_card_fields

MAX_CARDS = 5


def _map_doc_type_to_card_type(doc_type: str | None) -> str:
    if doc_type == "player":
        return "player_card"
    if doc_type == "team":
        return "team_card"
    if doc_type == "match":
        return "match_card"
    return "article_card"


def _card_id(item: SearchResultItem, index: int) -> str:
    if item.fields:
        entity_id = item.fields.get("entity_id")
        if entity_id is not None:
            return f"entity:{entity_id}"
        match_id = item.fields.get("match_id")
        if match_id is not None:
            return f"match:{match_id}"
    if item.doc_type == "match":
        return f"match:{index}"
    return f"doc:{index}"


class ResultComposer:
    """Builds API response with legacy results and client-facing cards."""

    def compose(
        self,
        understood: UnderstoodQuery,
        results: list[SearchResultItem],
        *,
        route: str,
        sources: list[str],
        took_ms: int,
        summaries: dict[int, str] | None = None,
    ) -> SearchResponse:
        ai_summaries = summaries or {}
        cards = [
            SearchCard(
                type=_map_doc_type_to_card_type(item.doc_type),
                id=_card_id(item, index),
                title=item.title,
                summary=ai_summaries.get(index) or item.snippet,
                source_url=item.url,
                score=item.score,
                fields=enrich_card_fields(item),
            )
            for index, item in enumerate(results[:MAX_CARDS])
        ]

        return SearchResponse(
            query=understood.original_query,
            understood=understood,
            cards=cards,
            results=results,
            meta=SearchMeta(
                schema_version="v1",
                sources=sources,
                took_ms=took_ms,
                route=route,
            ),
        )
