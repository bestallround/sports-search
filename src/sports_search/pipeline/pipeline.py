import time

from sqlalchemy.ext.asyncio import AsyncSession

from sports_search.models.schemas import SearchResponse
from sports_search.pipeline.composer import ResultComposer
from sports_search.pipeline.entity_profile_search import EntityProfileSearchService
from sports_search.pipeline.query_understanding import QueryUnderstandingService
from sports_search.pipeline.reranker import RerankerService
from sports_search.pipeline.router import RouteTarget, SearchRouter
from sports_search.pipeline.match_search import EntityMatchSearchService
from sports_search.pipeline.search_service import PostgresSearchService, SearchService
from sports_search.pipeline.summary_service import AiSummaryService


class SearchPipeline:
    def __init__(
        self,
        query_understanding: QueryUnderstandingService | None = None,
        router: SearchRouter | None = None,
        static_search: SearchService | None = None,
        profile_search: EntityProfileSearchService | None = None,
        entity_search: SearchService | None = None,
        reranker: RerankerService | None = None,
        summary_service: AiSummaryService | None = None,
        composer: ResultComposer | None = None,
    ) -> None:
        self.query_understanding = query_understanding or QueryUnderstandingService()
        self.router = router or SearchRouter()
        self.static_search = static_search or PostgresSearchService()
        self.profile_search = profile_search or EntityProfileSearchService()
        self.entity_search = entity_search or EntityMatchSearchService()
        self.reranker = reranker or RerankerService()
        self.summary_service = summary_service or AiSummaryService()
        self.composer = composer or ResultComposer()

    def _wants_entity_profile(self, intent: str) -> bool:
        return intent == "entity_info"

    async def search(
        self,
        session: AsyncSession,
        query: str,
        *,
        ai_summary: bool = False,
    ) -> SearchResponse:
        started = time.perf_counter()
        # Query understanding stays on BEDROCK_ENABLED only — never on ai_summary.
        understood = await self.query_understanding.analyze(query)
        route = self.router.route(understood)
        sources: list[str] = []

        if route in (RouteTarget.ENTITY_LIVE, RouteTarget.ENTITY_MATCHES):
            candidates = await self.entity_search.search(session, understood)
            if candidates:
                sources.append("matches")
            if not candidates:
                candidates = await self.static_search.search(session, understood)
                sources.append("postgres_documents")
        else:
            candidates = []
            if self._wants_entity_profile(understood.intent):
                candidates = await self.profile_search.search(session, understood)
                if candidates:
                    sources.append("entities")
            if not candidates:
                candidates = await self.static_search.search(session, understood)
                sources.append("postgres_documents")

        ranked = await self.reranker.rerank(candidates, understood)
        summaries = await self.summary_service.summarize(
            ranked,
            understood,
            enabled=ai_summary,
        )
        if summaries:
            sources.append("ai_summary")
        took_ms = int((time.perf_counter() - started) * 1000)

        return self.composer.compose(
            understood,
            ranked,
            route=route.value,
            sources=sources,
            took_ms=took_ms,
            summaries=summaries,
        )
