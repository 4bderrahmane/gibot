"""Regression cases for grading, correction and citation handling."""

import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda

from app.graph.nodes import cited_passages
from app.graph.prompts import CITATION_FAILURE, GRADING_FAILURE, BatchGradeResult
from app.graph.state import new_turn
from app.graph.workflow import build_rag_graph
from app.main import create_app
from tests.conftest import ScriptedChatModel


async def test_invalid_grade_never_generates(seeded_store, test_settings):
    model = ScriptedChatModel(grade_sequence=[[99]])
    graph = build_rag_graph(seeded_store, test_settings, lambda: model)
    result = await graph.ainvoke(new_turn("Fees?"), config={"configurable": {"thread_id": "bad"}})
    assert model._calls == ["grade", "grade"]
    assert result["failure"] == GRADING_FAILURE and result["refused"]
    assert not result["citations"]


async def test_partial_grade_targets_missing_evidence(seeded_store, test_settings, monkeypatch):
    grades = iter(
        [
            BatchGradeResult(relevant_indices=[0], missing="deadline"),
            BatchGradeResult(relevant_indices=[0, 1]),
        ]
    )

    class Partial(ScriptedChatModel):
        def with_structured_output(self, *args, **kwargs):
            return RunnableLambda(lambda _: next(grades))

    queries = []

    def search(query, **kwargs):
        queries.append(query)
        return [Document(page_content=query, metadata={"source": "demo.txt"})]

    monkeypatch.setattr(seeded_store, "hybrid_search", search)
    graph = build_rag_graph(
        seeded_store, test_settings, lambda: Partial(answer_text="Form [1] and date [2].")
    )
    result = await graph.ainvoke(
        new_turn("Form and date?"), config={"configurable": {"thread_id": "partial"}}
    )
    assert queries == ["Form and date?", "deadline"]
    assert [c["excerpt"] for c in result["citations"]] == queries


def test_only_referenced_passages_keep_original_numbers():
    docs = [Document(page_content="one"), Document(page_content="two")]
    assert [c["index"] for c in cited_passages("A [2] and B [2]", docs)] == [2]
    for bad in ("No references", "[0]", "[1][99]", "[1,2]"):
        assert not cited_passages(bad, docs)


def test_invalid_citations_never_become_final_sse_answer(seeded_store, test_settings):
    model = ScriptedChatModel(answer_text="Bad [99]")
    app = create_app(settings=test_settings, store=seeded_store, llm_factory=lambda: model)
    with TestClient(app) as client:
        response = client.post("/api/v1/chat/stream", json={"message": "Form?"})
        events = [
            (block.splitlines()[0], json.loads(block.splitlines()[1][6:]))
            for block in response.text.strip().split("\n\n")
        ]
        assert [d["content"] for e, d in events if e == "event: token"] == [CITATION_FAILURE]
        assert events[-1][1]["refused"] and not events[-1][1]["citations"]
        assert model._calls.count("generate") == 2


async def test_empty_filter_refuses_without_spending_a_model_call(seeded_store, test_settings):
    def unexpected():
        pytest.fail("An empty source selection cannot benefit from a rewrite")

    graph = build_rag_graph(seeded_store, test_settings, unexpected)
    result = await graph.ainvoke(
        new_turn("What form?", "missing.pdf"), config={"configurable": {"thread_id": "empty"}}
    )
    assert result["refused"] and result["rewrite_count"] == 0


async def test_malformed_grade_recovers_on_retry(seeded_store, test_settings):
    from langchain_core.exceptions import OutputParserException

    attempts = []

    class Recovering(ScriptedChatModel):
        def with_structured_output(self, *args, **kwargs):
            def grade(_):
                attempts.append(1)
                if len(attempts) == 1:
                    raise OutputParserException("Malformed response")
                return BatchGradeResult(relevant_indices=[0])

            return RunnableLambda(grade)

    graph = build_rag_graph(seeded_store, test_settings, Recovering)
    result = await graph.ainvoke(
        new_turn("What form?"), config={"configurable": {"thread_id": "retry"}}
    )
    assert len(attempts) == 2
    assert not result["refused"] and len(result["citations"]) == 1
