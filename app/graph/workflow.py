"""Compile the Corrective RAG LangGraph StateGraph with persistent checkpointing."""

from __future__ import annotations

from collections.abc import Callable

from langchain_core.language_models.chat_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.core.config import Settings
from app.graph.nodes import RAGNodes
from app.graph.state import RAGState
from app.retrieval.store import HybridVectorStore


def build_rag_graph(
    store: HybridVectorStore,
    settings: Settings,
    llm_factory: Callable[[], BaseChatModel],
    checkpointer: BaseCheckpointSaver | None = None,
) -> CompiledStateGraph:
    """Assemble and compile the Corrective RAG StateGraph.

    Graph topology:
        START -> contextualize_query -> retrieve -> grade_documents
        grade_documents --(usable evidence, search complete)--> generate -> END
        grade_documents --(missing evidence & retries left)--> rewrite_query -> retrieve
        grade_documents --(invalid grade or no evidence left)--> refuse -> END
    """
    nodes = RAGNodes(store=store, settings=settings, llm_factory=llm_factory)
    workflow = StateGraph(RAGState)

    workflow.add_node("contextualize_query", nodes.contextualize_query)
    workflow.add_node("retrieve", nodes.retrieve)
    workflow.add_node("grade_documents", nodes.grade_documents)
    workflow.add_node("rewrite_query", nodes.rewrite_query)
    workflow.add_node("generate", nodes.generate)
    workflow.add_node("refuse", nodes.refuse)

    workflow.add_edge(START, "contextualize_query")
    workflow.add_edge("contextualize_query", "retrieve")
    workflow.add_edge("retrieve", "grade_documents")
    workflow.add_conditional_edges(
        "grade_documents",
        nodes.route_after_grading,
        {
            "generate": "generate",
            "rewrite_query": "rewrite_query",
            "refuse": "refuse",
        },
    )
    workflow.add_edge("rewrite_query", "retrieve")
    workflow.add_edge("generate", END)
    workflow.add_edge("refuse", END)

    return workflow.compile(checkpointer=checkpointer or MemorySaver())
