"""Shared pytest fixtures: in-memory Qdrant store, deterministic embeddings, and scripted fake LLM."""

from __future__ import annotations

import hashlib
import math
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable, RunnableLambda
from langchain_qdrant import FastEmbedSparse
from pydantic import PrivateAttr
from qdrant_client import QdrantClient

from app.core.config import Settings
from app.graph.prompts import BatchGradeResult
from app.ingestion.pipeline import IngestionPipeline
from app.retrieval.store import HybridVectorStore


class DeterministicEmbeddings(Embeddings):
    """Fast deterministic token-hashed embeddings for isolated unit/integration tests."""

    dim: int = 64

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = [t.strip(".,?!()[]{}:;\"'").lower() for t in text.split() if t.strip()]
        if not tokens:
            vec[0] = 1.0
            return vec
        for tok in tokens:
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:2], "big") % self.dim
            sign = 1.0 if digest[2] % 2 == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


class ScriptedChatModel(BaseChatModel):
    """Test double supporting both standard generation and `.with_structured_output(BatchGradeResult)`."""

    grade_sequence: list[list[int]] = [[0]]
    answer_text: str = "Based on the university handbook, submit Form REG-42 before Add/Drop [1]."
    rewritten_query: str = "course retake grade replacement Form REG-42"
    contextualized_query: str = "dean excellence scholarship renewal GPA requirement"

    _grade_call_idx: int = PrivateAttr(default=0)
    _calls: list[str] = PrivateAttr(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "scripted-test-chat"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        system_text = str(messages[0].content) if messages else ""
        if "search query formulation assistant" in system_text:
            self._calls.append("contextualize")
            text = self.contextualized_query
        elif "query optimization assistant" in system_text:
            self._calls.append("rewrite")
            text = self.rewritten_query
        else:
            self._calls.append("generate")
            text = self.answer_text
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])

    def with_structured_output(self, schema: Any, **kwargs: Any) -> Runnable:
        def _grade(_messages: Any) -> BatchGradeResult:
            self._calls.append("grade")
            idx = min(self._grade_call_idx, len(self.grade_sequence) - 1)
            self._grade_call_idx += 1
            return BatchGradeResult(
                relevant_indices=self.grade_sequence[idx],
                reasoning="Scripted test grading decision.",
            )

        return RunnableLambda(_grade)


@pytest.fixture(scope="session")
def sparse_embeddings() -> FastEmbedSparse:
    return FastEmbedSparse(model_name="Qdrant/bm25")


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    return Settings(
        qdrant_path=tmp_path / "qdrant",
        data_raw_dir=raw_dir,
        checkpoint_db_path=tmp_path / "checkpoints.sqlite",
        qdrant_collection="test_uni_docs",
        chunk_size=500,
        chunk_overlap=80,
        retrieval_top_k=3,
        max_query_rewrites=1,
        enable_document_grading=True,
    )


@pytest.fixture()
def memory_store(
    test_settings: Settings,
    sparse_embeddings: FastEmbedSparse,
) -> Iterator[HybridVectorStore]:
    store = HybridVectorStore(
        test_settings,
        client=QdrantClient(":memory:"),
        embeddings=DeterministicEmbeddings(),
        sparse_embeddings=sparse_embeddings,
    )
    try:
        yield store
    finally:
        store.close()


@pytest.fixture()
def seeded_store(
    memory_store: HybridVectorStore,
    test_settings: Settings,
) -> HybridVectorStore:
    sample_md = test_settings.data_raw_dir / "handbook.md"
    sample_md.write_text(
        "# ENSA Berrechid Handbook\n\n"
        "## Course Retake Policy\n"
        "Students may retake a course by submitting Form REG-42 before the Add/Drop deadline. "
        "A maximum of two grade replacements are permitted.\n\n"
        "## Dean's Excellence Scholarship\n"
        "The Dean's Excellence Scholarship provides $6,000 per academic year. "
        "Renewal requires a minimum cumulative GPA of 3.40 and 24 credits per year.\n",
        encoding="utf-8",
    )
    pipeline = IngestionPipeline(memory_store, test_settings)
    pipeline.ingest_file(sample_md)
    return memory_store
