from sqlalchemy.ext.asyncio import AsyncSession

from sports_search.models.schemas import SearchResponse
from sports_search.pipeline.composer import ResultComposer
from sports_search.pipeline.query_understanding import QueryUnderstandingService
from sports_search.pipeline.reranker import RerankerService
from sports_search.pipeline.search_service import PostgresSearchService, SearchService


class SearchPipeline:
    def __init__(
        self,
        query_understanding: QueryUnderstandingService | None = None,
        search: SearchService | None = None,
        reranker: RerankerService | None = None,
        composer: ResultComposer | None = None,
    ) -> None:
        self.query_understanding = query_understanding or QueryUnderstandingService()
        self.search_service = search or PostgresSearchService()
        self.reranker = reranker or RerankerService()
        self.composer = composer or ResultComposer()

    async def search(self, session: AsyncSession, query: str) -> SearchResponse:
        understood = await self.query_understanding.analyze(query)
        candidates = await self.search_service.search(session, understood)
        ranked = await self.reranker.rerank(candidates, understood)
        return self.composer.compose(understood, ranked)
