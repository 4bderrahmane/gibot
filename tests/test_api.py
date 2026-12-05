"""Integration tests for FastAPI routes, SSE streaming, and document management."""

from __future__ import annotations

from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import MemorySaver

from app.core.config import Settings
from app.core.llm import LLMConfigurationError
from app.main import create_app
from app.retrieval.store import HybridVectorStore
from tests.conftest import ScriptedChatModel


def test_health_ui_and_graph_mermaid(
    seeded_store: HybridVectorStore,
    test_settings: Settings,
) -> None:
    app = create_app(
        settings=test_settings,
        store=seeded_store,
        llm_factory=lambda: ScriptedChatModel(),
        checkpointer=MemorySaver(),
        auto_ingest=False,
    )
    with TestClient(app) as client:
        ui_resp = client.get("/")
        assert ui_resp.status_code == 200
        assert "ENSA Berrechid" in ui_resp.text

        health = client.get("/api/v1/health")
        assert health.status_code == 200
        body = health.json()
        assert body["status"] == "ok"
        assert body["indexed_documents"] == 1
        assert body["indexed_chunks"] >= 1

        mermaid = client.get("/api/v1/graph/mermaid")
        assert mermaid.status_code == 200
        assert "grade_documents" in mermaid.json()["mermaid"]


def test_chat_and_sse_streaming_endpoints(
    seeded_store: HybridVectorStore,
    test_settings: Settings,
) -> None:
    app = create_app(
        settings=test_settings,
        store=seeded_store,
        llm_factory=lambda: ScriptedChatModel(grade_sequence=[[0]]),
        checkpointer=MemorySaver(),
        auto_ingest=False,
    )
    with TestClient(app) as client:
        # Standard JSON chat
        resp = client.post("/api/v1/chat", json={"message": "What form do I need to retake a course?"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["thread_id"]
        assert "Form REG-42" in data["answer"]
        assert len(data["citations"]) == 1
        assert data["refused"] is False

        # SSE streaming chat
        with client.stream(
            "POST",
            "/api/v1/chat/stream",
            json={"message": "What form do I need to retake a course?", "thread_id": data["thread_id"]},
        ) as stream_resp:
            assert stream_resp.status_code == 200
            raw_sse = "".join(stream_resp.iter_text())
            assert "event: meta" in raw_sse
            assert "event: status" in raw_sse
            assert "event: token" in raw_sse
            assert "event: done" in raw_sse
            assert "Form REG-42" in raw_sse


def test_document_upload_list_delete_and_validation(
    memory_store: HybridVectorStore,
    test_settings: Settings,
) -> None:
    app = create_app(
        settings=test_settings,
        store=memory_store,
        llm_factory=lambda: ScriptedChatModel(),
        checkpointer=MemorySaver(),
        auto_ingest=False,
    )
    with TestClient(app) as client:
        # Upload valid markdown document
        upload = client.post(
            "/api/v1/documents/ingest",
            files={"file": ("shuttle.md", b"# Shuttle\n\n## Schedule\nRuns every 15 minutes.\n", "text/markdown")},
        )
        assert upload.status_code == 201
        assert upload.json()["chunks_indexed"] >= 1

        # Reject unsupported extension
        bad = client.post(
            "/api/v1/documents/ingest",
            files={"file": ("script.py", b"print('hi')", "text/plain")},
        )
        assert bad.status_code == 400

        # List shows uploaded doc
        listing = client.get("/api/v1/documents")
        assert listing.status_code == 200
        sources = [d["source"] for d in listing.json()["documents"]]
        assert "shuttle.md" in sources

        # Delete removes it cleanly
        deleted = client.delete("/api/v1/documents/shuttle.md")
        assert deleted.status_code == 200
        assert deleted.json()["deleted"] is True

        # Deleting again returns 404
        missing = client.delete("/api/v1/documents/shuttle.md")
        assert missing.status_code == 404


def test_chat_returns_503_when_llm_key_missing(
    seeded_store: HybridVectorStore,
    test_settings: Settings,
) -> None:
    def _missing_key():
        raise LLMConfigurationError("GOOGLE_API_KEY is not set.")

    app = create_app(
        settings=test_settings,
        store=seeded_store,
        llm_factory=_missing_key,
        checkpointer=MemorySaver(),
        auto_ingest=False,
    )
    with TestClient(app) as client:
        resp = client.post("/api/v1/chat", json={"message": "Hello?"})
        assert resp.status_code == 503
        assert "GOOGLE_API_KEY" in resp.json()["detail"]
