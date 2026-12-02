"""Application settings, loaded from AIFORGE_* environment variables (see .env.example)."""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_SECRET = "dev-only-insecure-secret-change-me-32bytes!!"  # noqa: S105 - dev default, rejected in production


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AIFORGE_", env_file=("../.env", ".env"), extra="ignore"
    )

    env: Literal["development", "test", "production"] = "development"
    db_url: str = "postgresql+psycopg://aiforge:change-me@localhost:5432/aiforge"
    cors_origins: str = "http://localhost:3000"

    jwt_secret: str = _DEV_SECRET
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    password_reset_minutes: int = 60
    invitation_days: int = 7

    max_failed_logins: int = 5
    lockout_minutes: int = 15
    rate_limit_enabled: bool = True
    auth_rate_limit_per_minute: int = 20
    max_request_bytes: int = 1_000_000

    # AI providers. Keys stay on the backend and are never returned by the API or written to logs.
    openai_api_key: SecretStr | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    ollama_base_url: str = "http://localhost:11434"
    # The offline demo model returns template output so the platform can be tried without a key.
    # It is never available in production.
    enable_demo_provider: bool = True
    ai_timeout_seconds: float = 90.0
    ai_max_attempts: int = 2
    ai_backoff_seconds: float = 1.0
    ai_max_context_chars: int = 40_000
    # A model you fine-tuned yourself, served over an OpenAI-compatible API (vLLM, llama.cpp, Ollama).
    custom_llm_base_url: str = ""
    custom_llm_api_key: SecretStr | None = None

    # Project memory (RAG). Vectors have a fixed size of 768; the "hash" embedder is an offline
    # lexical stand-in for development and tests and is rejected in production.
    embedding_provider: Literal["hash", "openai", "ollama"] = "hash"
    embedding_model: str = ""
    rag_chunk_chars: int = 900
    rag_chunk_overlap: int = 120
    max_upload_bytes: int = 5_000_000

    # Encrypts stored integration credentials (GitHub tokens, webhook secrets). In development it
    # falls back to the JWT secret; production must set its own value.
    credential_encryption_key: SecretStr | None = None
    github_api_url: str = "https://api.github.com"
    osv_api_url: str = "https://api.osv.dev"
    public_api_url: str = "http://localhost:8000"

    @model_validator(mode="after")
    def _reject_insecure_production(self) -> "Settings":
        if self.env == "production" and (
            self.jwt_secret == _DEV_SECRET or len(self.jwt_secret) < 32
        ):
            raise ValueError(
                "AIFORGE_JWT_SECRET must be a unique value of 32+ characters in production"
            )
        if self.env == "production" and (
            self.credential_encryption_key is None
            or len(self.credential_encryption_key.get_secret_value()) < 32
        ):
            raise ValueError(
                "AIFORGE_CREDENTIAL_ENCRYPTION_KEY must be 32+ characters in production"
            )
        if self.env == "production" and self.embedding_provider == "hash":
            raise ValueError("AIFORGE_EMBEDDING_PROVIDER must be openai or ollama in production")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def cookie_secure(self) -> bool:
        return self.env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
