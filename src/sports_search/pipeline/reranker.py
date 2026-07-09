from sports_search.models.schemas import SearchResultItem, UnderstoodQuery


class RerankerService:
    """Pass-through reranker for prototype. Extend with signals in Phase 2+."""

    async def rerank(
        self,
        results: list[SearchResultItem],
        understood: UnderstoodQuery,
    ) -> list[SearchResultItem]:
        return sorted(results, key=lambda r: r.score, reverse=True)
