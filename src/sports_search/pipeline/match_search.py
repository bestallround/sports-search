"""Live and recent match retrieval from the matches table (Phase E)."""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from sports_search.config import settings
from sports_search.db.models import Match, SportEntity
from sports_search.models.schemas import Intent, SearchResultItem, UnderstoodQuery
from sports_search.pipeline.entity_resolution import resolve_team_entity_ids


def _status_label(status: str) -> str:
    return {
        "live": "진행 중",
        "finished": "종료",
        "scheduled": "예정",
        "cancelled": "취소",
    }.get(status, status)


def _match_to_result(
    match: Match,
    home: SportEntity,
    away: SportEntity,
    competition: SportEntity | None,
    *,
    score: float,
) -> SearchResultItem:
    competition_name = competition.canonical_name if competition else None
    snippet_parts = [p for p in (competition_name, _status_label(match.status)) if p]
    snippet = " · ".join(snippet_parts) if snippet_parts else _status_label(match.status)

    fields = dict(match.fields or {})
    fields.update(
        {
            "match_id": match.id,
            "status": match.status,
            "minute": match.minute,
            "home_team": home.canonical_name,
            "away_team": away.canonical_name,
            "home_score": match.home_score,
            "away_score": match.away_score,
        }
    )
    if match.kickoff_at is not None:
        fields["started_at"] = match.kickoff_at.isoformat()

    return SearchResultItem(
        id=f"match:{match.id}",
        title=f"{home.canonical_name} vs {away.canonical_name}",
        snippet=snippet,
        score=score,
        doc_type="match",
        fields=fields,
    )


class EntityMatchSearchService:
    """Query matches by resolved team entity ids for live/recent intents."""

    async def search(
        self, session: AsyncSession, understood: UnderstoodQuery
    ) -> list[SearchResultItem]:
        if understood.intent == Intent.LIVE_MATCH:
            return await self._search_live(session, understood)
        if understood.intent == Intent.RECENT_MATCHES:
            return await self._search_recent(session, understood)
        return []

    async def _search_live(
        self, session: AsyncSession, understood: UnderstoodQuery
    ) -> list[SearchResultItem]:
        team_ids = await resolve_team_entity_ids(session, understood)
        if not team_ids:
            return []
        return await self._fetch_matches(
            session,
            statuses=("live",),
            team_ids=team_ids,
            order_recent=False,
        )

    async def _search_recent(
        self, session: AsyncSession, understood: UnderstoodQuery
    ) -> list[SearchResultItem]:
        team_ids = await resolve_team_entity_ids(session, understood)
        if not team_ids:
            return []
        return await self._fetch_matches(
            session,
            statuses=("finished",),
            team_ids=team_ids,
            order_recent=True,
        )

    async def _fetch_matches(
        self,
        session: AsyncSession,
        *,
        statuses: tuple[str, ...],
        team_ids: list[int],
        order_recent: bool,
    ) -> list[SearchResultItem]:
        home = aliased(SportEntity)
        away = aliased(SportEntity)
        competition = aliased(SportEntity)

        stmt = (
            select(Match, home, away, competition)
            .join(home, Match.home_entity_id == home.id)
            .join(away, Match.away_entity_id == away.id)
            .outerjoin(competition, Match.competition_entity_id == competition.id)
            .where(
                Match.status.in_(statuses),
                or_(
                    Match.home_entity_id.in_(team_ids),
                    Match.away_entity_id.in_(team_ids),
                ),
            )
        )
        if order_recent:
            stmt = stmt.order_by(Match.kickoff_at.desc().nullslast(), Match.id.desc())
        else:
            stmt = stmt.order_by(Match.kickoff_at.desc().nullslast(), Match.id.desc())

        stmt = stmt.limit(settings.search_limit)
        rows = (await session.execute(stmt)).all()

        results: list[SearchResultItem] = []
        for index, (match, home_entity, away_entity, comp_entity) in enumerate(rows):
            # Slight preference for more recent rows when scores tie.
            score = 1.0 - (index * 0.01)
            results.append(
                _match_to_result(
                    match,
                    home_entity,
                    away_entity,
                    comp_entity,
                    score=score,
                )
            )
        return results
