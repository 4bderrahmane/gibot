"""REST and Server-Sent Events (SSE) endpoints for UniRAG Bot."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, File, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse, StreamingResponse
from langchain_core.messages import AIMessage

from app.core.llm import LLMConfigurationError
from app.graph.nodes import extract_text_content
from app.graph.state import new_turn
from app.ingestion.loader import SUPPORTED_EXTENSIONS
from app.ingestion.pipeline import InvalidDocument
from app.schemas.api import (
    ChatRequest,
    ChatResponse,
    Citation,
    DeleteDocumentResponse,
    DocumentListResponse,
    GraphDiagramResponse,
    HealthResponse,
    IngestResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["UniRAG API"])

MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB

NODE_STATUS_LABELS: dict[str, str] = {
    "contextualize_query": "Analyzing question & chat context...",
    "retrieve": "Searching university docs (Hybrid Dense + BM25)...",
    "grade_documents": "Evaluating passage relevance...",
    "rewrite_query": "Searching for missing evidence...",
    "generate": "Synthesizing cited answer...",
    "refuse": "Preparing the reason for abstaining...",
}


def _sse_event(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _sanitize_filename(filename: str | None) -> str:
    if not filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename is required.",
        )
    safe = Path(filename).name.strip()
    if not safe or safe.startswith(".") or "/" in safe or "\\" in safe:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename.",
        )
    return safe


@router.get("/health", response_model=HealthResponse)
def health(request: Request) -> HealthResponse:
    live_fn = getattr(request.app.state, "live_settings", None)
    settings = live_fn() if callable(live_fn) else request.app.state.settings
    store = request.app.state.store
    docs = store.list_documents()
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        version=settings.app_version,
        llm_provider=settings.llm_provider,
        llm_model=settings.llm_model,
        llm_configured=settings.is_llm_configured(),
        embedding_provider=settings.embedding_provider,
        embedding_model=settings.embedding_model,
        vector_store="qdrant-remote" if settings.qdrant_url else "qdrant-local",
        indexed_documents=len(docs),
        indexed_chunks=sum(d.chunk_count for d in docs),
    )


@router.get("/graph/mermaid", response_model=GraphDiagramResponse)
async def graph_mermaid(request: Request) -> GraphDiagramResponse:
    graph = request.app.state.graph
    mermaid = graph.get_graph().draw_mermaid()
    return GraphDiagramResponse(mermaid=mermaid)


@router.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, request: Request) -> ChatResponse:
    graph = request.app.state.graph
    thread_id = payload.thread_id or str(uuid.uuid4())
    turn_input = new_turn(payload.message, payload.source_filter)
    config = {"configurable": {"thread_id": thread_id}}

    try:
        final_state = await graph.ainvoke(turn_input, config=config)
    except LLMConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except Exception as exc:
        logger.exception("Chat graph execution failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not process the question. Check the server log.",
        ) from exc

    messages = final_state.get("messages", [])
    answer = ""
    for msg in reversed(messages):
        if isinstance(msg, AIMessage):
            answer = extract_text_content(msg.content).strip()
            break

    citations = [Citation(**c) for c in final_state.get("citations", [])]
    return ChatResponse(
        thread_id=thread_id,
        answer=answer,
        citations=citations,
        standalone_query=final_state.get("standalone_query", payload.message),
        rewritten=final_state.get("rewrite_count", 0) > 0,
        refused=bool(final_state.get("refused", False)),
        steps=list(final_state.get("steps", [])),
    )


@router.post("/chat/stream")
async def chat_stream(payload: ChatRequest, request: Request) -> StreamingResponse:
    """Stream LangGraph node status updates and live LLM tokens over SSE."""
    graph = request.app.state.graph
    thread_id = payload.thread_id or str(uuid.uuid4())
    turn_input = new_turn(payload.message, payload.source_filter)
    config = {"configurable": {"thread_id": thread_id}}

    async def event_generator() -> AsyncGenerator[str, None]:
        yield _sse_event("meta", {"thread_id": thread_id})

        seen_steps: list[str] = []
        final_output: dict[str, Any] = {}

        try:
            async for event in graph.astream_events(turn_input, config=config, version="v2"):
                kind = event.get("event", "")
                name = event.get("name", "")
                metadata = event.get("metadata") or {}
                node_name = metadata.get("langgraph_node")

                # Emit live LangGraph node transition badges
                if kind == "on_chain_start" and name in NODE_STATUS_LABELS:
                    seen_steps.append(name)
                    yield _sse_event(
                        "status",
                        {"node": name, "label": NODE_STATUS_LABELS[name]},
                    )

                elif kind == "on_chat_model_start" and node_name == "generate":
                    yield _sse_event("draft_start", {})
                elif kind == "on_chat_model_stream" and node_name == "generate":
                    chunk = event.get("data", {}).get("chunk")
                    if chunk is not None:
                        delta = extract_text_content(getattr(chunk, "content", ""))
                        if delta:
                            yield _sse_event("draft", {"content": delta})

                # Capture graph output at completion (works for refuse & non-streaming fallbacks too)
                elif kind == "on_chain_end" and name == "LangGraph":
                    output = event.get("data", {}).get("output")
                    if isinstance(output, dict):
                        final_output = output

            messages = final_output.get("messages", [])
            if not messages or not isinstance(messages[-1], AIMessage):
                raise RuntimeError("Graph finished without an answer")
            answer = extract_text_content(messages[-1].content).strip()
            yield _sse_event("token", {"content": answer})

            yield _sse_event(
                "done",
                {
                    "thread_id": thread_id,
                    "citations": final_output.get("citations", []),
                    "standalone_query": final_output.get("standalone_query", payload.message),
                    "rewritten": final_output.get("rewrite_count", 0) > 0,
                    "refused": bool(final_output.get("refused", False)),
                    "steps": final_output.get("steps") or seen_steps,
                },
            )

        except LLMConfigurationError as exc:
            yield _sse_event("error", {"detail": str(exc), "code": "llm_not_configured"})
        except Exception:
            logger.exception("SSE stream failed")
            yield _sse_event(
                "error",
                {
                    "detail": "Could not finish the answer. Check the server log.",
                    "code": "internal_error",
                },
            )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/documents", response_model=DocumentListResponse)
def list_documents(request: Request) -> DocumentListResponse:
    store = request.app.state.store
    docs = store.list_documents()
    return DocumentListResponse(documents=docs, total_chunks=sum(d.chunk_count for d in docs))


@router.post(
    "/documents/ingest", response_model=IngestResponse, status_code=status.HTTP_201_CREATED
)
async def ingest_document(
    request: Request,
    file: Annotated[UploadFile, File(...)],
) -> IngestResponse:
    safe_name = _sanitize_filename(file.filename)
    suffix = Path(safe_name).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{suffix}'. Allowed: {sorted(SUPPORTED_EXTENSIONS)}",
        )

    raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty."
        )
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="File exceeds the 20 MB upload limit.",
        )

    try:
        chunks_indexed = await asyncio.to_thread(
            request.app.state.pipeline.upload, safe_name, raw_bytes
        )
    except InvalidDocument as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Upload failed")
        raise HTTPException(
            status_code=500, detail="Indexing failed. Check the server log."
        ) from exc

    return IngestResponse(
        source=safe_name,
        chunks_indexed=chunks_indexed,
        message=f"Successfully indexed '{safe_name}' ({chunks_indexed} chunks).",
    )


@router.post("/documents/reindex")
def reindex_documents(request: Request) -> dict[str, Any]:
    pipeline = request.app.state.pipeline
    try:
        summary = pipeline.ingest_directory(reset=True)
    except InvalidDocument as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "reindexed_files": len(summary),
        "total_chunks": sum(summary.values()),
        "details": summary,
    }


@router.delete("/documents/{source}", response_model=DeleteDocumentResponse)
def delete_document(source: str, request: Request) -> DeleteDocumentResponse:
    safe_name = _sanitize_filename(source)
    if not request.app.state.pipeline.delete(safe_name):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{safe_name}' was not found in the index.",
        )

    return DeleteDocumentResponse(
        source=safe_name,
        deleted=True,
        message=f"Removed '{safe_name}' from the knowledge base.",
    )


@router.get("/documents/{source}/file")
def original_document(source: str, request: Request) -> FileResponse:
    name = _sanitize_filename(source)
    path = request.app.state.settings.data_raw_dir / name
    if (
        path.suffix.lower() not in SUPPORTED_EXTENSIONS
        or path.is_symlink()
        or not path.is_file()
        or not request.app.state.store.has_source(name)
    ):
        raise HTTPException(status_code=404, detail="Original document unavailable.")
    media = "application/pdf" if path.suffix.lower() == ".pdf" else "text/plain"
    return FileResponse(
        path,
        media_type=media,
        filename=name,
        content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff"},
    )
