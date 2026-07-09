from pydantic import BaseModel, Field


class Entity(BaseModel):
    type: str
    name: str


class UnderstoodQuery(BaseModel):
    original_query: str
    keywords: list[str] = Field(default_factory=list)
    entities: list[Entity] = Field(default_factory=list)
    intent: str = "entity_info"


class SearchResultItem(BaseModel):
    title: str
    snippet: str
    score: float
    url: str | None = None
    doc_type: str | None = None


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)


class SearchResponse(BaseModel):
    query: str
    understood: UnderstoodQuery
    results: list[SearchResultItem]


class HealthResponse(BaseModel):
    status: str
    database: str
