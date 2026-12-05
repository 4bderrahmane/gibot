"""CLI to ingest documents from data/raw/ into the local Qdrant hybrid vector store.

Usage:
    uv run python scripts/ingest.py
    uv run python scripts/ingest.py --reset
    uv run python scripts/ingest.py --dir path/to/your/real/docs --reset
"""

from __future__ import annotations

import argparse
from pathlib import Path

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.ingestion.pipeline import IngestionPipeline
from app.retrieval.store import HybridVectorStore


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest university documents into Qdrant.")
    parser.add_argument(
        "--dir",
        type=Path,
        default=None,
        help="Directory containing PDF, Markdown, or TXT files (defaults to DATA_RAW_DIR).",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Replace the index with the selected directory after parsing all files.",
    )
    args = parser.parse_args()

    settings = get_settings()
    setup_logging(settings.log_level)

    store = HybridVectorStore(settings)
    try:
        pipeline = IngestionPipeline(store, settings)
        summary = pipeline.ingest_directory(args.dir, reset=args.reset)
        print("\n=== Ingestion Summary ===")
        total = 0
        for filename, count in summary.items():
            print(f"  {filename:<40} {count:>3} chunks")
            total += count
        print(f"  {'TOTAL':<40} {total:>3} chunks")
        print(f"Qdrant total stored chunks: {store.count_chunks()}")
    finally:
        store.close()


if __name__ == "__main__":
    main()
