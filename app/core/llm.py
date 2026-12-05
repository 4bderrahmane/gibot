"""Provider-agnostic factories for Chat LLMs and Embeddings."""

from __future__ import annotations

import logging
from typing import Any

from fastembed import TextEmbedding
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel

from app.core.config import Settings

logger = logging.getLogger(__name__)


class LLMConfigurationError(RuntimeError):
    """Raised when an LLM or embedding provider is missing required credentials or packages."""


class LocalFastEmbedEmbeddings(Embeddings):
    """Lightweight LangChain Embeddings wrapper around Qdrant's FastEmbed (ONNX CPU)."""

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5") -> None:
        self.model_name = model_name
        logger.info("Loading local FastEmbed model: %s", model_name)
        self._model = TextEmbedding(model_name=model_name)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return [vec.tolist() for vec in self._model.embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        vec = next(self._model.query_embed(text))
        return vec.tolist()


def get_embeddings(settings: Settings) -> Embeddings:
    """Create dense embedding model configured via settings."""
    provider = settings.embedding_provider

    if provider == "fastembed":
        return LocalFastEmbedEmbeddings(model_name=settings.embedding_model)

    if provider == "google":
        api_key = settings.active_google_api_key
        if not api_key:
            raise LLMConfigurationError(
                "GOOGLE_API_KEY is required when EMBEDDING_PROVIDER=google."
            )
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        model_name = (
            settings.embedding_model
            if "embedding" in settings.embedding_model
            else "gemini-embedding-001"
        )
        return GoogleGenerativeAIEmbeddings(model=model_name, google_api_key=api_key)

    if provider == "openai":
        api_key = settings.openai_api_key.get_secret_value() if settings.openai_api_key else None
        if not api_key:
            raise LLMConfigurationError(
                "OPENAI_API_KEY is required when EMBEDDING_PROVIDER=openai."
            )
        try:
            from langchain_openai import OpenAIEmbeddings
        except ImportError as exc:
            raise LLMConfigurationError(
                "Install optional dependency 'openai' (`uv sync --extra openai`) to use OpenAI embeddings."
            ) from exc
        return OpenAIEmbeddings(model=settings.embedding_model, api_key=api_key)

    raise LLMConfigurationError(f"Unsupported embedding provider: {provider}")


def get_chat_model(
    settings: Settings,
    *,
    temperature: float | None = None,
    streaming: bool = False,
) -> BaseChatModel:
    """Create chat LLM configured via settings. Supports switching providers in .env."""
    provider = settings.llm_provider
    temp = settings.llm_temperature if temperature is None else temperature

    if provider == "google":
        api_key = settings.active_google_api_key
        if not api_key:
            raise LLMConfigurationError(
                "GOOGLE_API_KEY is not set. Add your free Gemini API key to .env "
                "(get one at https://aistudio.google.com/apikey) and restart the server."
            )
        from langchain_google_genai import ChatGoogleGenerativeAI

        # Gemini 3+ models use fixed sampling defaults and warn if temperature is set
        effective_temp = None if settings.llm_model.startswith(("gemini-3", "gemini-4")) else temp
        return ChatGoogleGenerativeAI(
            model=settings.llm_model,
            google_api_key=api_key,
            temperature=effective_temp,
        )

    if provider == "openai":
        api_key = settings.openai_api_key.get_secret_value() if settings.openai_api_key else None
        if not api_key:
            raise LLMConfigurationError("OPENAI_API_KEY is not set in .env.")
        try:
            from langchain_openai import ChatOpenAI
        except ImportError as exc:
            raise LLMConfigurationError(
                "Install optional dependency (`uv sync --extra openai`) to use OpenAI."
            ) from exc
        return ChatOpenAI(
            model=settings.llm_model,
            api_key=api_key,
            temperature=temp,
            streaming=streaming,
        )

    if provider == "groq":
        api_key = settings.groq_api_key.get_secret_value() if settings.groq_api_key else None
        if not api_key:
            raise LLMConfigurationError("GROQ_API_KEY is not set in .env.")
        try:
            from langchain_groq import ChatGroq
        except ImportError as exc:
            raise LLMConfigurationError(
                "Install optional dependency (`uv sync --extra groq`) to use Groq."
            ) from exc
        kwargs: dict[str, Any] = {
            "model": settings.llm_model,
            "api_key": api_key,
            "temperature": temp,
            "streaming": streaming,
        }
        return ChatGroq(**kwargs)

    if provider == "ollama":
        try:
            from langchain_ollama import ChatOllama
        except ImportError as exc:
            raise LLMConfigurationError(
                "Install optional dependency (`uv sync --extra ollama`) to use Ollama."
            ) from exc
        return ChatOllama(
            model=settings.llm_model,
            base_url=settings.ollama_base_url,
            temperature=temp,
        )

    raise LLMConfigurationError(f"Unsupported LLM provider: {provider}")
