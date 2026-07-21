from __future__ import annotations

import asyncio
import logging
import re

from sports_search.config import settings
from sports_search.llm.bedrock import invoke_json_prompt
from sports_search.models.schemas import Entity, EntityType, Intent, UnderstoodQuery

logger = logging.getLogger(__name__)

LIVE_INTENT_PATTERNS = [
    r"지금|현재|라이브|스코어|점수|실시간",
    r"live|score|now",
]

RECENT_INTENT_PATTERNS = [
    r"최근|지난|어제|지난주",
    r"recent|last",
]

GENERAL_INTENT_PATTERNS = [
    r"란$|이란$|란\?|이란\?",
    r"무엇|뭐야|what is",
]

UNKNOWN_INTENT_PATTERNS = [
    r"역사|맛집|날씨|주가",
]

# Strong live/recent intents keep the rule result; LLM only enriches entities.
CLEAR_INTENTS = frozenset({Intent.LIVE_MATCH, Intent.RECENT_MATCHES})

LEAGUE_NAME_HINTS = (
    "프리미어리그",
    "챔피언스리그",
    "유로파리그",
    "라리가",
    "세리에",
    "분데스리가",
    "리그앙",
    "k리그",
    "kbo",
    "mlb",
    "nba",
    "nfl",
    "nhl",
    "uefa",
    "fifa",
)

TEAM_SUFFIX_HINTS = (
    "fc",
    "united",
    "city",
    "라이온즈",
    "트윈스",
    "위즈",
    "자이언츠",
    "이글스",
    "다이노스",
    "타이거즈",
    "베어스",
    "히어로즈",
)


class QueryUnderstandingService:
    """Hybrid query understanding for sports search.

    Always runs a deterministic rule baseline, then optionally calls an LLM to:
    - type/normalize entities (Phase D prep)
    - refine ambiguous intents (not clear live/recent)

    LLM failures or disabled Bedrock keep the rule result.
    """

    async def analyze(self, query: str) -> UnderstoodQuery:
        stripped = query.strip()
        base = self._analyze_with_rules(stripped)
        if not settings.bedrock_enabled:
            return base

        try:
            if base.intent in CLEAR_INTENTS:
                return await self._enrich_entities_with_llm(stripped, base)
            return await self._refine_with_llm(stripped, base)
        except Exception:
            logger.exception("LLM query understanding failed; using rule baseline")
            return base

    def _detect_intent(self, query: str) -> Intent:
        if any(re.search(p, query, re.IGNORECASE) for p in LIVE_INTENT_PATTERNS):
            return Intent.LIVE_MATCH
        if any(re.search(p, query, re.IGNORECASE) for p in RECENT_INTENT_PATTERNS):
            if re.search(r"경기|매치|game|match", query, re.IGNORECASE):
                return Intent.RECENT_MATCHES
        if any(re.search(p, query, re.IGNORECASE) for p in GENERAL_INTENT_PATTERNS):
            return Intent.GENERAL_ARTICLE
        if any(re.search(p, query, re.IGNORECASE) for p in UNKNOWN_INTENT_PATTERNS):
            return Intent.UNKNOWN
        if self._guess_entity_type(query) in {
            EntityType.LEAGUE,
            EntityType.COMPETITION,
        }:
            return Intent.GENERAL_ARTICLE
        return Intent.ENTITY_INFO

    def _guess_entity_type(self, name: str) -> EntityType:
        lowered = name.casefold().replace(" ", "")
        if any(hint in lowered for hint in LEAGUE_NAME_HINTS) or lowered.endswith("리그"):
            return EntityType.LEAGUE
        if any(lowered.endswith(suffix) for suffix in TEAM_SUFFIX_HINTS):
            return EntityType.TEAM
        if "올림픽" in lowered or "월드컵" in lowered or "컵" in name:
            return EntityType.COMPETITION
        # Bare person-like single token stays unknown until LLM / entity DB.
        return EntityType.UNKNOWN

    def _extract_keywords(self, query: str) -> list[str]:
        cleaned = re.sub(
            r"[?？!！.。,、\s]+|(?:은|는|이|가|을|를|의|에|에서|으로|로|와|과|도|만|야|냐|니|죠|세요|해요|할|하는|한다)$",
            " ",
            query,
        )
        tokens = [t for t in cleaned.split() if len(t) >= 2]
        # Strip explainer suffixes left on tokens ("프리미어리그란" → "프리미어리그").
        normalized: list[str] = []
        for token in tokens:
            stripped = re.sub(r"(?:이란|란)$", "", token)
            if len(stripped) >= 2:
                normalized.append(stripped)
            elif len(token) >= 2:
                normalized.append(token)
        return normalized or [query]

    def _analyze_with_rules(self, query: str) -> UnderstoodQuery:
        intent = self._detect_intent(query)
        keywords = self._extract_keywords(query)
        entities = (
            [Entity(type=self._guess_entity_type(keywords[0]), name=keywords[0])]
            if keywords
            else []
        )
        confidence = {
            Intent.LIVE_MATCH: 0.9,
            Intent.RECENT_MATCHES: 0.85,
            Intent.GENERAL_ARTICLE: 0.7,
            Intent.ENTITY_INFO: 0.45,
            Intent.UNKNOWN: 0.2,
        }[intent]

        return UnderstoodQuery(
            original_query=query,
            keywords=keywords,
            entities=entities,
            intent=intent,
            confidence=confidence,
        )

    def _normalize_intent(self, value: object, fallback: Intent) -> Intent:
        if value is None:
            return fallback
        text = str(value).strip().casefold()
        for intent in Intent:
            if intent.value == text:
                return intent
        return fallback

    def _normalize_entity_type(self, value: object) -> EntityType:
        if value is None:
            return EntityType.UNKNOWN
        text = str(value).strip().casefold()
        for entity_type in EntityType:
            if entity_type.value == text:
                return entity_type
        return EntityType.UNKNOWN

    def _parse_entities(self, raw: object) -> list[Entity]:
        if not isinstance(raw, list):
            return []
        entities: list[Entity] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            if not name:
                continue
            entities.append(
                Entity(type=self._normalize_entity_type(item.get("type")), name=name)
            )
        return entities

    def _parse_keywords(self, raw: object, fallback: list[str]) -> list[str]:
        if not isinstance(raw, list):
            return fallback
        keywords = [str(k).strip() for k in raw if str(k).strip()]
        return keywords or fallback

    def _build_prompt(self, query: str, mode: str) -> str:
        if mode == "entities_only":
            return (
                "Sports search entity enrichment. Return JSON only with keys: "
                "keywords (string[]), entities ({type, name}[]). "
                f"Allowed entity types: {[t.value for t in EntityType]}. "
                "Normalize names to canonical sports forms when obvious "
                '(e.g. "토트넘" → "토트넘 홋스퍼"). '
                "Do not wrap the JSON in markdown. "
                f'Query: "{query}"'
            )
        return (
            "Analyze this sports search query. Return JSON only with keys: "
            "keywords (string[]), entities ({type, name}[]), intent, confidence (0-1). "
            f"Allowed intent values: {[i.value for i in Intent]}. "
            f"Allowed entity types: {[t.value for t in EntityType]}. "
            "Prefer typed entities (player/team/league/competition) when possible. "
            "Do not wrap the JSON in markdown. "
            f'Query: "{query}"'
        )

    async def _call_llm(self, query: str, mode: str) -> dict:
        prompt = self._build_prompt(query, mode)
        # boto3 is blocking; keep the FastAPI event loop free.
        return await asyncio.to_thread(invoke_json_prompt, prompt)

    async def _enrich_entities_with_llm(
        self, query: str, base: UnderstoodQuery
    ) -> UnderstoodQuery:
        """Keep clear rule intent; ask LLM only for keywords/entities."""
        needs_typing = not base.entities or any(
            e.type == EntityType.UNKNOWN for e in base.entities
        )
        if not needs_typing:
            return base

        data = await self._call_llm(query, mode="entities_only")
        entities = self._parse_entities(data.get("entities")) or base.entities
        keywords = self._parse_keywords(data.get("keywords"), base.keywords)
        return UnderstoodQuery(
            original_query=base.original_query,
            keywords=keywords,
            entities=entities,
            intent=base.intent,
            confidence=base.confidence,
        )

    async def _refine_with_llm(
        self, query: str, base: UnderstoodQuery
    ) -> UnderstoodQuery:
        """Ambiguous intents: allow LLM to refine intent + entities."""
        data = await self._call_llm(query, mode="full")
        intent = self._normalize_intent(data.get("intent"), base.intent)
        entities = self._parse_entities(data.get("entities")) or base.entities
        keywords = self._parse_keywords(data.get("keywords"), base.keywords)

        confidence = data.get("confidence")
        if isinstance(confidence, (int, float)):
            confidence_value = max(0.0, min(1.0, float(confidence)))
        else:
            confidence_value = 0.75 if intent != base.intent else (base.confidence or 0.6)

        return UnderstoodQuery(
            original_query=base.original_query,
            keywords=keywords,
            entities=entities,
            intent=intent,
            confidence=confidence_value,
        )
