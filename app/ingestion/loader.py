"""Document loaders for PDF, Markdown, and plain text files."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from pathlib import Path
from urllib.parse import urlsplit

from langchain_core.documents import Document
from pypdf import PdfReader

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset({".pdf", ".md", ".markdown", ".txt"})


def _clean_text(text: str) -> str:
    """Normalize whitespace while preserving paragraph boundaries."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def load_pdf(file_path: Path) -> list[Document]:
    """Extract text page-by-page from a PDF, preserving 1-based page metadata."""
    reader = PdfReader(str(file_path))
    total_pages = len(reader.pages)
    docs: list[Document] = []

    for idx, page in enumerate(reader.pages, start=1):
        raw_text = page.extract_text() or ""
        cleaned = _clean_text(raw_text)
        if not cleaned:
            continue
        docs.append(
            Document(
                page_content=cleaned,
                metadata={
                    "source": file_path.name,
                    "file_type": "pdf",
                    "page": idx,
                    "total_pages": total_pages,
                },
            )
        )

    logger.info("Loaded PDF %s (%d non-empty pages)", file_path.name, len(docs))
    return docs


def load_markdown(file_path: Path) -> list[Document]:
    """Load Markdown split along H2 headings so section titles stay attached as metadata."""
    raw = file_path.read_text(encoding="utf-8")
    cleaned = _clean_text(raw)
    if not cleaned:
        return []

    sections = re.split(r"(?m)^(?=##\s+)", cleaned)
    docs: list[Document] = []
    doc_title: str | None = None

    for part in sections:
        part = part.strip()
        if not part:
            continue
        lines = part.splitlines()
        first_line = lines[0].strip()
        if first_line.startswith("# ") and not first_line.startswith("## "):
            doc_title = first_line.lstrip("# ").strip()
            # Keep intro text if there is substantive content beyond the title
            if len(lines) > 1:
                docs.append(
                    Document(
                        page_content=part,
                        metadata={
                            "source": file_path.name,
                            "file_type": "md",
                            "page": 1,
                            "section": doc_title,
                        },
                    )
                )
            continue

        section_heading = (
            first_line.lstrip("# ").strip() if first_line.startswith("## ") else doc_title
        )
        content = f"{doc_title}\n{part}" if doc_title and not part.startswith("# ") else part
        docs.append(
            Document(
                page_content=content,
                metadata={
                    "source": file_path.name,
                    "file_type": "md",
                    "page": 1,
                    "section": section_heading,
                },
            )
        )

    if not docs:
        docs.append(
            Document(
                page_content=cleaned,
                metadata={"source": file_path.name, "file_type": "md", "page": 1},
            )
        )

    logger.info("Loaded Markdown %s (%d sections)", file_path.name, len(docs))
    return docs


def load_text(file_path: Path) -> list[Document]:
    """Load a plain text document."""
    cleaned = _clean_text(file_path.read_text(encoding="utf-8"))
    if not cleaned:
        return []
    return [
        Document(
            page_content=cleaned,
            metadata={"source": file_path.name, "file_type": "txt", "page": 1},
        )
    ]


def _school_source(path: Path) -> dict:
    """Use the snapshot's provenance and OCR only while the file matches its digest."""
    sidecar = path.parent / ".sources" / (path.name + ".json")
    if not sidecar.is_file():
        return {}
    source = json.loads(sidecar.read_text(encoding="utf-8"))
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != source["sha256"]:
            logger.warning("Ignoring outdated source metadata for %s", path.name)
            return {}
    url = urlsplit(source["url"])
    if url.scheme != "https" or url.netloc not in {"www-ensab.uh1.ac.ma", "cfc-ensab.uh1.ac.ma"}:
        raise ValueError("Unexpected school source URL")
    return source


def load_document(file_path: Path) -> list[Document]:
    """Dispatch document loading based on file extension."""
    suffix = file_path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type '{suffix}'. Supported: {sorted(SUPPORTED_EXTENSIONS)}"
        )
    source = _school_source(file_path)
    if suffix == ".pdf" and source.get("pages"):
        # Preserve the page numbering of the original, including blank pages.
        pages = source["pages"]
        docs = [
            Document(
                page_content=text,
                metadata={
                    "source": file_path.name,
                    "file_type": "pdf",
                    "page": number,
                    "total_pages": len(pages),
                },
            )
            for number, text in enumerate(pages, 1)
            if text.strip()
        ]
    elif suffix == ".pdf":
        docs = load_pdf(file_path)
    elif suffix in {".md", ".markdown"}:
        docs = load_markdown(file_path)
    else:
        docs = load_text(file_path)
    if source:
        for doc in docs:
            doc.metadata.update(
                source_url=source["url"],
                title=source["title"],
                ocr=doc.metadata["page"] in source.get("ocr", []),
            )
    return docs
