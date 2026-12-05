"""Regression cases for local document updates."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.ingestion.pipeline import IngestionPipeline
from app.main import create_app


def test_rejected_upload_and_reindex_keep_original(memory_store, test_settings):
    root = test_settings.data_raw_dir
    app = create_app(settings=test_settings, store=memory_store, auto_ingest=False)
    with TestClient(app) as client:
        url = "/api/v1/documents"
        assert (
            client.post(url + "/ingest", files={"file": ("a.txt", b"Original")}).status_code == 201
        )
        assert client.post(url + "/ingest", files={"file": ("a.txt", b" ")}).status_code == 422
        assert client.get(url + "/a.txt/file").content == b"Original"
        assert (
            client.post(url + "/ingest", files={"file": ("bad.pdf", b"invalid")}).status_code == 422
        )
        assert not (root / "bad.pdf").exists()
        (root / "bad.pdf").write_bytes(b"invalid")
        assert client.post(url + "/reindex").status_code == 422
        assert memory_store.hybrid_search("Original")[0].page_content == "Original"
        assert client.delete(url + "/bad.pdf").status_code == 404
        assert (root / "bad.pdf").exists()
        assert client.post("/api/v1/chat", json={"message": "  "}).status_code == 422


@pytest.mark.parametrize("failure", ["after_insert", "rename"])
def test_rollback_restores_old_vectors_and_file(memory_store, test_settings, monkeypatch, failure):
    pipeline = IngestionPipeline(memory_store, test_settings)
    pipeline.upload("a.txt", b"Original")
    insert = memory_store.vector_store.add_documents

    def fail(*args, **kwargs):
        if failure == "after_insert":
            insert(*args, **kwargs)
        raise OSError("simulated failure")

    if failure == "after_insert":
        monkeypatch.setattr(memory_store.vector_store, "add_documents", fail)
    else:
        monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(OSError):
        pipeline.upload("a.txt", b"Replacement")
    assert (test_settings.data_raw_dir / "a.txt").read_bytes() == b"Original"
    assert [d.page_content for d in memory_store.hybrid_search("Original")] == ["Original"]


def test_reset_removes_stale_points(memory_store, test_settings):
    pipeline = IngestionPipeline(memory_store, test_settings)
    pipeline.upload("a.txt", b"Original")
    (test_settings.data_raw_dir / "a.txt").rename(test_settings.data_raw_dir / "b.txt")
    assert pipeline.ingest_directory(reset=True) == {"b.txt": 1}
    assert [d.source for d in memory_store.list_documents()] == ["b.txt"]
