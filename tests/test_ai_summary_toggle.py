from __future__ import annotations

import pytest

from sports_search.config import settings
from sports_search.models.schemas import SearchRequest, SearchResultItem, UnderstoodQuery
from sports_search.pipeline.summary_service import AiSummaryService


@pytest.fixture
def sample_results() -> list[SearchResultItem]:
    return [
        SearchResultItem(
            id="doc:0",
            title="손흥민",
            snippet="대한민국의 축구 선수로 토트넘에서 활약한다.",
            score=1.0,
            doc_type="player",
        )
    ]


@pytest.fixture
def understood() -> UnderstoodQuery:
    return UnderstoodQuery(original_query="손흥민", keywords=["손흥민"])


def test_search_request_defaults_ai_summary_off() -> None:
    assert SearchRequest(query="손흥민").ai_summary is False


@pytest.mark.asyncio
async def test_summarize_off_even_when_env_enabled(
    sample_results: list[SearchResultItem],
    understood: UnderstoodQuery,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ai_summary_enabled", True)
    service = AiSummaryService()

    async def boom(*_args, **_kwargs):
        raise AssertionError("Bedrock should not be called when enabled=false")

    monkeypatch.setattr(service, "_summarize_one", boom)
    assert await service.summarize(sample_results, understood, enabled=False) == {}


@pytest.mark.asyncio
async def test_summarize_on_when_explicitly_enabled(
    sample_results: list[SearchResultItem],
    understood: UnderstoodQuery,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ai_summary_enabled", False)
    service = AiSummaryService()

    async def fake_one(index: int, _item, _query: str) -> str:
        return f"요약-{index}"

    monkeypatch.setattr(service, "_summarize_one", fake_one)
    assert await service.summarize(sample_results, understood, enabled=True) == {
        0: "요약-0"
    }
