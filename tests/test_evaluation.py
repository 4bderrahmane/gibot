"""Regression cases for evidence scoring and answer comparisons."""

import json
from pathlib import Path

import pytest
from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda

from app.ingestion.loader import load_document
from app.ingestion.splitter import split_documents
from eval import evaluate
from tests.conftest import ScriptedChatModel


def test_right_filename_wrong_passage_gets_zero():
    item = {"id": "test", "evidence": ["registration deadline"]}
    wrong = Document(page_content="Exam timetable", metadata={"source": "calendar.pdf"})
    right = Document(page_content="Registration\n deadline", metadata=wrong.metadata)
    assert evaluate.evidence_scores(item, [wrong])["evidence_recall"] == 0
    scores = evaluate.evidence_scores(item, [wrong, right])
    assert scores["all_evidence"] == 1
    assert scores["passage_precision"] == scores["reciprocal_rank"] == 0.5


def test_sample_evidence_is_retrievable():
    dataset = json.loads(evaluate.DATASET_PATH.read_text())
    assert len({i["id"] for i in dataset}) == len(dataset)
    paths = {p.name: p for p in Path("data/raw").iterdir()}
    expected = {s for i in dataset for s in i["expected_sources"]}
    if not expected.issubset(paths):
        pytest.skip("Sample corpus has been replaced")
    docs = [
        d
        for name in expected
        for d in split_documents(load_document(paths[name]), chunk_size=1400, chunk_overlap=200)[0]
    ]
    for item in dataset:
        if not item["expected_refusal"]:
            assert not evaluate.evidence_scores(item, docs)["missing"], item["id"]


async def test_full_ablation_uses_requested_depth_and_supplies_evidence(
    seeded_store, test_settings, monkeypatch
):
    seen = []

    class JudgeModel(ScriptedChatModel):
        def with_structured_output(self, schema, **kwargs):
            if schema is not evaluate.JudgeScore:
                return super().with_structured_output(schema, **kwargs)

            def score(messages):
                seen.append(json.loads(messages[-1].content))
                return evaluate.JudgeScore(
                    correctness=1, faithful=True, abstained=False, rationale="test"
                )

            return RunnableLambda(score)

    monkeypatch.setattr(evaluate, "get_chat_model", lambda *a, **kw: JudgeModel())
    depths = []
    search = seeded_store.hybrid_search

    def record_depth(query, *, k, source_filter):
        depths.append(k)
        return search(query, k=k, source_filter=source_filter)

    monkeypatch.setattr(seeded_store, "hybrid_search", record_depth)
    settings = test_settings.model_copy(update={"retrieval_top_k": 1})
    reports = await evaluate.full(
        seeded_store,
        settings,
        [dict(id="q", question="Retake form?", expected_facts=["REG-42"], expected_refusal=False)],
        evaluate.VARIANTS,
    )
    assert depths == [1, 1, 1]
    assert not seen[0]["cited_passages"]
    assert all(len(row["cited_passages"]) == 1 for row in seen[1:])
    assert reports["hybrid"]["summary"]["model_calls"] == 1
    assert reports["corrective"]["details"][0]["judge"]["rationale"] == "test"
