from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+asyncpg://sports:sports@localhost:5432/sports_search"
    app_env: str = "development"

    # Hybrid query understanding: rules always; Bedrock LLM when enabled
    bedrock_enabled: bool = False
    bedrock_region: str = "ap-northeast-2"
    bedrock_model_id: str = "anthropic.claude-3-haiku-20240307-v1:0"

    # Phase F: retrieval-grounded AI card summaries (Bedrock; optional)
    ai_summary_enabled: bool = False
    ai_summary_max_items: int = 3
    ai_summary_timeout_ms: int = 4000
    ai_summary_max_chars: int = 200
    ai_summary_min_snippet_chars: int = 20
    ai_summary_max_input_chars: int = 1200
    ai_summary_max_tokens: int = 180
    ai_summary_model_id: str | None = None

    search_limit: int = 10
    search_logging_enabled: bool = True

    # API-Football (https://www.api-football.com/) — key via env only
    api_football_key: str | None = None
    api_football_base_url: str = "https://v3.football.api-sports.io"

    # Search ranking weights (prototype title-boost tuning)
    title_similarity_weight: float = 3.0
    body_similarity_weight: float = 0.5
    fts_rank_weight: float = 1.0
    title_exact_bonus: float = 5.0
    title_contains_bonus: float = 1.5


settings = Settings()
