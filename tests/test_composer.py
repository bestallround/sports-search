from __future__ import annotations

import pytest

from sports_search.models.schemas import Intent, SearchResultItem, UnderstoodQuery
from sports_search.pipeline.composer import ResultComposer


@pytest.mark.parametrize(
    ("doc_type", "expected_card"),
    [
        ("player", "player_card"),
        ("team", "team_card"),
        ("match", "match_card"),
        ("league", "article_card"),
        ("article", "article_card"),
    ],
)
def test_composer_maps_result_types_to_cards(
    doc_type: str,
    expected_card: str,
) -> None:
    understood = UnderstoodQuery(original_query="query", intent=Intent.ENTITY_INFO)
    result = SearchResultItem(
        title="title",
        snippet="summary",
        score=1.0,
        doc_type=doc_type,
        fields={"entity_id": 7} if doc_type != "match" else {"match_id": 9},
    )

    response = ResultComposer().compose(
        understood,
        [result],
        route="static_documents",
        sources=["test"],
        took_ms=3,
    )

    assert response.cards[0].type == expected_card
    assert response.cards[0].summary == "summary"
    expected_id = "match:9" if doc_type == "match" else "entity:7"
    assert response.cards[0].id == expected_id
    assert response.meta.sources == ["test"]


def test_composer_uses_ai_summary_when_available() -> None:
    understood = UnderstoodQuery(original_query="손흥민")
    result = SearchResultItem(
        title="손흥민",
        snippet="original",
        score=1.0,
        doc_type="player",
    )

    response = ResultComposer().compose(
        understood,
        [result],
        route="static_documents",
        sources=["entities", "ai_summary"],
        took_ms=1,
        summaries={0: "generated"},
    )

    assert response.cards[0].summary == "generated"
