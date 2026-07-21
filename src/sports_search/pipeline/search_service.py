from typing import Protocol

from sqlalchemy import case, func, or_, select, text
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


class PostgresSearchService:
    """PostgreSQL full-text + trigram search for static documents.

    Ranking prefers title matches over body mentions:
    - FTS uses setweight(title=A, body=B)
    - Score blends title/body trigram similarity with weighted FTS rank
    - Exact/contains title matches get an extra bonus
    """

    async def search(
        self, session: AsyncSession, understood: UnderstoodQuery
    ) -> list[SearchResultItem]:
        search_text = " ".join(understood.keywords) or understood.original_query
        primary = understood.keywords[0] if understood.keywords else search_text
        ts_query = func.plainto_tsquery("simple", search_text)

        title_sim = func.similarity(Document.title, search_text)
        body_sim = func.similarity(Document.body, search_text)
        # float4[] weights map to D,C,B,A lexeme weights (title is A).
        fts_rank = func.ts_rank(
            text("ARRAY[0.1, 0.2, 0.4, 1.0]::real[]"),
            Document.search_vector,
            ts_query,
        )
        exact_bonus = case(
            (Document.title == search_text, settings.title_exact_bonus),
            (Document.title == primary, settings.title_exact_bonus),
            else_=0.0,
        )
        contains_bonus = case(
            (Document.title.contains(primary), settings.title_contains_bonus),
            else_=0.0,
        )
        score = (
            settings.title_similarity_weight * title_sim
            + settings.body_similarity_weight * body_sim
            + settings.fts_rank_weight * fts_rank
            + exact_bonus
            + contains_bonus
        ).label("score")

        stmt = (
            select(Document, score)
            .where(
                or_(
                    Document.search_vector.op("@@")(ts_query),
                    Document.title.op("%")(search_text),
                    Document.body.op("%")(search_text),
                )
            )
            .order_by(score.desc(), title_sim.desc())
            .limit(settings.search_limit)
        )

        rows = (await session.execute(stmt)).all()
        results: list[SearchResultItem] = []
        for doc, doc_score in rows:
            results.append(
                SearchResultItem(
                    id=f"doc:{doc.id}",
                    title=doc.title,
                    snippet=_make_snippet(doc.body),
                    score=round(float(doc_score or 0), 4),
                    url=doc.source_url,
                    doc_type=doc.doc_type,
                )
            )
        return results
