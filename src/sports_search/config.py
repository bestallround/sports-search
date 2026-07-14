from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+asyncpg://sports:sports@localhost:5432/sports_search"
    app_env: str = "development"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    search_limit: int = 10

    # Search ranking weights (prototype title-boost tuning)
    title_similarity_weight: float = 3.0
    body_similarity_weight: float = 0.5
    fts_rank_weight: float = 1.0
    title_exact_bonus: float = 5.0
    title_contains_bonus: float = 1.5


settings = Settings()
