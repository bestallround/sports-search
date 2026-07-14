from enum import StrEnum

from pydantic import BaseModel, Field


class Intent(StrEnum):
    ENTITY_INFO = "entity_info"
    LIVE_MATCH = "live_match"
    RECENT_MATCHES = "recent_matches"
    GENERAL_ARTICLE = "general_article"
    UNKNOWN = "unknown"


class EntityType(StrEnum):
    PLAYER = "player"
    TEAM = "team"
    LEAGUE = "league"
    COMPETITION = "competition"
    ARTICLE = "article"
    UNKNOWN = "unknown"


class Entity(BaseModel):
    type: EntityType = EntityType.UNKNOWN
    name: str


class UnderstoodQuery(BaseModel):
    original_query: str
    keywords: list[str] = Field(default_factory=list)
    entities: list[Entity] = Field(default_factory=list)
    intent: Intent = Intent.ENTITY_INFO
    confidence: float | None = None


class SearchResultItem(BaseModel):
    title: str
    snippet: str
    score: float
    url: str | None = None
    doc_type: str | None = None
    fields: dict = Field(default_factory=dict)


class SearchCard(BaseModel):
    type: str
    id: str | None = None
    title: str
    summary: str
    source_url: str | None = None
    score: float | None = None
    fields: dict = Field(default_factory=dict)


class SearchMeta(BaseModel):
    schema_version: str = "v1"
    sources: list[str] = Field(default_factory=list)
    took_ms: int = 0
    route: str | None = None


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)


class SearchResponse(BaseModel):
    query: str
    understood: UnderstoodQuery
    cards: list[SearchCard] = Field(default_factory=list)
    results: list[SearchResultItem] = Field(default_factory=list)
    meta: SearchMeta = Field(default_factory=SearchMeta)


class HealthResponse(BaseModel):
    status: str
    database: str
