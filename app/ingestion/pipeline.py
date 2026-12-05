"""High-level document ingestion orchestrator."""

from __future__ import annotations

import logging
from pathlib import Path

from app.core.config import Settings
from app.ingestion.loader import SUPPORTED_EXTENSIONS, load_document
from app.ingestion.splitter import split_documents
from app.retrieval.store import HybridVectorStore

logger = logging.getLogger(__name__)


class IngestionPipeline:
    """Loads, splits, and indexes documents into the HybridVectorStore."""

    def __init__(self, store: HybridVectorStore, settings: Settings) -> None:
        self.store = store
        self.settings = settings

    def ingest_file(self, file_path: Path) -> int:
        """Ingest a single PDF, Markdown, or TXT file and return indexed chunk count."""
        docs = load_document(file_path)
        if not docs:
            logger.warning("No extractable text found in %s", file_path.name)
            return 0
        chunks, ids = split_documents(
            docs,
            chunk_size=self.settings.chunk_size,
            chunk_overlap=self.settings.chunk_overlap,
        )
        return self.store.upsert_source_chunks(file_path.name, chunks, ids)

    def ingest_directory(
        self,
        directory: Path | None = None,
        *,
        reset: bool = False,
    ) -> dict[str, int]:
        """Ingest every supported file in a directory."""
        target_dir = directory or self.settings.data_raw_dir
        if not target_dir.exists():
            raise FileNotFoundError(f"Directory does not exist: {target_dir}")

        if reset:
            logger.info("Resetting Qdrant collection before full re-ingestion.")
            self.store.reset_collection()

        files = sorted(
            p for p in target_dir.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
        )
        summary: dict[str, int] = {}
        for file_path in files:
            summary[file_path.name] = self.ingest_file(file_path)
        return summary
