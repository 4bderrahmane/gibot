"""FastAPI application entrypoint with lifespan management and static web UI."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.language_models.chat_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app.api.routes import router as api_router
from app.core.config import Settings
from app.core.llm import get_chat_model
from app.core.logging import setup_logging
from app.graph.workflow import build_rag_graph
from app.ingestion.pipeline import IngestionPipeline
from app.retrieval.store import HybridVectorStore

logger = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).parent / "static"


def create_app(
    *,
    settings: Settings | None = None,
    store: HybridVectorStore | None = None,
    llm_factory: Callable[[], BaseChatModel] | None = None,
    checkpointer: BaseCheckpointSaver | None = None,
    auto_ingest: bool = True,
) -> FastAPI:
    """Application factory supporting both production boot and clean test injection."""
    injected_settings = settings is not None
    active_settings = settings or Settings()
    setup_logging(active_settings.log_level)

    def _live_settings() -> Settings:
        """Re-read .env dynamically if LLM key was added after server startup."""
        nonlocal active_settings
        if not injected_settings and not active_settings.is_llm_configured():
            refreshed = Settings()
            if refreshed.is_llm_configured():
                active_settings = refreshed
                app.state.settings = refreshed
        return active_settings

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        owns_store = store is None
        active_store = store or HybridVectorStore(active_settings)
        pipeline = IngestionPipeline(active_store, active_settings)

        # Auto-seed from data/raw/ if the Qdrant collection is empty on first startup
        if (
            auto_ingest
            and active_store.count_chunks() == 0
            and active_settings.data_raw_dir.exists()
        ):
            summary = pipeline.ingest_directory()
            if summary:
                logger.info(
                    "Auto-ingested %d files (%d chunks) on startup.",
                    len(summary),
                    sum(summary.values()),
                )

        active_llm_factory = llm_factory or (
            lambda: get_chat_model(_live_settings(), streaming=True)
        )

        app.state.settings = active_settings
        app.state.live_settings = _live_settings
        app.state.store = active_store
        app.state.pipeline = pipeline

        if checkpointer is not None:
            app.state.graph = build_rag_graph(
                store=active_store,
                settings=active_settings,
                llm_factory=active_llm_factory,
                checkpointer=checkpointer,
            )
            try:
                yield
            finally:
                if owns_store:
                    active_store.close()
        else:
            active_settings.checkpoint_db_path.parent.mkdir(parents=True, exist_ok=True)
            async with AsyncSqliteSaver.from_conn_string(
                str(active_settings.checkpoint_db_path)
            ) as sqlite_saver:
                app.state.graph = build_rag_graph(
                    store=active_store,
                    settings=active_settings,
                    llm_factory=active_llm_factory,
                    checkpointer=sqlite_saver,
                )
                logger.info(
                    "UniRAG Assistant ready (LLM=%s/%s, configured=%s, chunks=%d)",
                    active_settings.llm_provider,
                    active_settings.llm_model,
                    active_settings.is_llm_configured(),
                    active_store.count_chunks(),
                )
                try:
                    yield
                finally:
                    if owns_store:
                        active_store.close()

    app = FastAPI(
        title=active_settings.app_name,
        version=active_settings.app_version,
        description=(
            "Corrective RAG Q&A Assistant powered by LangChain, LangGraph, "
            "Qdrant Hybrid Search (Dense + BM25), Gemini API, and FastAPI."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router)

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    async def serve_ui() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    return app


app = create_app()
