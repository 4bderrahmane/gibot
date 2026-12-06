"""LangGraph node implementations and routing logic for Corrective RAG."""

from __future__ import annotations

import asyncio
import logging
import re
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
    CITATION_FAILURE,
    CONTEXTUALIZE_SYSTEM_PROMPT,
    GENERATE_SYSTEM_PROMPT,
    GRADE_SYSTEM_PROMPT,
    GRADING_FAILURE,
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
        citations.append(
            {
                "index": idx,
                "source": str(meta.get("source", "unknown")),
                "page": meta.get("page"),
                "section": meta.get("section"),
                "excerpt": doc.page_content,
                "source_url": meta.get("source_url"),
                "ocr": bool(meta.get("ocr")),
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
        if meta.get("title"):
            header_parts.append(str(meta["title"]))
        if meta.get("ocr"):
            header_parts.append("OCR transcription; verify numbers against the original")
        if page is not None:
            header_parts.append(f"Page: {page}")
        if section:
            header_parts.append(f"Section: {section}")
        blocks.append(" | ".join(header_parts) + f"\n{doc.page_content}")
    return "\n\n---\n\n".join(blocks)


def cited_passages(answer: str, docs: list[Document]) -> list[dict[str, Any]]:
    """Check reference syntax and bounds. Semantic support is evaluated separately."""
    references = re.findall(r"\[([^\[\]]*)\]", answer)
    if answer.count("[") != len(references) or answer.count("]") != len(references):
        return []
    if not references or any(not re.fullmatch(r"[1-9][0-9]{0,5}", ref) for ref in references):
        return []
    indices = {int(ref) for ref in references}
    if max(indices) > len(docs):
        return []
    return [c for c in build_citations(docs) if c["index"] in indices]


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

    async def contextualize_query(self, state: RAGState, config: RunnableConfig) -> dict[str, Any]:
        """Turn conversational follow-ups into standalone search queries."""
        messages = state.get("messages", [])
        question = _latest_human_question(messages)
        steps = [*state.get("steps", []), "contextualize_query"]

        # Fast-path on first turn (no prior conversation history -> skip extra LLM call)
        prior_messages = messages[:-1]
        if not prior_messages:
            return {
                "question": question,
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
        return {
            "question": rewritten,
            "standalone_query": rewritten,
            "steps": steps,
        }

    async def retrieve(self, state: RAGState, config: RunnableConfig) -> dict[str, Any]:
        """Run Hybrid Search (Dense cosine + Sparse BM25) against Qdrant."""
        query = state.get("standalone_query") or _latest_human_question(state.get("messages", []))
        source_filter = state.get("source_filter")
        docs = await asyncio.to_thread(
            self.store.hybrid_search,
            query,
            k=self.settings.retrieval_top_k,
            source_filter=source_filter,
        )
        steps = [*state.get("steps", []), "retrieve"]
        logger.info("Retrieved %d chunks", len(docs))
        return {
            "retrieved_docs": docs,
            "steps": steps,
        }

    async def grade_documents(self, state: RAGState, config: RunnableConfig) -> dict[str, Any]:
        """Batch-grade retrieved passages using structured Pydantic output."""
        # Include prior evidence when a second search targets one missing detail.
        candidates = [*state.get("relevant_docs", []), *state.get("retrieved_docs", [])]
        unique = {
            (doc.metadata.get("source"), doc.metadata.get("page"), doc.page_content): doc
            for doc in candidates
        }
        retrieved = list(unique.values())
        question = state.get("question") or _latest_human_question(state.get("messages", []))
        steps = [*state.get("steps", []), "grade_documents"]

        if not retrieved:
            return {"relevant_docs": [], "missing": "", "steps": steps}

        if not self.settings.enable_document_grading:
            return {
                "relevant_docs": retrieved,
                "missing": "",
                "steps": steps,
            }

        formatted_passages = "\n\n".join(
            f"[{idx}] ({doc.metadata.get('title') or doc.metadata.get('source', 'unknown')}, p.{doc.metadata.get('page', '?')}): "
            f"{doc.page_content}"
            for idx, doc in enumerate(retrieved)
        )

        llm = self._get_llm()
        structured_grader = llm.with_structured_output(BatchGradeResult)
        prompt_messages = [
            SystemMessage(content=GRADE_SYSTEM_PROMPT),
            HumanMessage(
                content=f"Question: {question}\n\nRetrieved Passages:\n{formatted_passages}"
            ),
        ]
        for attempt in range(2):
            try:
                grade = await structured_grader.ainvoke(prompt_messages, config=config)
                if not isinstance(grade, BatchGradeResult):
                    raise ValueError("Missing structured grade")
                indices = sorted(set(grade.relevant_indices))
                if any(i < 0 or i >= len(retrieved) for i in indices):
                    raise ValueError("Invalid passage number")
                return {
                    "relevant_docs": [retrieved[i] for i in indices],
                    "missing": grade.missing.strip(),
                    "steps": steps,
                }
            except (ValidationError, OutputParserException, ValueError, TypeError):
                logger.warning("Invalid passage grade on attempt %d", attempt + 1)
        return {"relevant_docs": [], "failure": GRADING_FAILURE, "steps": steps}

    async def rewrite_query(self, state: RAGState, config: RunnableConfig) -> dict[str, Any]:
        """Target missing details or rephrase an unsuccessful search."""
        current_query = state.get("standalone_query") or _latest_human_question(
            state.get("messages", [])
        )
        rewrite_count = state.get("rewrite_count", 0) + 1
        steps = [*state.get("steps", []), "rewrite_query"]

        if missing := state.get("missing"):
            return {"standalone_query": missing, "rewrite_count": rewrite_count, "steps": steps}

        llm = self._get_llm()
        prompt_messages = [
            SystemMessage(content=REWRITE_SYSTEM_PROMPT),
            HumanMessage(content=f"Original Query: {current_query}"),
        ]
        response = await llm.ainvoke(prompt_messages, config=config)
        improved = extract_text_content(response.content).strip() or current_query
        return {
            "standalone_query": improved,
            "rewrite_count": rewrite_count,
            "steps": steps,
        }

    async def generate(self, state: RAGState, config: RunnableConfig) -> dict[str, Any]:
        """Request a cited answer and validate its reference numbers."""
        relevant_docs = state.get("relevant_docs", [])
        question = state.get("question") or _latest_human_question(state["messages"])
        steps = [*state.get("steps", []), "generate"]
        prompt_messages = [
            SystemMessage(content=GENERATE_SYSTEM_PROMPT),
            HumanMessage(
                content=f"Question: {question}\n\nPassages:\n{format_context(relevant_docs)}"
            ),
        ]
        llm = self._get_llm()
        for attempt in range(2):
            response = await llm.ainvoke(prompt_messages, config=config)
            answer = extract_text_content(response.content).strip()
            if answer == "NO_EVIDENCE":
                return {
                    "messages": [AIMessage(content=REFUSAL_MESSAGE)],
                    "citations": [],
                    "refused": True,
                    "steps": steps,
                }
            citations = cited_passages(answer, relevant_docs)
            if citations:
                return {
                    "messages": [AIMessage(content=answer)],
                    "citations": citations,
                    "refused": False,
                    "steps": steps,
                }
            if not attempt:
                prompt_messages.append(
                    HumanMessage(
                        content=f"Please answer again. Use only separate numeric references from [1] through [{len(relevant_docs)}], or return NO_EVIDENCE."
                    )
                )
        return {
            "messages": [AIMessage(content=CITATION_FAILURE)],
            "citations": [],
            "failure": CITATION_FAILURE,
            "refused": True,
            "steps": steps,
        }

    async def refuse(self, state: RAGState, config: RunnableConfig) -> dict[str, Any]:
        """Deterministic anti-hallucination fallback when no supporting evidence exists."""
        steps = [*state.get("steps", []), "refuse"]
        return {
            "messages": [AIMessage(content=state.get("failure") or REFUSAL_MESSAGE)],
            "citations": [],
            "refused": True,
            "steps": steps,
        }

    def route_after_grading(self, state: RAGState) -> str:
        """Conditional LangGraph edge deciding whether to generate, rewrite, or refuse."""
        if state.get("failure"):
            return "refuse"
        if not state.get("retrieved_docs") and not state.get("relevant_docs"):
            return "refuse"
        needs_search = bool(state.get("missing")) or not state.get("relevant_docs")
        if needs_search and state.get("rewrite_count", 0) < self.settings.max_query_rewrites:
            return "rewrite_query"
        return "generate" if state.get("relevant_docs") else "refuse"
