from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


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
    id: str
    title: str
    snippet: str
    score: float
    url: str | None = None
    doc_type: str | None = None
    fields: dict = Field(default_factory=dict)


class CardFields(BaseModel):
    model_config = ConfigDict(extra="allow")

    doc_type: str | None = None


class PlayerCardFields(CardFields):
    doc_type: Literal["player"] = "player"
    entity_id: int | None = None
    team: str | None = None
    position: str | None = None
    nationality: str | None = None
    league: str | None = None


class TeamCardFields(CardFields):
    doc_type: Literal["team"] = "team"
    entity_id: int | None = None
    league: str | None = None
    country: str | None = None
    city: str | None = None


class MatchCardFields(CardFields):
    doc_type: Literal["match"] = "match"
    match_id: int | None = None
    status: Literal["scheduled", "live", "finished", "cancelled"]
    minute: int | None = None
    home_team: str
    away_team: str
    home_score: int | None = None
    away_score: int | None = None
    started_at: str | None = None


class ArticleCardFields(CardFields):
    country: str | None = None
    sport: str | None = None


class BaseSearchCard(BaseModel):
    id: str
    title: str
    summary: str
    source_url: str | None = None
    score: float | None = None


class PlayerCard(BaseSearchCard):
    type: Literal["player_card"] = "player_card"
    fields: PlayerCardFields = Field(default_factory=PlayerCardFields)


class TeamCard(BaseSearchCard):
    type: Literal["team_card"] = "team_card"
    fields: TeamCardFields = Field(default_factory=TeamCardFields)


class MatchCard(BaseSearchCard):
    type: Literal["match_card"] = "match_card"
    fields: MatchCardFields


class ArticleCard(BaseSearchCard):
    type: Literal["article_card"] = "article_card"
    fields: ArticleCardFields = Field(default_factory=ArticleCardFields)


SearchCard = Annotated[
    PlayerCard | TeamCard | MatchCard | ArticleCard,
    Field(discriminator="type"),
]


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
