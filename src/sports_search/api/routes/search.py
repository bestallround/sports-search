from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from sports_search.db.session import get_session
from sports_search.models.schemas import SearchRequest, SearchResponse
from sports_search.pipeline.pipeline import SearchPipeline
from sports_search.pipeline.search_logging import log_search

router = APIRouter(prefix="/search", tags=["search"])
_pipeline = SearchPipeline()


@router.post("", response_model=SearchResponse)
async def search(
    body: SearchRequest,
    session: AsyncSession = Depends(get_session),
) -> SearchResponse:
    response = await _pipeline.search(
        session,
        body.query,
        ai_summary=body.ai_summary,
    )
    await log_search(session, response)
    return response
