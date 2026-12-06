# ENSA Berrechid UniRAG Assistant

An English-language university chatbot for local study. Ask a question, follow the retrieval steps, and select a numbered citation to inspect the exact passage or open the current source document.

Run **`make serve-school`** for the [ENSAB public archive](data/ensab/README.md) if the local snapshot is present. It has its own index and chat history. Use **`make serve-practice`** for entirely fictional English exercises.

The original **`make serve`** demo below mixes public information with fictional policies and dates. Check official school notices before relying on an answer.

## Run locally

Install Python 3.12 and `uv`, then run these commands from the repository root.

```bash
make setup
# Set GOOGLE_API_KEY in .env for the default Gemini chat model.
make serve
```

Open [the chat](http://127.0.0.1:8000) or [the API reference](http://127.0.0.1:8000/docs).
The server listens on loopback. The first run downloads the embedding models and indexes the bundled files if the collection is empty.

FastEmbed, Qdrant and SQLite run locally. With Gemini, the app sends questions, selected conversation context and document passages to Google. For local generation, install the Ollama extra with `uv sync --extra ollama`, select `LLM_PROVIDER=ollama`, and set `LLM_MODEL` to an installed model that supports structured output.

## Try the workflow

1. Ask “How long must my final internship last, and when is the report due?” The answer can require evidence from two documents.
2. Select a reference to inspect its passage. PDF links open at the cited page when the viewer supports it.
3. Ask “What paperwork do I need for it?” in the same chat.
4. Try “What is the exact daily library late fee?” The sample corpus gives borrowing rules but no fine.

The graph combines dense and BM25 rankings, grades passages, and can search again for missing evidence. It retries malformed grades and invalid citation references once before withholding the answer. A valid number identifies a passage. Whether that passage supports the claim still requires judgment.

## Use your own documents

Upload PDF, Markdown or text files in **Documents**, or put files into `data/raw/` and use **Re-index**. Text extraction requires readable text. Scanned images need OCR elsewhere first.

- Uploading an existing filename replaces it after parsing and indexing succeed.
- Deleting a document removes its source file and indexed passages.
- Reindexing replaces the index with the supported files currently in the directory. Stop the server before using the equivalent CLI command, `uv run python scripts/ingest.py --reset`, because embedded Qdrant locks its directory.
- Keep backups. The local rollback handles ordinary write errors while the process and store remain available. It is not crash recovery.
- **New Chat** starts a separate thread. Existing checkpoints remain in SQLite.

The sample files are already included. Running `make sample-docs` overwrites files with the same sample names.

## Evaluate

```bash
make test
make lint
uv run python eval/evaluate.py --mode retrieval --k 5
# Optional. These answer comparisons use the configured chat model and a judge.
uv run python eval/evaluate.py --mode full --variants no_rag hybrid graded corrective --ids q05 q14 q19
```

The evaluator builds a temporary in-memory index from the raw documents, so it can run alongside the app. The default retrieval comparison uses local embeddings and needs no chat API key. Full evaluation can consume substantial provider quota. Start with a few IDs.

Read the [evaluation results and scoring rules](docs/EVALUATION.md), [architecture guide](docs/ARCHITECTURE.md), or [request walkthrough](docs/STEP_BY_STEP_WALKTHROUGH.md).
