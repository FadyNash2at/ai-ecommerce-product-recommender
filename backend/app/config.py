from typing import List, Union
import os
from urllib.parse import urlsplit, parse_qsl, urlencode, urlunsplit
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator


class Settings(BaseSettings):
    PROJECT_NAME: str = "E-Commerce Product Recommender API"
    VERSION: str = "1.0.0"
    API_PREFIX: str = "/api"

    DATABASE_URL: str = Field(
        default="sqlite+aiosqlite:///./ecommerce.db",
        description="Async database connection string"
    )
    DB_NULLPOOL: bool = Field(
        default=False,
        description="Disable connection pooling (tests only)"
    )
    GEMINI_API_KEY: str = Field(
        default="",
        description="Google Gemini Studio API Key"
    )
    GEMINI_MODEL: str = Field(
        default="gemini-3.5-flash-lite",
        description="Gemini model identifier"
    )
    CORS_ORIGINS: Union[str, List[str]] = Field(
        default=["http://localhost:5173", "http://localhost:3000", "http://127.0.0.1:5173", "http://127.0.0.1:3000", "http://localhost:80"],
        description="Allowed origins for CORS"
    )
    SEED_SYNC_PRODUCTS: bool = Field(
        default=False,
        description="If true, upsert products from mock_products.json on startup"
    )
    SEED_SYNTHETIC_USERS: bool = Field(
        default=True,
        description="If true, seed synthetic persona sessions and co-like interactions at startup"
    )
    RECOMMENDATION_CACHE_TTL_SECONDS: int = Field(
        default=600,
        description="TTL for recommendation cache in seconds (0 disables caching)"
    )
    RECOMMENDATION_CACHE_MAX_ENTRIES: int = Field(
        default=500,
        description="Maximum entries stored in recommendation cache before eviction"
    )
    GEMINI_TIMEOUT_SECONDS: float = Field(
        default=10.0,
        description="Timeout for Google Gemini API calls in seconds"
    )
    GEMINI_COOLDOWN_SECONDS: int = Field(
        default=60,
        description="Cooldown duration in seconds after encountering HTTP 429 rate limit"
    )
    DEBUG_AI: bool = Field(
        default=False,
        description="If true, expose raw prompt and LLM response in AI metadata"
    )

    @field_validator("DATABASE_URL", mode="before")
    def normalize_database_url(cls, v: str) -> str:
        if not isinstance(v, str) or v.startswith("sqlite"):
            return v
        parsed = urlsplit(v)
        scheme = parsed.scheme
        if scheme in ("postgres", "postgresql"):
            scheme = "postgresql+asyncpg"

        query_params = parse_qsl(parsed.query, keep_blank_values=True)
        filtered_params = [
            (k, val) for k, val in query_params if k not in ("sslmode", "channel_binding")
        ]
        new_query = urlencode(filtered_params)

        return urlunsplit((scheme, parsed.netloc, parsed.path, new_query, parsed.fragment))

    @field_validator("CORS_ORIGINS", mode="before")
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()
