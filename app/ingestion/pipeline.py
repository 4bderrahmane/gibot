"""Load and replace documents in the small local corpus."""

from pathlib import Path
from tempfile import TemporaryDirectory

from langchain_core.documents import Document

from app.core.config import Settings
from app.ingestion.loader import SUPPORTED_EXTENSIONS, load_document
from app.ingestion.splitter import split_documents
from app.retrieval.store import HybridVectorStore


class InvalidDocument(ValueError):
    """The source cannot be parsed into useful passages."""


class IngestionPipeline:
    def __init__(self, store: HybridVectorStore, settings: Settings) -> None:
        self.store = store
        self.settings = settings

    def _prepare(self, path: Path) -> tuple[list[Document], list[str]]:
        try:
            docs = load_document(path)
        except Exception as exc:
            raise InvalidDocument(
                f"Could not read {path.name}. Check its format and encoding."
            ) from exc
        if not docs:
            raise InvalidDocument(f"No readable text in {path.name}.")
        return split_documents(
            docs, chunk_size=self.settings.chunk_size, chunk_overlap=self.settings.chunk_overlap
        )

    def ingest_file(self, file_path: Path) -> int:
        with self.store.lock:
            chunks, ids = self._prepare(file_path)
            with self.store.replace(file_path.name, chunks, ids):
                return len(chunks)

    def upload(self, name: str, data: bytes) -> int:
        root = self.settings.data_raw_dir
        root.mkdir(parents=True, exist_ok=True)
        with self.store.lock, TemporaryDirectory(dir=root) as staging:
            path = Path(staging) / name
            path.write_bytes(data)
            chunks, ids = self._prepare(path)
            with self.store.replace(name, chunks, ids):
                path.replace(root / name)
            return len(chunks)

    def delete(self, name: str) -> bool:
        with self.store.lock:
            if not self.store.has_source(name):
                return False
            with self.store.replace(name, [], []):
                (self.settings.data_raw_dir / name).unlink(missing_ok=True)
            return True

    def ingest_directory(
        self, directory: Path | None = None, *, reset: bool = False
    ) -> dict[str, int]:
        root = directory or self.settings.data_raw_dir
        with self.store.lock:
            files = sorted(
                p
                for p in root.iterdir()
                if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
            )
            if not reset:
                return {p.name: self.ingest_file(p) for p in files}
            if not files:
                raise InvalidDocument("No supported files found. The existing index was kept.")
            chunks, ids, summary = [], [], {}
            for path in files:
                passages, keys = self._prepare(path)
                chunks.extend(passages)
                ids.extend(keys)
                summary[path.name] = len(keys)
            with self.store.replace(None, chunks, ids):
                return summary
