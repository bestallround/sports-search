from sports_search.models.schemas import SearchResponse, SearchResultItem, UnderstoodQuery


class ResultComposer:
    """Builds API response. Extend with typed cards (player, match, etc.) later."""

    def compose(
        self,
        understood: UnderstoodQuery,
        results: list[SearchResultItem],
    ) -> SearchResponse:
        return SearchResponse(
            query=understood.original_query,
            understood=understood,
            results=results,
        )
