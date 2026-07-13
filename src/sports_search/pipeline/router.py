from enum import StrEnum

from sports_search.models.schemas import UnderstoodQuery


class RouteTarget(StrEnum):
    STATIC_DOCUMENTS = "static_documents"
    ENTITY_LIVE = "entity_live"
    ENTITY_MATCHES = "entity_matches"


class SearchRouter:
    """Routes understood queries to the appropriate retrieval path."""

    def route(self, understood: UnderstoodQuery) -> RouteTarget:
        if understood.intent == "live_match":
            return RouteTarget.ENTITY_LIVE
        if understood.intent == "recent_matches":
            return RouteTarget.ENTITY_MATCHES
        return RouteTarget.STATIC_DOCUMENTS
