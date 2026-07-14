from typing import Protocol

from sqlalchemy import case, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from sports_search.config import settings
from sports_search.db.models import Document
from sports_search.models.schemas import Intent, SearchResultItem, UnderstoodQuery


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
    """Prototype mock for live/recent match retrieval via Entity DB.

    Returns a single match_card-ready result so mobile clients can demo
    live/recent intents before a real sports API is wired.
    """

    async def search(
        self, session: AsyncSession, understood: UnderstoodQuery
    ) -> list[SearchResultItem]:
        if understood.intent == Intent.LIVE_MATCH:
            return [
                SearchResultItem(
                    title="토트넘 vs 맨시티",
                    snippet="프리미어리그 · 진행 중 (mock)",
                    score=1.0,
                    doc_type="match",
                    fields={
                        "status": "live",
                        "minute": 67,
                        "home_team": "토트넘",
                        "away_team": "맨시티",
                        "home_score": 2,
                        "away_score": 1,
                        "started_at": "2026-07-10T14:00:00+09:00",
                    },
                )
            ]

        if understood.intent == Intent.RECENT_MATCHES:
            entity_name = (
                understood.entities[0].name
                if understood.entities
                else (understood.keywords[0] if understood.keywords else "팀")
            )
            return [
                SearchResultItem(
                    title=f"{entity_name} · 최근 경기 (mock)",
                    snippet="프리미어리그 · 종료 (mock)",
                    score=0.95,
                    doc_type="match",
                    fields={
                        "status": "finished",
                        "minute": 90,
                        "home_team": entity_name,
                        "away_team": "아스널",
                        "home_score": 1,
                        "away_score": 1,
                        "started_at": "2026-07-08T21:00:00+09:00",
                    },
                )
            ]

        return []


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
                    title=doc.title,
                    snippet=_make_snippet(doc.body),
                    score=round(float(doc_score or 0), 4),
                    url=doc.source_url,
                    doc_type=doc.doc_type,
                )
            )
        return results
