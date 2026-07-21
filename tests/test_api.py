from __future__ import annotations

from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from sports_search.db.models import Document, EntityAlias, SportEntity
from sports_search.ingest.matches import upsert_match_rows
from sports_search.main import app


async def _seed_api_demo(session: AsyncSession) -> None:
    session.add(
        Document(
            title="프리미어리그",
            body="프리미어리그는 잉글랜드의 프로 축구 리그이다.",
            doc_type="league",
        )
    )
    player = SportEntity(
        entity_type="player",
        canonical_name="손흥민",
        fields={
            "team": "토트넘 홋스퍼 FC",
            "position": "FW",
            "nationality": "대한민국",
            "doc_type": "player",
        },
    )
    session.add(player)
    await session.flush()
    session.add(
        EntityAlias(
            entity_id=player.id,
            alias="손흥민",
            alias_normalized="손흥민",
        )
    )
    await session.commit()

    await upsert_match_rows(
        session,
        [
            {
                "external_id": "test-live",
                "home_team": "토트넘 홋스퍼 FC",
                "away_team": "맨체스터 시티 FC",
                "competition": "프리미어리그",
                "status": "live",
                "minute": 67,
                "home_score": 2,
                "away_score": 1,
            },
            {
                "external_id": "test-finished",
                "home_team": "토트넘 홋스퍼 FC",
                "away_team": "아스널 FC",
                "competition": "프리미어리그",
                "status": "finished",
                "minute": 90,
                "home_score": 1,
                "away_score": 1,
            },
        ],
    )


async def test_health_reports_database_ok(db_session: AsyncSession) -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


async def test_search_core_demo_scenarios(db_session: AsyncSession) -> None:
    await _seed_api_demo(db_session)

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        player = (await client.post("/search", json={"query": "손흥민"})).json()
        live = (
            await client.post("/search", json={"query": "토트넘 지금 스코어"})
        ).json()
        recent = (
            await client.post("/search", json={"query": "토트넘 최근 경기"})
        ).json()
        article = (
            await client.post("/search", json={"query": "프리미어리그"})
        ).json()
        empty = (
            await client.post("/search", json={"query": "asdfqwerzxcv"})
        ).json()

    assert player["cards"][0]["type"] == "player_card"
    assert live["cards"][0]["type"] == "match_card"
    assert live["cards"][0]["fields"]["status"] == "live"
    assert recent["cards"][0]["type"] == "match_card"
    assert recent["cards"][0]["fields"]["status"] == "finished"
    assert article["cards"][0]["type"] == "article_card"
    assert article["cards"][0]["id"].startswith("doc:")
    assert empty["cards"] == []
