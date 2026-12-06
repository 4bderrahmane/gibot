"""Pydantic v2 request and response contracts for the FastAPI backend."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class Citation(BaseModel):
    """A source chunk supporting the generated answer."""

    index: int = Field(..., description="1-based citation number referenced in the answer")
    source: str = Field(..., description="Document filename")
    page: int | None = Field(default=None, description="1-based page number (if PDF)")
    section: str | None = Field(default=None, description="Section heading if available")
    excerpt: str = Field(..., description="Full cited passage")
    source_url: str | None = None
    ocr: bool = False


class ChatRequest(BaseModel):
    """Payload for sending a question to the RAG assistant."""

    message: str = Field(..., min_length=1, max_length=2000, description="User question")
    thread_id: str | None = Field(
        default=None,
        max_length=128,
        description="Conversation thread ID for multi-turn memory. Generated if omitted.",
    )
    source_filter: str | None = Field(
        default=None,
        description="Optional document filename to restrict retrieval to a single source.",
    )

    @field_validator("message")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter a question.")
        return value.strip()


class ChatResponse(BaseModel):
    """Structured answer returned by POST /api/v1/chat."""

    thread_id: str
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    standalone_query: str
    rewritten: bool = False
    refused: bool = False
    steps: list[str] = Field(default_factory=list)


class DocumentInfo(BaseModel):
    """Summary of an indexed document in Qdrant."""

    source: str
    file_type: str
    chunk_count: int
    pages: int | None = None


class DocumentListResponse(BaseModel):
    documents: list[DocumentInfo]
    total_chunks: int


class IngestResponse(BaseModel):
    source: str
    chunks_indexed: int
    message: str


class DeleteDocumentResponse(BaseModel):
    source: str
    deleted: bool
    message: str


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    llm_provider: str
    llm_model: str
    llm_configured: bool
    embedding_provider: str
    embedding_model: str
    vector_store: str
    indexed_documents: int
    indexed_chunks: int


class GraphDiagramResponse(BaseModel):
    mermaid: str
