"""Best-effort search request logging for Phase G analytics."""

from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from sports_search.config import settings
from sports_search.db.models import SearchLog
from sports_search.models.schemas import SearchResponse

logger = logging.getLogger(__name__)


async def log_search(session: AsyncSession, response: SearchResponse) -> None:
    """Persist one search_logs row. Never raises to the request path."""
    if not settings.search_logging_enabled:
        return

    try:
        card_count = len(response.cards)
        result_count = len(response.results)
        no_result = card_count == 0 and result_count == 0
        top_card_type = response.cards[0].type if response.cards else None
        intent = response.understood.intent
        intent_value = intent.value if hasattr(intent, "value") else str(intent)

        session.add(
            SearchLog(
                query=response.query,
                intent=intent_value,
                route=response.meta.route,
                sources=list(response.meta.sources or []),
                card_count=card_count,
                result_count=result_count,
                no_result=no_result,
                took_ms=response.meta.took_ms,
                top_card_type=top_card_type,
            )
        )
        await session.commit()
    except Exception:
        logger.exception("Failed to write search_log; continuing without analytics")
        try:
            await session.rollback()
        except Exception:
            logger.exception("Failed to rollback after search_log error")
