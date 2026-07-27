from sports_search.models.schemas import (
    ArticleCard,
    MatchCard,
    PlayerCard,
    SearchCard,
    SearchMeta,
    SearchResponse,
    SearchResultItem,
    TeamCard,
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


def _build_card(
    item: SearchResultItem,
    *,
    summary: str,
    ai_summarized: bool = False,
) -> SearchCard:
    common = {
        "id": item.id,
        "title": item.title,
        "summary": summary,
        "source_url": item.url,
        "score": item.score,
        "ai_summarized": ai_summarized,
        "fields": enrich_card_fields(item),
    }
    card_type = _map_doc_type_to_card_type(item.doc_type)
    if card_type == "player_card":
        return PlayerCard(**common)
    if card_type == "team_card":
        return TeamCard(**common)
    if card_type == "match_card":
        return MatchCard(**common)
    return ArticleCard(**common)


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
            _build_card(
                item,
                summary=ai_summaries.get(index) or item.snippet,
                ai_summarized=index in ai_summaries,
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
