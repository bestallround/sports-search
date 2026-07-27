from __future__ import annotations

import asyncio
import json
import logging

from sports_search.config import settings
from sports_search.llm.bedrock import invoke_text_prompt
from sports_search.models.schemas import SearchResultItem, UnderstoodQuery

logger = logging.getLogger(__name__)

SUMMARY_ELIGIBLE_DOC_TYPES = frozenset(
    {"player", "team", "league", "competition", "article", None}
)


class AiSummaryService:
    """Generate retrieval-grounded card summaries for profile/article results."""

    async def summarize(
        self,
        results: list[SearchResultItem],
        understood: UnderstoodQuery,
        *,
        enabled: bool = False,
    ) -> dict[int, str]:
        # Request/UI flag only. AI_SUMMARY_ENABLED is not used as a silent fallback
        # (that made "toggle off" still summarize when the field was omitted/null).
        # Independent of BEDROCK_ENABLED (query understanding).
        if not enabled:
            return {}

        eligible: list[tuple[int, SearchResultItem]] = []
        for index, item in enumerate(results[: settings.ai_summary_max_items]):
            if not self._is_eligible(item):
                continue
            if len(item.snippet.strip()) < settings.ai_summary_min_snippet_chars:
                continue
            eligible.append((index, item))

        if not eligible:
            return {}

        timeout_sec = settings.ai_summary_timeout_ms / 1000
        try:
            outcomes = await asyncio.wait_for(
                asyncio.gather(
                    *(
                        self._summarize_one(index, item, understood.original_query)
                        for index, item in eligible
                    ),
                    return_exceptions=True,
                ),
                timeout=timeout_sec,
            )
        except TimeoutError:
            logger.warning("AI summary batch timed out after %sms", settings.ai_summary_timeout_ms)
            return {}

        summaries: dict[int, str] = {}
        for (index, _), outcome in zip(eligible, outcomes, strict=True):
            if isinstance(outcome, Exception):
                logger.warning("AI summary failed for result %s: %s", index, outcome)
                continue
            if outcome:
                summaries[index] = outcome
        return summaries

    def _is_eligible(self, item: SearchResultItem) -> bool:
        return item.doc_type in SUMMARY_ELIGIBLE_DOC_TYPES

    async def _summarize_one(
        self,
        index: int,
        item: SearchResultItem,
        query: str,
    ) -> str | None:
        prompt = self._build_prompt(item, query)
        try:
            text = await asyncio.to_thread(
                invoke_text_prompt,
                prompt,
                max_tokens=settings.ai_summary_max_tokens,
                temperature=0,
                model_id=settings.ai_summary_model_id or None,
            )
        except Exception:
            logger.exception("AI summary Bedrock call failed for result %s", index)
            return None
        return self._validate_summary(text)

    def _build_prompt(self, item: SearchResultItem, query: str) -> str:
        snippet = item.snippet.strip()
        if len(snippet) > settings.ai_summary_max_input_chars:
            snippet = snippet[: settings.ai_summary_max_input_chars].rstrip() + "…"

        fields_text = json.dumps(item.fields, ensure_ascii=False) if item.fields else "{}"
        doc_type = item.doc_type or "article"

        return (
            "다음 검색 결과를 바탕으로 모바일 스포츠 검색 카드용 한국어 요약을 "
            "1-2문장으로 작성하세요.\n"
            "규칙:\n"
            "- 제공된 제목/발췌/필드에 있는 사실만 사용하세요.\n"
            "- 없는 팀, 리그, 기록, 날짜는 추측하지 마세요.\n"
            "- 마크다운, 목록, 따옴표 없이 평문만 반환하세요.\n"
            "- 정보가 부족하면 빈 문자열만 반환하세요.\n\n"
            f'사용자 검색어: "{query}"\n'
            f"문서 유형: {doc_type}\n"
            f"제목: {item.title}\n"
            f"내용 발췌: {snippet}\n"
            f"추가 필드: {fields_text}\n"
        )

    def _validate_summary(self, text: str) -> str | None:
        cleaned = " ".join(text.split())
        if not cleaned:
            return None
        if len(cleaned) > settings.ai_summary_max_chars:
            cleaned = cleaned[: settings.ai_summary_max_chars].rstrip()
            if cleaned.endswith("…"):
                return cleaned
            # Trim to last sentence boundary when possible.
            for sep in (". ", "? ", "! ", "다. ", "요. "):
                pos = cleaned.rfind(sep)
                if pos > settings.ai_summary_max_chars // 2:
                    return cleaned[: pos + len(sep)].strip()
            cleaned = cleaned.rstrip(".,!?") + "…"
        return cleaned
