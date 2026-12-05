"""State definition for the Corrective RAG LangGraph workflow."""

from __future__ import annotations

from typing import Annotated, Any, TypedDict

from langchain_core.documents import Document
from langchain_core.messages import AnyMessage, HumanMessage
from langgraph.graph.message import add_messages


class RAGState(TypedDict):
    """Typed state flowing through every node of the LangGraph workflow.

    Note on checkpointer persistence:
    `messages` accumulates across turns via `add_messages` so multi-turn memory works
    automatically per `thread_id`. Per-turn retrieval/routing fields are reset at the
    start of each user turn when invoking the graph.
    """

    messages: Annotated[list[AnyMessage], add_messages]
    source_filter: str | None
    standalone_query: str
    retrieved_docs: list[Document]
    relevant_docs: list[Document]
    question: str
    missing: str
    failure: str
    rewrite_count: int
    refused: bool
    citations: list[dict[str, Any]]
    steps: list[str]


def new_turn(message: str, source_filter: str | None = None) -> RAGState:
    """Clear transient fields while retaining the checkpoint's message history."""
    question = message.strip()
    return RAGState(
        messages=[HumanMessage(content=question)],
        source_filter=source_filter or None,
        question=question,
        standalone_query=question,
        retrieved_docs=[],
        relevant_docs=[],
        missing="",
        failure="",
        rewrite_count=0,
        refused=False,
        citations=[],
        steps=[],
    )
