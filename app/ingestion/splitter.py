"""Chunking strategy with deterministic IDs and section metadata preservation."""

from __future__ import annotations

import hashlib
import re
import uuid

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

_SECTION_PATTERN = re.compile(r"(?m)^(?:\d+\.\s+|#{1,3}\s+)([^\n]{3,90})$")


def _extract_section_hint(text: str) -> str | None:
    match = _SECTION_PATTERN.search(text)
    if match:
        return match.group(1).strip()
    return None


def split_documents(
    documents: list[Document],
    *,
    chunk_size: int = 800,
    chunk_overlap: int = 120,
) -> tuple[list[Document], list[str]]:
    """Split documents into overlapping chunks with deterministic UUID5 IDs."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=[r"\n(?=\d+\.\s+)", r"\n\n", r"\n", r"\. ", r"; ", " ", ""],
        is_separator_regex=True,
        length_function=len,
    )

    chunks = splitter.split_documents(documents)
    ids: list[str] = []
    last_section_by_source: dict[str, str | None] = {}

    for idx, chunk in enumerate(chunks):
        source = str(chunk.metadata.get("source", "unknown"))
        page = chunk.metadata.get("page", 1)

        # Carry forward detected section heading across chunks within the same document
        section = chunk.metadata.get("section") or _extract_section_hint(chunk.page_content)
        if section:
            last_section_by_source[source] = section
        else:
            section = last_section_by_source.get(source)

        chunk.metadata["chunk_index"] = idx
        if section:
            chunk.metadata["section"] = section

        digest = hashlib.sha256(chunk.page_content.encode("utf-8")).hexdigest()[:12]
        deterministic_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{source}:{page}:{idx}:{digest}"))
        ids.append(deterministic_id)

    return chunks, ids
