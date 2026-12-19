"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the FastAPI backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    vllm_base_url: str = "http://localhost:8000"
    vllm_model: str = "Qwen/Qwen3-0.6B"
    api_host: str = "0.0.0.0"
    api_port: int = 8080
    # Seconds for connecting to and waiting on vLLM responses.
    vllm_timeout: float = 120.0
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
