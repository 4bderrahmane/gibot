"""Unit tests for all Corrective RAG LangGraph routing paths and multi-turn memory."""

from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import MemorySaver

from app.core.config import Settings
from app.graph.prompts import REFUSAL_MESSAGE
from app.graph.workflow import build_rag_graph
from app.retrieval.store import HybridVectorStore
from tests.conftest import ScriptedChatModel


def _turn_input(question: str) -> dict:
    return {
        "messages": [HumanMessage(content=question)],
        "source_filter": None,
        "standalone_query": "",
        "retrieved_docs": [],
        "relevant_docs": [],
        "rewrite_count": 0,
        "refused": False,
        "citations": [],
        "steps": [],
    }


@pytest.mark.asyncio
async def test_graph_happy_path_generates_cited_answer(
    seeded_store: HybridVectorStore,
    test_settings: Settings,
) -> None:
    fake_llm = ScriptedChatModel(grade_sequence=[[0]])
    graph = build_rag_graph(
        store=seeded_store,
        settings=test_settings,
        llm_factory=lambda: fake_llm,
        checkpointer=MemorySaver(),
    )

    result = await graph.ainvoke(
        _turn_input("How do I retake a course using Form REG-42?"),
        config={"configurable": {"thread_id": "t-happy"}},
    )

    assert result["refused"] is False
    assert result["rewrite_count"] == 0
    assert result["steps"] == ["contextualize_query", "retrieve", "grade_documents", "generate"]
    assert len(result["citations"]) == 1
    assert result["citations"][0]["source"] == "handbook.md"
    assert isinstance(result["messages"][-1], AIMessage)
    assert "Form REG-42" in result["messages"][-1].content


@pytest.mark.asyncio
async def test_graph_corrective_rewrite_loop_recovers(
    seeded_store: HybridVectorStore,
    test_settings: Settings,
) -> None:
    # First grade finds nothing -> triggers rewrite_query -> second retrieve + grade succeeds
    fake_llm = ScriptedChatModel(grade_sequence=[[], [0]])
    graph = build_rag_graph(
        store=seeded_store,
        settings=test_settings,
        llm_factory=lambda: fake_llm,
        checkpointer=MemorySaver(),
    )

    result = await graph.ainvoke(
        _turn_input("redo failed class paperwork"),
        config={"configurable": {"thread_id": "t-rewrite"}},
    )

    assert result["refused"] is False
    assert result["rewrite_count"] == 1
    assert result["steps"] == [
        "contextualize_query",
        "retrieve",
        "grade_documents",
        "rewrite_query",
        "retrieve",
        "grade_documents",
        "generate",
    ]
    assert result["standalone_query"] == fake_llm.rewritten_query


@pytest.mark.asyncio
async def test_graph_refuses_when_no_relevant_evidence_after_retry(
    seeded_store: HybridVectorStore,
    test_settings: Settings,
) -> None:
    fake_llm = ScriptedChatModel(grade_sequence=[[], []])
    graph = build_rag_graph(
        store=seeded_store,
        settings=test_settings,
        llm_factory=lambda: fake_llm,
        checkpointer=MemorySaver(),
    )

    result = await graph.ainvoke(
        _turn_input("What is the MCAT requirement for ENSA Berrechid Medical School?"),
        config={"configurable": {"thread_id": "t-refuse"}},
    )

    assert result["refused"] is True
    assert result["citations"] == []
    assert result["steps"][-1] == "refuse"
    assert result["messages"][-1].content == REFUSAL_MESSAGE


@pytest.mark.asyncio
async def test_graph_multi_turn_contextualizes_followup(
    seeded_store: HybridVectorStore,
    test_settings: Settings,
) -> None:
    fake_llm = ScriptedChatModel(grade_sequence=[[0], [0]])
    graph = build_rag_graph(
        store=seeded_store,
        settings=test_settings,
        llm_factory=lambda: fake_llm,
        checkpointer=MemorySaver(),
    )
    cfg = {"configurable": {"thread_id": "t-memory"}}

    # Turn 1: no prior history -> fast-path skips contextualize LLM call
    r1 = await graph.ainvoke(_turn_input("Tell me about the Dean's Excellence Scholarship."), config=cfg)
    assert "contextualize" not in fake_llm._calls
    assert len(r1["messages"]) == 2

    # Turn 2: follow-up -> checkpointer provides history -> contextualize LLM call executes
    r2 = await graph.ainvoke(_turn_input("What GPA do I need to keep it?"), config=cfg)
    assert "contextualize" in fake_llm._calls
    assert r2["standalone_query"] == fake_llm.contextualized_query
    assert len(r2["messages"]) == 4
