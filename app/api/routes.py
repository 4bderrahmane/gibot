"""REST and Server-Sent Events (SSE) endpoints for UniRAG Bot."""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, File, HTTPException, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from langchain_core.messages import AIMessage, HumanMessage

from app.core.llm import LLMConfigurationError
from app.graph.nodes import extract_text_content
from app.ingestion.loader import SUPPORTED_EXTENSIONS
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
    "rewrite_query": "Low relevance detected - refining search query...",
    "generate": "Synthesizing cited answer...",
    "refuse": "No supporting evidence found - preparing safe refusal...",
}


def _build_turn_input(payload: ChatRequest) -> dict[str, Any]:
    """Create fresh per-turn input while letting LangGraph checkpointer preserve `messages`."""
    return {
        "messages": [HumanMessage(content=payload.message.strip())],
        "source_filter": payload.source_filter or None,
        "standalone_query": "",
        "retrieved_docs": [],
        "relevant_docs": [],
        "rewrite_count": 0,
        "refused": False,
        "citations": [],
        "steps": [],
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
async def health(request: Request) -> HealthResponse:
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
        indexed_chunks=store.count_chunks(),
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
    turn_input = _build_turn_input(payload)
    config = {"configurable": {"thread_id": thread_id}}

    try:
        final_state = await graph.ainvoke(turn_input, config=config)
    except LLMConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Chat graph execution failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process question: {exc}",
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
    turn_input = _build_turn_input(payload)
    config = {"configurable": {"thread_id": thread_id}}

    async def event_generator() -> AsyncGenerator[str, None]:
        yield _sse_event("meta", {"thread_id": thread_id})

        emitted_tokens = False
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

                # Stream tokens live while inside the final `generate` node
                elif kind == "on_chat_model_stream" and node_name == "generate":
                    chunk = event.get("data", {}).get("chunk")
                    if chunk is not None:
                        delta = extract_text_content(getattr(chunk, "content", ""))
                        if delta:
                            emitted_tokens = True
                            yield _sse_event("token", {"content": delta})

                # Capture graph output at completion (works for refuse & non-streaming fallbacks too)
                elif kind == "on_chain_end" and name == "LangGraph":
                    output = event.get("data", {}).get("output")
                    if isinstance(output, dict):
                        final_output = output

            # If no streaming tokens were emitted (e.g., refusal node or mocked model), emit final answer
            if not emitted_tokens:
                messages = final_output.get("messages", [])
                for msg in reversed(messages):
                    if isinstance(msg, AIMessage):
                        text = extract_text_content(msg.content).strip()
                        if text:
                            yield _sse_event("token", {"content": text})
                        break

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
        except Exception as exc:
            logger.exception("SSE stream failed")
            yield _sse_event("error", {"detail": f"Error generating response: {exc}", "code": "internal_error"})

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
async def list_documents(request: Request) -> DocumentListResponse:
    store = request.app.state.store
    docs = store.list_documents()
    return DocumentListResponse(documents=docs, total_chunks=store.count_chunks())


@router.post("/documents/ingest", response_model=IngestResponse, status_code=status.HTTP_201_CREATED)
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

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="File exceeds the 20 MB upload limit.",
        )

    settings = request.app.state.settings
    pipeline = request.app.state.pipeline

    settings.data_raw_dir.mkdir(parents=True, exist_ok=True)
    target_path = settings.data_raw_dir / safe_name
    target_path.write_bytes(raw_bytes)

    try:
        chunks_indexed = pipeline.ingest_file(target_path)
    except Exception as exc:
        logger.exception("Failed to ingest uploaded file %s", safe_name)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Could not parse and index '{safe_name}': {exc}",
        ) from exc

    if chunks_indexed == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"No readable text could be extracted from '{safe_name}'.",
        )

    return IngestResponse(
        source=safe_name,
        chunks_indexed=chunks_indexed,
        message=f"Successfully indexed '{safe_name}' ({chunks_indexed} chunks).",
    )


@router.post("/documents/reindex")
async def reindex_documents(request: Request) -> dict[str, Any]:
    pipeline = request.app.state.pipeline
    summary = pipeline.ingest_directory(reset=True)
    return {
        "reindexed_files": len(summary),
        "total_chunks": sum(summary.values()),
        "details": summary,
    }


@router.delete("/documents/{source}", response_model=DeleteDocumentResponse)
async def delete_document(source: str, request: Request) -> DeleteDocumentResponse:
    safe_name = _sanitize_filename(source)
    store = request.app.state.store
    settings = request.app.state.settings

    deleted = store.delete_by_source(safe_name)
    raw_file = settings.data_raw_dir / safe_name
    if raw_file.exists() and raw_file.is_file():
        raw_file.unlink()

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{safe_name}' was not found in the index.",
        )

    return DeleteDocumentResponse(
        source=safe_name,
        deleted=True,
        message=f"Removed '{safe_name}' from the knowledge base.",
    )
