import json
import re

import httpx

from sports_search.config import settings
from sports_search.models.schemas import Entity, UnderstoodQuery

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


class QueryUnderstandingService:
    """Extracts keywords and entities from a raw search query.

    Uses OpenAI when API key is configured; otherwise falls back to a simple
    rule-based parser suitable for local prototyping.
    """

    async def analyze(self, query: str) -> UnderstoodQuery:
        stripped = query.strip()
        if settings.openai_api_key:
            return await self._analyze_with_llm(stripped)
        return self._analyze_with_rules(stripped)

    def _detect_intent(self, query: str) -> str:
        if any(re.search(p, query, re.IGNORECASE) for p in LIVE_INTENT_PATTERNS):
            return "live_match"
        if any(re.search(p, query, re.IGNORECASE) for p in RECENT_INTENT_PATTERNS):
            if re.search(r"경기|매치|game|match", query, re.IGNORECASE):
                return "recent_matches"
        if any(re.search(p, query, re.IGNORECASE) for p in GENERAL_INTENT_PATTERNS):
            return "general_article"
        return "entity_info"

    def _analyze_with_rules(self, query: str) -> UnderstoodQuery:
        intent = self._detect_intent(query)

        # Drop common Korean particles/question words for keyword extraction.
        cleaned = re.sub(
            r"[?？!！.。,、\s]+|(?:은|는|이|가|을|를|의|에|에서|으로|로|와|과|도|만|야|냐|니|죠|세요|해요|할|하는|한다)$",
            " ",
            query,
        )
        tokens = [t for t in cleaned.split() if len(t) >= 2]
        keywords = tokens or [query]

        entities = [Entity(type="unknown", name=keywords[0])] if keywords else []

        return UnderstoodQuery(
            original_query=query,
            keywords=keywords,
            entities=entities,
            intent=intent,
        )

    async def _analyze_with_llm(self, query: str) -> UnderstoodQuery:
        prompt = (
            "Analyze this sports search query. Return JSON only with keys: "
            'keywords (string[]), entities ({type, name}[]), intent '
            '(one of: entity_info, live_match, recent_matches, general_article, unknown). '
            f'Query: "{query}"'
        )
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json={
                    "model": settings.openai_model,
                    "messages": [{"role": "user", "content": prompt}],
                    "response_format": {"type": "json_object"},
                    "temperature": 0,
                },
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            data = json.loads(content)

        entities = [Entity(**e) for e in data.get("entities", [])]
        return UnderstoodQuery(
            original_query=query,
            keywords=data.get("keywords") or [query],
            entities=entities,
            intent=data.get("intent", "entity_info"),
        )
