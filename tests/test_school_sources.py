"""Verify that archived transcriptions stay attached to the right document and page."""

import hashlib
import json
from pathlib import Path

from app.graph.nodes import build_citations
from app.ingestion.loader import load_document


def test_archived_scan_preserves_page_number_and_citation(tmp_path: Path) -> None:
    path = tmp_path / "scan.pdf"
    path.write_bytes(b"stand-in for a scanned document")
    url = "https://www-ensab.uh1.ac.ma/scan.pdf"
    metadata = {
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "url": url,
        "title": "Calendar",
        "pages": ["", "Exam week"],
        "ocr": [2],
    }
    sources = tmp_path / ".sources"
    sources.mkdir()
    (sources / "scan.pdf.json").write_text(json.dumps(metadata))
    docs = load_document(path)
    assert len(docs) == 1
    assert docs[0].metadata["total_pages"] == 2
    citation = build_citations(docs)[0]
    assert citation["page"] == 2
    assert citation["ocr"]
    assert citation["source_url"] == url
    assert citation["excerpt"] == "Exam week"


def test_edited_copy_loses_official_attribution(tmp_path: Path) -> None:
    path = tmp_path / "guide.md"
    path.write_text("Edited locally")
    sources = tmp_path / ".sources"
    sources.mkdir()
    (sources / "guide.md.json").write_text(json.dumps({"sha256": "0" * 64}))
    citation = build_citations(load_document(path))[0]
    assert citation["source_url"] is None
    assert not citation["ocr"]
