from typing import Protocol

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from sports_search.config import settings
from sports_search.db.models import Document
from sports_search.models.schemas import SearchResultItem, UnderstoodQuery


def _make_snippet(body: str, max_len: int = 200) -> str:
    normalized = " ".join(body.split())
    if len(normalized) <= max_len:
        return normalized
    return normalized[: max_len - 1] + "…"


class SearchService(Protocol):
    async def search(
        self, session: AsyncSession, understood: UnderstoodQuery
    ) -> list[SearchResultItem]: ...


class EntitySearchService:
    """Prototype stub for live/recent match retrieval via Entity DB."""

    async def search(
        self, session: AsyncSession, understood: UnderstoodQuery
    ) -> list[SearchResultItem]:
        return []


class PostgresSearchService:
    """PostgreSQL full-text + trigram search for static documents."""

    async def search(
        self, session: AsyncSession, understood: UnderstoodQuery
    ) -> list[SearchResultItem]:
        search_text = " ".join(understood.keywords) or understood.original_query
        ts_query = func.plainto_tsquery("simple", search_text)

        rank = func.ts_rank(Document.search_vector, ts_query).label("rank")
        similarity = func.greatest(
            func.similarity(Document.title, search_text),
            func.similarity(Document.body, search_text),
        ).label("similarity")

        stmt = (
            select(Document, rank, similarity)
            .where(
                or_(
                    Document.search_vector.op("@@")(ts_query),
                    Document.title.op("%")(search_text),
                    Document.body.op("%")(search_text),
                )
            )
            .order_by(rank.desc(), similarity.desc())
            .limit(settings.search_limit)
        )

        rows = (await session.execute(stmt)).all()
        results: list[SearchResultItem] = []
        for doc, doc_rank, doc_similarity in rows:
            score = float(doc_rank or 0) + float(doc_similarity or 0)
            results.append(
                SearchResultItem(
                    title=doc.title,
                    snippet=_make_snippet(doc.body),
                    score=round(score, 4),
                    url=doc.source_url,
                    doc_type=doc.doc_type,
                )
            )
        return results
