from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from sports_search.db.entity_aliases import derive_aliases, normalize_alias
from sports_search.ingest.matches import upsert_match_rows
from sports_search.models.schemas import Entity, EntityType, Intent, UnderstoodQuery
from sports_search.pipeline.match_search import EntityMatchSearchService


def test_team_aliases_include_short_name() -> None:
    aliases = derive_aliases("토트넘 홋스퍼 FC", "team")

    assert aliases == ["토트넘 홋스퍼 FC", "토트넘 홋스퍼", "토트넘"]
    assert normalize_alias("  Tottenham   FC ") == "tottenham fc"


async def test_match_upsert_is_idempotent_and_searchable(
    db_session: AsyncSession,
) -> None:
    row = {
        "external_id": "test-live",
        "home_team": "토트넘 홋스퍼 FC",
        "away_team": "맨체스터 시티 FC",
        "competition": "프리미어리그",
        "status": "live",
        "minute": 67,
        "home_score": 2,
        "away_score": 1,
        "kickoff_at": "2026-07-10T14:00:00+09:00",
    }

    first = await upsert_match_rows(db_session, [row])
    second = await upsert_match_rows(db_session, [row])

    assert first.inserted == 1
    assert first.entities_created == 3
    assert second.updated == 1
    assert second.entities_created == 0

    understood = UnderstoodQuery(
        original_query="토트넘 지금 스코어",
        keywords=["토트넘"],
        entities=[Entity(type=EntityType.TEAM, name="토트넘")],
        intent=Intent.LIVE_MATCH,
    )
    results = await EntityMatchSearchService().search(db_session, understood)

    assert len(results) == 1
    assert results[0].doc_type == "match"
    assert results[0].fields["status"] == "live"
    assert results[0].fields["home_score"] == 2
    assert results[0].fields["away_score"] == 1
