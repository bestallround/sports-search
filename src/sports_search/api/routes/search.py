from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from sports_search.db.session import get_session
from sports_search.models.schemas import SearchRequest, SearchResponse
from sports_search.pipeline.pipeline import SearchPipeline

router = APIRouter(prefix="/search", tags=["search"])
_pipeline = SearchPipeline()


@router.post("", response_model=SearchResponse)
async def search(
    body: SearchRequest,
    session: AsyncSession = Depends(get_session),
) -> SearchResponse:
    return await _pipeline.search(session, body.query)
