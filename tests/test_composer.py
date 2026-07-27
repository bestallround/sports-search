from __future__ import annotations

import pytest
from pydantic import TypeAdapter, ValidationError

from sports_search.models.schemas import (
    Intent,
    SearchCard,
    SearchResultItem,
    UnderstoodQuery,
)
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
    if doc_type == "match":
        result_id = "match:9"
        fields = {
            "match_id": 9,
            "status": "live",
            "home_team": "home",
            "away_team": "away",
        }
    elif doc_type in {"player", "team"}:
        result_id = "entity:7"
        fields = {"entity_id": 7}
    else:
        result_id = "doc:7"
        fields = {}
    result = SearchResultItem(
        id=result_id,
        title="title",
        snippet="summary",
        score=1.0,
        doc_type=doc_type,
        fields=fields,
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
    assert response.cards[0].id == result_id
    assert response.meta.sources == ["test"]


def test_composer_uses_ai_summary_when_available() -> None:
    understood = UnderstoodQuery(original_query="손흥민")
    result = SearchResultItem(
        id="doc:1",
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
    assert response.cards[0].ai_summarized is True


def test_composer_marks_snippet_summary_as_not_ai() -> None:
    understood = UnderstoodQuery(original_query="손흥민")
    result = SearchResultItem(
        id="doc:1",
        title="손흥민",
        snippet="original",
        score=1.0,
        doc_type="player",
    )

    response = ResultComposer().compose(
        understood,
        [result],
        route="static_documents",
        sources=["entities"],
        took_ms=1,
    )

    assert response.cards[0].summary == "original"
    assert response.cards[0].ai_summarized is False


def test_discriminated_card_schema_rejects_invalid_match_fields() -> None:
    adapter = TypeAdapter(SearchCard)

    with pytest.raises(ValidationError):
        adapter.validate_python(
            {
                "type": "match_card",
                "id": "match:1",
                "title": "home vs away",
                "summary": "live",
                "fields": {"status": "live"},
            }
        )
