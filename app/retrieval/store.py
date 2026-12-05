"""Hybrid (Dense + Sparse BM25) Qdrant Vector Store with local file or remote server support."""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from functools import wraps
from threading import RLock
from typing import Any

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_qdrant import FastEmbedSparse, QdrantVectorStore, RetrievalMode
from qdrant_client import QdrantClient, models

from app.core.config import Settings
from app.core.llm import get_embeddings
from app.schemas.api import DocumentInfo

logger = logging.getLogger(__name__)

SPARSE_VECTOR_NAME = "langchain-sparse"


def synchronized(method):
    """Serialize access to the embedded collection across local worker threads."""

    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self.lock:
            return method(self, *args, **kwargs)

    return wrapped


class HybridVectorStore:
    """Manages Qdrant collection lifecycle, hybrid retrieval, and document management."""

    def __init__(
        self,
        settings: Settings,
        *,
        client: QdrantClient | None = None,
        embeddings: Embeddings | None = None,
        sparse_embeddings: FastEmbedSparse | None = None,
    ) -> None:
        self.lock = RLock()
        self.settings = settings
        self.collection_name = settings.qdrant_collection
        self.embeddings = embeddings or get_embeddings(settings)
        self.sparse_embeddings = sparse_embeddings or FastEmbedSparse(
            model_name=settings.sparse_embedding_model
        )

        if client is not None:
            self.client = client
        elif settings.qdrant_url:
            api_key = (
                settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None
            )
            logger.info("Connecting to remote Qdrant at %s", settings.qdrant_url)
            self.client = QdrantClient(url=settings.qdrant_url, api_key=api_key)
        else:
            settings.qdrant_path.mkdir(parents=True, exist_ok=True)
            logger.info("Opening local embedded Qdrant at %s", settings.qdrant_path)
            self.client = QdrantClient(path=str(settings.qdrant_path))

        self._ensure_collection()
        self.vector_store = self._build_langchain_store()

    def _probe_dense_dimension(self) -> int:
        return len(self.embeddings.embed_query("dimension probe"))

    def _ensure_collection(self) -> None:
        if self.client.collection_exists(self.collection_name):
            return
        dim = self._probe_dense_dimension()
        logger.info(
            "Creating Qdrant hybrid collection '%s' (dense_dim=%d, sparse=%s)",
            self.collection_name,
            dim,
            SPARSE_VECTOR_NAME,
        )
        self.client.create_collection(
            collection_name=self.collection_name,
            vectors_config=models.VectorParams(size=dim, distance=models.Distance.COSINE),
            sparse_vectors_config={
                SPARSE_VECTOR_NAME: models.SparseVectorParams(
                    index=models.SparseIndexParams(on_disk=False),
                    modifier=models.Modifier.IDF,
                )
            },
        )

    def _build_langchain_store(self) -> QdrantVectorStore:
        return QdrantVectorStore(
            client=self.client,
            collection_name=self.collection_name,
            embedding=self.embeddings,
            sparse_embedding=self.sparse_embeddings,
            retrieval_mode=RetrievalMode.HYBRID,
            sparse_vector_name=SPARSE_VECTOR_NAME,
        )

    def _snapshot(self, source: str | None) -> list[models.PointStruct]:
        scope = self._source_filter(source) if source else None
        points = []
        offset = None
        while True:
            batch, offset = self.client.scroll(
                collection_name=self.collection_name,
                scroll_filter=scope,
                offset=offset,
                limit=256,
                with_payload=True,
                with_vectors=True,
            )
            points.extend(
                models.PointStruct(id=p.id, vector=p.vector, payload=p.payload) for p in batch
            )
            if offset is None:
                return points

    @contextmanager
    def replace(self, source: str | None, chunks: list[Document], ids: list[str]) -> Iterator[None]:
        """Replace one source (or the whole small local corpus) with in-memory rollback.

        Hold the lock through the caller's final filesystem operation. This handles
        ordinary exceptions, but cannot recover from process termination mid-write.
        """
        with self.lock:
            previous = self._snapshot(source)
            old_ids = {point.id for point in previous}
            new_ids = set(ids)
            try:
                if chunks:
                    self.vector_store.add_documents(documents=chunks, ids=ids)
                self._delete_ids(old_ids - new_ids)
                yield
            except Exception:
                if previous:
                    self.client.upsert(
                        collection_name=self.collection_name, points=previous, wait=True
                    )
                self._delete_ids(new_ids - old_ids)
                raise

    def _delete_ids(self, ids: set) -> None:
        if ids:
            self.client.delete(
                collection_name=self.collection_name,
                points_selector=models.PointIdsList(points=list(ids)),
                wait=True,
            )

    @synchronized
    def hybrid_search(
        self,
        query: str,
        *,
        k: int | None = None,
        source_filter: str | None = None,
    ) -> list[Document]:
        """Run Hybrid Search (Dense cosine + Sparse BM25 with RRF fusion)."""
        top_k = k or self.settings.retrieval_top_k
        if self.count_chunks() == 0:
            return []

        qdrant_filter = self._source_filter(source_filter) if source_filter else None
        results = self.vector_store.similarity_search_with_score(
            query=query,
            k=top_k,
            filter=qdrant_filter,
        )

        docs: list[Document] = []
        for doc, score in results:
            enriched = Document(
                page_content=doc.page_content,
                metadata={**doc.metadata, "retrieval_score": round(float(score), 4)},
            )
            docs.append(enriched)
        return docs

    @staticmethod
    def _source_filter(source: str) -> models.Filter:
        return models.Filter(
            must=[
                models.FieldCondition(key="metadata.source", match=models.MatchValue(value=source))
            ]
        )

    @synchronized
    def has_source(self, source: str) -> bool:
        return (
            self.client.count(
                collection_name=self.collection_name,
                count_filter=self._source_filter(source),
                exact=True,
            ).count
            > 0
        )

    @synchronized
    def delete_by_source(self, source: str) -> bool:
        """Remove indexed points only. The ingestion pipeline also manages raw files."""
        if not self.has_source(source):
            return False
        with self.replace(source, [], []):
            return True

    @synchronized
    def count_chunks(self) -> int:
        if not self.client.collection_exists(self.collection_name):
            return 0
        return int(self.client.count(collection_name=self.collection_name, exact=True).count)

    @synchronized
    def list_documents(self) -> list[DocumentInfo]:
        """Aggregate indexed document summaries directly from Qdrant payloads."""
        if not self.client.collection_exists(self.collection_name):
            return []

        stats: dict[str, dict[str, Any]] = defaultdict(
            lambda: {"chunk_count": 0, "file_type": "unknown", "max_page": 0}
        )
        offset = None
        while True:
            points, offset = self.client.scroll(
                collection_name=self.collection_name,
                limit=256,
                offset=offset,
                with_payload=["metadata"],
                with_vectors=False,
            )
            for point in points:
                payload = point.payload or {}
                meta = payload.get("metadata") or {}
                source = str(meta.get("source", "unknown"))
                entry = stats[source]
                entry["chunk_count"] += 1
                entry["file_type"] = str(meta.get("file_type", entry["file_type"]))
                page = meta.get("total_pages") or meta.get("page")
                if isinstance(page, int) and page > entry["max_page"]:
                    entry["max_page"] = page
            if offset is None:
                break

        return [
            DocumentInfo(
                source=source,
                file_type=info["file_type"],
                chunk_count=info["chunk_count"],
                pages=info["max_page"] or None,
            )
            for source, info in sorted(stats.items())
        ]

    def close(self) -> None:
        self.client.close()
