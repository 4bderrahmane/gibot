"""Unit tests for document loading, chunking, and Qdrant hybrid storage."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.config import Settings
from app.ingestion.loader import load_document
from app.ingestion.pipeline import IngestionPipeline
from app.ingestion.splitter import split_documents
from app.retrieval.store import HybridVectorStore


def test_load_sample_pdf_preserves_page_metadata() -> None:
    pdf_path = Path("data/raw/ensab_academic_calendar_2026_2027.pdf")
    if not pdf_path.exists():
        pytest.skip("Sample PDFs not generated yet")
    docs = load_document(pdf_path)
    assert len(docs) >= 1
    assert docs[0].metadata["source"] == "ensab_academic_calendar_2026_2027.pdf"
    assert docs[0].metadata["file_type"] == "pdf"
    assert docs[0].metadata["page"] == 1
    normalized = " ".join(docs[0].page_content.split())
    assert "September 11, 2026" in normalized


def test_load_markdown_splits_sections(tmp_path: Path) -> None:
    md = tmp_path / "faq.md"
    md.write_text("# Campus FAQ\n\n## Parking\nPermits cost $180.\n\n## Library\nOpen 24/7.\n", encoding="utf-8")
    docs = load_document(md)
    sections = {d.metadata.get("section") for d in docs}
    assert "Parking" in sections
    assert "Library" in sections


def test_rejects_unsupported_extension(tmp_path: Path) -> None:
    bad = tmp_path / "malware.exe"
    bad.write_bytes(b"binary")
    with pytest.raises(ValueError, match="Unsupported file type"):
        load_document(bad)


def test_split_documents_deterministic_ids(tmp_path: Path) -> None:
    txt = tmp_path / "notes.txt"
    txt.write_text("1. Overview\n" + ("ENSA Berrechid policy sentence. " * 40), encoding="utf-8")
    docs = load_document(txt)
    chunks_a, ids_a = split_documents(docs, chunk_size=300, chunk_overlap=50)
    chunks_b, ids_b = split_documents(docs, chunk_size=300, chunk_overlap=50)
    assert len(chunks_a) >= 2
    assert ids_a == ids_b
    assert chunks_a[0].metadata["section"] == "Overview"


def test_qdrant_ingest_replace_list_and_delete(
    memory_store: HybridVectorStore,
    test_settings: Settings,
) -> None:
    pipeline = IngestionPipeline(memory_store, test_settings)
    doc_file = test_settings.data_raw_dir / "it_guide.txt"
    doc_file.write_text("IT Helpdesk is in Turing Hall Room 104. Free printing quota is 300 pages.", encoding="utf-8")

    count_1 = pipeline.ingest_file(doc_file)
    assert count_1 == 1
    assert memory_store.count_chunks() == 1

    # Re-ingesting the same source replaces old chunks cleanly (no duplicates)
    count_2 = pipeline.ingest_file(doc_file)
    assert count_2 == 1
    assert memory_store.count_chunks() == 1

    # Hybrid search finds exact fact
    hits = memory_store.hybrid_search("Turing Hall Room 104 printing quota", k=2)
    assert len(hits) == 1
    assert hits[0].metadata["source"] == "it_guide.txt"

    docs = memory_store.list_documents()
    assert len(docs) == 1
    assert docs[0].source == "it_guide.txt"

    assert memory_store.delete_by_source("it_guide.txt") is True
    assert memory_store.count_chunks() == 0
    assert memory_store.delete_by_source("it_guide.txt") is False
