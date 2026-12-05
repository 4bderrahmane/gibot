"""Typed application settings powered by pydantic-settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized environment-driven configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # App metadata
    app_name: str = "ENSA Berrechid UniRAG Assistant"
    app_version: str = "0.1.0"
    log_level: str = "INFO"

    # LLM configuration
    llm_provider: Literal["google", "openai", "groq", "ollama"] = "google"
    llm_model: str = "gemini-3.5-flash-lite"
    llm_temperature: float = Field(default=0.1, ge=0.0, le=2.0)

    google_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    ollama_base_url: str = "http://localhost:11434"

    # Embedding configuration
    embedding_provider: Literal["fastembed", "google", "openai"] = "fastembed"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    sparse_embedding_model: str = "Qdrant/bm25"

    # Qdrant configuration
    qdrant_path: Path = Path("data/storage/qdrant")
    qdrant_url: str | None = None
    qdrant_api_key: SecretStr | None = None
    qdrant_collection: str = "university_docs"

    # Storage & RAG tuning
    data_raw_dir: Path = Path("data/raw")
    checkpoint_db_path: Path = Path("data/storage/checkpoints.sqlite")
    chunk_size: int = Field(default=1400, ge=150, le=4000)
    chunk_overlap: int = Field(default=200, ge=0, le=1000)
    retrieval_top_k: int = Field(default=6, ge=1, le=20)
    max_query_rewrites: int = Field(default=1, ge=0, le=3)
    enable_document_grading: bool = True

    @model_validator(mode="after")
    def _normalize_keys(self) -> Settings:
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE")
        # Allow either GOOGLE_API_KEY or GEMINI_API_KEY seamlessly
        if not self.google_api_key and self.gemini_api_key:
            self.google_api_key = self.gemini_api_key
        if self.qdrant_url is not None and not self.qdrant_url.strip():
            self.qdrant_url = None
        return self

    @property
    def active_google_api_key(self) -> str | None:
        if self.google_api_key and self.google_api_key.get_secret_value().strip():
            return self.google_api_key.get_secret_value().strip()
        return None

    def is_llm_configured(self) -> bool:
        """Check whether the currently selected LLM provider has credentials configured."""
        if self.llm_provider == "ollama":
            return True
        if self.llm_provider == "google":
            return bool(self.active_google_api_key)
        if self.llm_provider == "openai":
            return bool(self.openai_api_key and self.openai_api_key.get_secret_value().strip())
        if self.llm_provider == "groq":
            return bool(self.groq_api_key and self.groq_api_key.get_secret_value().strip())
        return False


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
