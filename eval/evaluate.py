"""Evaluation suite for ENSA Berrechid (UH1) UniRAG Assistant.

Supports two modes:
1. `--mode retrieval` (OFFLINE, no API key required):
   Measures Hit Rate@k, Source Recall@k, and MRR on the golden dataset, comparing
   Dense-only vs. Hybrid (Dense + BM25 RRF) retrieval.
2. `--mode full` (requires configured LLM API key in .env):
   Evaluates the full LangGraph Corrective RAG pipeline against a No-RAG baseline LLM
   using structured LLM-as-a-Judge scoring (faithfulness, correctness, refusal accuracy).

Usage:
    uv run python eval/evaluate.py --mode retrieval
    uv run python eval/evaluate.py --mode full
"""

from __future__ import annotations

import argparse
import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_qdrant import QdrantVectorStore, RetrievalMode
from langgraph.checkpoint.memory import MemorySaver
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.llm import get_chat_model
from app.graph.nodes import extract_text_content
from app.graph.workflow import build_rag_graph
from app.retrieval.store import HybridVectorStore

DATASET_PATH = Path("eval/dataset.json")
RESULTS_DIR = Path("eval/results")


class JudgeScore(BaseModel):
    correctness: float = Field(ge=0.0, le=1.0, description="How accurately the answer covers expected facts (0-1).")
    faithfulness: float = Field(ge=0.0, le=1.0, description="Whether the answer avoids hallucinating unverified facts (0-1).")
    has_citations: bool = Field(description="Whether the answer includes inline citations like [1].")
    rationale: str = Field(description="Brief 1-sentence justification.")


def _evaluate_retrieval_variant(
    docs_fn,
    answerable_items: list[dict[str, Any]],
    k: int,
) -> dict[str, float]:
    hits = 0
    recalls: list[float] = []
    mrrs: list[float] = []

    for item in answerable_items:
        expected = set(item["expected_sources"])
        retrieved = docs_fn(item["question"], k)
        retrieved_sources = [str(d.metadata.get("source", "")) for d in retrieved]

        found = expected.intersection(retrieved_sources)
        if found:
            hits += 1
        recalls.append(len(found) / len(expected))

        rr = 0.0
        for rank, src in enumerate(retrieved_sources, start=1):
            if src in expected:
                rr = 1.0 / rank
                break
        mrrs.append(rr)

    n = max(len(answerable_items), 1)
    return {
        f"hit_rate@{k}": round(hits / n, 4),
        f"source_recall@{k}": round(sum(recalls) / n, 4),
        f"mrr@{k}": round(sum(mrrs) / n, 4),
    }


def run_retrieval_eval(dataset: list[dict[str, Any]], k: int) -> dict[str, Any]:
    settings = get_settings()
    store = HybridVectorStore(settings)
    try:
        answerable = [item for item in dataset if not item["expected_refusal"]]

        dense_only = QdrantVectorStore(
            client=store.client,
            collection_name=store.collection_name,
            embedding=store.embeddings,
            retrieval_mode=RetrievalMode.DENSE,
        )

        dense_metrics = _evaluate_retrieval_variant(
            lambda q, top_k: dense_only.similarity_search(q, k=top_k),
            answerable,
            k,
        )
        hybrid_metrics = _evaluate_retrieval_variant(
            lambda q, top_k: store.hybrid_search(q, k=top_k),
            answerable,
            k,
        )

        print("\n=== Retrieval Ablation Study (Dense-only vs. Hybrid Dense + BM25) ===")
        print(f"Evaluated {len(answerable)} answerable queries (top_k={k}):\n")
        print(f"  {'Metric':<20} {'Dense-Only':>12} {'Hybrid (RRF)':>14}")
        print(f"  {'-' * 48}")
        for metric in dense_metrics:
            print(f"  {metric:<20} {dense_metrics[metric]:>12.4f} {hybrid_metrics[metric]:>14.4f}")

        return {
            "mode": "retrieval",
            "top_k": k,
            "num_queries": len(answerable),
            "dense_only": dense_metrics,
            "hybrid_rrf": hybrid_metrics,
        }
    finally:
        store.close()


async def run_full_eval(dataset: list[dict[str, Any]], k: int) -> dict[str, Any]:
    settings = get_settings()
    store = HybridVectorStore(settings)
    try:
        llm = get_chat_model(settings, temperature=0.0)
        judge = llm.with_structured_output(JudgeScore)
        graph = build_rag_graph(
            store=store,
            settings=settings,
            llm_factory=lambda: get_chat_model(settings, temperature=0.0),
            checkpointer=MemorySaver(),
        )

        rag_correctness: list[float] = []
        rag_faithfulness: list[float] = []
        baseline_correctness: list[float] = []
        refusal_checks: list[bool] = []
        detailed_rows: list[dict[str, Any]] = []

        for item in dataset:
            q = item["question"]
            # 1) Full LangGraph Corrective RAG
            state = await graph.ainvoke(
                {
                    "messages": [HumanMessage(content=q)],
                    "source_filter": None,
                    "standalone_query": "",
                    "retrieved_docs": [],
                    "relevant_docs": [],
                    "rewrite_count": 0,
                    "refused": False,
                    "citations": [],
                    "steps": [],
                },
                config={"configurable": {"thread_id": f"eval-{item['id']}"}},
            )
            rag_answer = ""
            for m in reversed(state["messages"]):
                if isinstance(m, AIMessage):
                    rag_answer = extract_text_content(m.content)
                    break

            # 2) No-RAG Baseline (raw LLM with no school docs)
            base_msg = await llm.ainvoke(
                [
                    SystemMessage(content="Answer the user's question about ENSA Berrechid (Hassan First University) concisely."),
                    HumanMessage(content=q),
                ]
            )
            baseline_answer = extract_text_content(base_msg.content)

            if item["expected_refusal"]:
                refused_correctly = bool(state.get("refused", False))
                refusal_checks.append(refused_correctly)
                detailed_rows.append(
                    {
                        "id": item["id"],
                        "category": item["category"],
                        "question": q,
                        "expected_refusal": True,
                        "rag_refused": refused_correctly,
                        "rag_steps": state.get("steps", []),
                    }
                )
                print(f"[{item['id']}] OOS Refusal: {'PASS' if refused_correctly else 'FAIL'} | steps={state.get('steps')}")
                continue

            # Judge RAG answer
            rag_score = await judge.ainvoke(
                [
                    SystemMessage(content="Grade the assistant answer against the expected ground-truth facts."),
                    HumanMessage(
                        content=(
                            f"Question: {q}\n"
                            f"Expected key facts: {item['expected_facts']}\n"
                            f"Assistant answer: {rag_answer}"
                        )
                    ),
                ]
            )
            # Judge Baseline answer
            base_score = await judge.ainvoke(
                [
                    SystemMessage(content="Grade the assistant answer against the expected ground-truth facts."),
                    HumanMessage(
                        content=(
                            f"Question: {q}\n"
                            f"Expected key facts: {item['expected_facts']}\n"
                            f"Assistant answer: {baseline_answer}"
                        )
                    ),
                ]
            )

            rag_correctness.append(rag_score.correctness)
            rag_faithfulness.append(rag_score.faithfulness)
            baseline_correctness.append(base_score.correctness)
            detailed_rows.append(
                {
                    "id": item["id"],
                    "category": item["category"],
                    "question": q,
                    "rag_correctness": rag_score.correctness,
                    "rag_faithfulness": rag_score.faithfulness,
                    "rag_has_citations": rag_score.has_citations,
                    "baseline_correctness": base_score.correctness,
                    "rag_steps": state.get("steps", []),
                }
            )
            print(
                f"[{item['id']}] RAG={rag_score.correctness:.2f} (faith={rag_score.faithfulness:.2f}) "
                f"| No-RAG={base_score.correctness:.2f}"
            )

        summary = {
            "mode": "full",
            "llm_model": settings.llm_model,
            "rag_avg_correctness": round(sum(rag_correctness) / max(len(rag_correctness), 1), 4),
            "rag_avg_faithfulness": round(sum(rag_faithfulness) / max(len(rag_faithfulness), 1), 4),
            "baseline_no_rag_avg_correctness": round(
                sum(baseline_correctness) / max(len(baseline_correctness), 1), 4
            ),
            "out_of_scope_refusal_accuracy": round(
                sum(refusal_checks) / max(len(refusal_checks), 1), 4
            ),
            "details": detailed_rows,
        }
        print("\n=== Full RAG vs. No-RAG Summary ===")
        for key, val in summary.items():
            if key != "details":
                print(f"  {key:<34}: {val}")
        return summary
    finally:
        store.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate UniRAG retrieval and generation quality.")
    parser.add_argument("--mode", choices=["retrieval", "full"], default="retrieval")
    parser.add_argument("--k", type=int, default=5, help="Top-k documents to retrieve.")
    args = parser.parse_args()

    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    if args.mode == "retrieval":
        report = run_retrieval_eval(dataset, k=args.k)
    else:
        report = asyncio.run(run_full_eval(dataset, k=args.k))

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    out_file = RESULTS_DIR / f"eval_{args.mode}_{ts}.json"
    out_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nSaved evaluation report to {out_file}")


if __name__ == "__main__":
    main()
