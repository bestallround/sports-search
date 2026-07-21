from __future__ import annotations

import pytest

from sports_search.models.schemas import Intent
from sports_search.pipeline.query_understanding import QueryUnderstandingService
from sports_search.pipeline.router import RouteTarget, SearchRouter


@pytest.mark.parametrize(
    ("query", "expected_intent", "expected_route"),
    [
        ("손흥민", Intent.ENTITY_INFO, RouteTarget.STATIC_DOCUMENTS),
        ("토트넘 지금 스코어", Intent.LIVE_MATCH, RouteTarget.ENTITY_LIVE),
        ("토트넘 최근 경기", Intent.RECENT_MATCHES, RouteTarget.ENTITY_MATCHES),
        ("프리미어리그란?", Intent.GENERAL_ARTICLE, RouteTarget.STATIC_DOCUMENTS),
        ("KBO", Intent.GENERAL_ARTICLE, RouteTarget.STATIC_DOCUMENTS),
        ("올림픽", Intent.GENERAL_ARTICLE, RouteTarget.STATIC_DOCUMENTS),
        ("서울의 역사", Intent.UNKNOWN, RouteTarget.STATIC_DOCUMENTS),
    ],
)
async def test_query_understanding_routes_by_intent(
    query: str,
    expected_intent: Intent,
    expected_route: RouteTarget,
) -> None:
    understood = await QueryUnderstandingService().analyze(query)

    assert understood.intent == expected_intent
    assert SearchRouter().route(understood) == expected_route


async def test_query_understanding_normalizes_explainer_keyword() -> None:
    understood = await QueryUnderstandingService().analyze("프리미어리그란?")

    assert understood.keywords == ["프리미어리그"]
    assert understood.confidence == 0.7
