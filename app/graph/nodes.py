"""LangGraph node implementations and routing logic for Corrective RAG."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from langchain_core.documents import Document
from langchain_core.exceptions import OutputParserException
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from pydantic import ValidationError

from app.core.config import Settings
from app.graph.prompts import (
    CONTEXTUALIZE_SYSTEM_PROMPT,
    GENERATE_SYSTEM_PROMPT,
    GRADE_SYSTEM_PROMPT,
    REFUSAL_MESSAGE,
    REWRITE_SYSTEM_PROMPT,
    BatchGradeResult,
)
from app.graph.state import RAGState
from app.retrieval.store import HybridVectorStore

logger = logging.getLogger(__name__)


def extract_text_content(content: Any) -> str:
    """Safely normalize string or multi-block LLM message content (e.g., Gemini 2.5+) to plain text."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
        return "".join(parts)
    return str(content)


def build_citations(docs: list[Document]) -> list[dict[str, Any]]:
    """Convert retrieved relevant chunks into clean numbered citation payloads."""
    citations: list[dict[str, Any]] = []
    for idx, doc in enumerate(docs, start=1):
        meta = doc.metadata or {}
        excerpt = " ".join(doc.page_content.split())
        if len(excerpt) > 260:
            excerpt = excerpt[:257].rstrip() + "..."
        citations.append(
            {
                "index": idx,
                "source": str(meta.get("source", "unknown")),
                "page": meta.get("page"),
                "section": meta.get("section"),
                "excerpt": excerpt,
            }
        )
    return citations


def format_context(docs: list[Document]) -> str:
    """Format ranked chunks with numbered source headers for grounded LLM prompting."""
    blocks: list[str] = []
    for idx, doc in enumerate(docs, start=1):
        meta = doc.metadata or {}
        source = meta.get("source", "unknown")
        page = meta.get("page")
        section = meta.get("section")
        header_parts = [f"[{idx}] Source: {source}"]
        if page is not None:
            header_parts.append(f"Page: {page}")
        if section:
            header_parts.append(f"Section: {section}")
        blocks.append(" | ".join(header_parts) + f"\n{doc.page_content}")
    return "\n\n---\n\n".join(blocks)


def _latest_human_question(messages: list[BaseMessage]) -> str:
    for msg in reversed(messages):
        if isinstance(msg, HumanMessage):
            return extract_text_content(msg.content).strip()
    return extract_text_content(messages[-1].content).strip() if messages else ""


class RAGNodes:
    """Container binding LangGraph nodes to the vector store, settings, and LLM provider."""

    def __init__(
        self,
        store: HybridVectorStore,
        settings: Settings,
        llm_factory: Callable[[], BaseChatModel],
    ) -> None:
        self.store = store
        self.settings = settings
        self._llm_factory = llm_factory

    def _get_llm(self) -> BaseChatModel:
        return self._llm_factory()

    async def contextualize_query(
        self, state: RAGState, config: RunnableConfig
    ) -> dict[str, Any]:
        """Turn conversational follow-ups into standalone search queries."""
        messages = state.get("messages", [])
        question = _latest_human_question(messages)
        steps = [*state.get("steps", []), "contextualize_query"]

        # Fast-path on first turn (no prior conversation history -> skip extra LLM call)
        prior_messages = messages[:-1]
        if not prior_messages:
            return {
                "standalone_query": question,
                "steps": steps,
            }

        recent_history = prior_messages[-6:]
        history_lines: list[str] = []
        for msg in recent_history:
            role = "Student" if isinstance(msg, HumanMessage) else "Assistant"
            text = extract_text_content(msg.content).strip()
            if text:
                history_lines.append(f"{role}: {text[:500]}")

        llm = self._get_llm()
        prompt_messages = [
            SystemMessage(content=CONTEXTUALIZE_SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    "Conversation History:\n"
                    + "\n".join(history_lines)
                    + f"\n\nLatest Question: {question}"
                )
            ),
        ]
        response = await llm.ainvoke(prompt_messages, config=config)
        rewritten = extract_text_content(response.content).strip() or question
        logger.info("Contextualized query: '%s' -> '%s'", question, rewritten)
        return {
            "standalone_query": rewritten,
            "steps": steps,
        }

    async def retrieve(self, state: RAGState, config: RunnableConfig) -> dict[str, Any]:
        """Run Hybrid Search (Dense cosine + Sparse BM25) against Qdrant."""
        query = state.get("standalone_query") or _latest_human_question(state.get("messages", []))
        source_filter = state.get("source_filter")
        docs = self.store.hybrid_search(
            query,
            k=self.settings.retrieval_top_k,
            source_filter=source_filter,
        )
        steps = [*state.get("steps", []), "retrieve"]
        logger.info("Retrieved %d chunks for query='%s'", len(docs), query)
        return {
            "retrieved_docs": docs,
            "steps": steps,
        }

    async def grade_documents(self, state: RAGState, config: RunnableConfig) -> dict[str, Any]:
        """Batch-grade retrieved passages using structured Pydantic output."""
        retrieved = state.get("retrieved_docs", [])
        original_question = _latest_human_question(state.get("messages", []))
        query = state.get("standalone_query") or original_question
        steps = [*state.get("steps", []), "grade_documents"]

        if not retrieved:
            return {"relevant_docs": [], "citations": [], "steps": steps}

        if not self.settings.enable_document_grading:
            return {
                "relevant_docs": retrieved,
                "citations": build_citations(retrieved),
                "steps": steps,
            }

        formatted_passages = "\n\n".join(
            f"[{idx}] ({doc.metadata.get('source', 'unknown')}, p.{doc.metadata.get('page', '?')}): "
            f"{doc.page_content}"
            for idx, doc in enumerate(retrieved)
        )

        llm = self._get_llm()
        structured_grader = llm.with_structured_output(BatchGradeResult)
        question_block = (
            f"User Question: {original_question}"
            if original_question == query or not original_question
            else f"Original User Question: {original_question}\nRewritten Search Query: {query}"
        )
        prompt_messages = [
            SystemMessage(content=GRADE_SYSTEM_PROMPT),
            HumanMessage(
                content=f"{question_block}\n\nRetrieved Passages:\n{formatted_passages}"
            ),
        ]

        try:
            grade_result = await structured_grader.ainvoke(prompt_messages, config=config)
            if isinstance(grade_result, BatchGradeResult):
                valid_indices = sorted(
                    {i for i in grade_result.relevant_indices if 0 <= i < len(retrieved)}
                )
                logger.info(
                    "Graded %d/%d passages relevant (%s)",
                    len(valid_indices),
                    len(retrieved),
                    grade_result.reasoning,
                )
                relevant = [retrieved[i] for i in valid_indices]
            else:
                relevant = retrieved
        except (ValidationError, OutputParserException, ValueError, TypeError) as exc:
            logger.warning("Structured grading parse failed (%s); falling back to top retrieved docs.", exc)
            relevant = retrieved[:3]

        return {
            "relevant_docs": relevant,
            "citations": build_citations(relevant),
            "steps": steps,
        }

    async def rewrite_query(self, state: RAGState, config: RunnableConfig) -> dict[str, Any]:
        """Refine the search query when retrieval returns no relevant passages."""
        current_query = state.get("standalone_query") or _latest_human_question(
            state.get("messages", [])
        )
        rewrite_count = state.get("rewrite_count", 0) + 1
        steps = [*state.get("steps", []), "rewrite_query"]

        llm = self._get_llm()
        prompt_messages = [
            SystemMessage(content=REWRITE_SYSTEM_PROMPT),
            HumanMessage(content=f"Original Query: {current_query}"),
        ]
        response = await llm.ainvoke(prompt_messages, config=config)
        improved = extract_text_content(response.content).strip() or current_query
        logger.info("Rewrote query (attempt %d): '%s' -> '%s'", rewrite_count, current_query, improved)
        return {
            "standalone_query": improved,
            "rewrite_count": rewrite_count,
            "steps": steps,
        }

    async def generate(self, state: RAGState, config: RunnableConfig) -> dict[str, Any]:
        """Generate a strictly grounded, cited answer from relevant passages."""
        relevant_docs = state.get("relevant_docs", [])
        messages = state.get("messages", [])
        question = _latest_human_question(messages)
        steps = [*state.get("steps", []), "generate"]

        context_str = format_context(relevant_docs)
        system_msg = SystemMessage(content=GENERATE_SYSTEM_PROMPT.format(context=context_str))

        # Include a compact window of prior messages for natural multi-turn tone
        recent_history = messages[:-1][-4:]
        prompt_messages: list[BaseMessage] = [
            system_msg,
            *recent_history,
            HumanMessage(content=question),
        ]

        llm = self._get_llm()
        response = await llm.ainvoke(prompt_messages, config=config)
        answer_text = extract_text_content(response.content).strip()
        return {
            "messages": [AIMessage(content=answer_text)],
            "citations": build_citations(relevant_docs),
            "refused": False,
            "steps": steps,
        }

    async def refuse(self, state: RAGState, config: RunnableConfig) -> dict[str, Any]:
        """Deterministic anti-hallucination fallback when no supporting evidence exists."""
        steps = [*state.get("steps", []), "refuse"]
        logger.info("Refusing out-of-scope query: '%s'", state.get("standalone_query", ""))
        return {
            "messages": [AIMessage(content=REFUSAL_MESSAGE)],
            "citations": [],
            "refused": True,
            "steps": steps,
        }

    def route_after_grading(self, state: RAGState) -> str:
        """Conditional LangGraph edge deciding whether to generate, rewrite, or refuse."""
        if state.get("relevant_docs"):
            return "generate"
        if state.get("rewrite_count", 0) < self.settings.max_query_rewrites:
            return "rewrite_query"
        return "refuse"
