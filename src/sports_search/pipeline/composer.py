from sports_search.models.schemas import (
    SearchCard,
    SearchMeta,
    SearchResponse,
    SearchResultItem,
    UnderstoodQuery,
)

MAX_CARDS = 5


def _map_doc_type_to_card_type(doc_type: str | None) -> str:
    if doc_type == "player":
        return "player_card"
    if doc_type == "team":
        return "team_card"
    if doc_type == "match":
        return "match_card"
    return "article_card"


def _card_fields(item: SearchResultItem) -> dict:
    if item.fields:
        return dict(item.fields)
    if item.doc_type:
        return {"doc_type": item.doc_type}
    return {}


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
    ) -> SearchResponse:
        cards = [
            SearchCard(
                type=_map_doc_type_to_card_type(item.doc_type),
                id=f"doc:{index}" if item.doc_type != "match" else f"match:{index}",
                title=item.title,
                summary=item.snippet,
                source_url=item.url,
                score=item.score,
                fields=_card_fields(item),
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
