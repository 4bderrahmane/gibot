# Architecture & Technology Guide — ENSA Berrechid UniRAG Assistant

This English-language local demo uses a small sample corpus containing fictional policies. See the [request walkthrough](STEP_BY_STEP_WALKTHROUGH.md) for a concrete example.

## 1. High-Level System Architecture

The application is split into two decoupled pipelines sharing a local **Qdrant** hybrid vector store:

1. **Offline Ingestion Pipeline**: Extracts text from PDF, Markdown, and TXT documents, splits them into section-aware overlapping chunks, computes both **dense semantic embeddings** and **sparse BM25 vectors**, and upserts them into Qdrant.
2. **Online Q&A Pipeline (FastAPI + LangGraph)**: Accepts user questions over REST or **Server-Sent Events (SSE)**, runs a stateful **Corrective RAG (CRAG)** graph with persistent multi-turn memory, streams live node statuses and LLM tokens to the Web UI, and returns numbered references to the passages cited by the model.

```mermaid
flowchart LR
    subgraph Client["Web UI (HTML / CSS / JS)"]
        UI["Chat + Citations + PDF Upload"]
    end

    subgraph API["FastAPI Backend (app/main.py, app/api/routes.py)"]
        REST["REST Endpoints (/documents, /health, /graph)"]
        SSE["SSE Stream (/api/v1/chat/stream)"]
    end

    subgraph Ingestion["Ingestion Pipeline (app/ingestion/)"]
        LOAD["Loaders (pypdf / Markdown / TXT)"]
        SPLIT["Section-Aware Chunker + UUID5 IDs"]
    end

    subgraph Orchestration["LangGraph Corrective RAG (app/graph/)"]
        GRAPH["Compiled StateGraph (6 Nodes)"]
        MEM[("SQLite Checkpointer (thread_id)")]
    end

    subgraph Retrieval["Hybrid Store (app/retrieval/store.py)"]
        QDRANT[("Qdrant Local Store (Dense + BM25 RRF)")]
        EMBED["FastEmbed ONNX (bge-small + bm25)"]
    end

    subgraph LLM["LLM Provider Layer (app/core/llm.py)"]
        GEMINI["Google Gemini API (gemini-3.5-flash-lite)"]
    end

    UI <-->|"HTTP / SSE Events"| SSE
    UI <-->|"Upload / List / Delete"| REST
    REST --> LOAD --> SPLIT --> EMBED --> QDRANT
    SSE --> GRAPH
    GRAPH <--> MEM
    GRAPH <-->|"Hybrid Search"| QDRANT
    GRAPH <-->|"Structured Grading & Generation"| GEMINI
```

---

## 2. Exact Technology Stack & Why Each Choice Was Made

| Layer | Technology / Package | Exact Role in This Project | Why Chosen Over Alternatives |
| :--- | :--- | :--- | :--- |
| **Language & Tooling** | **Python 3.12**, **`uv`**, **`ruff`** | Runtime, fast deterministic dependency/venv management (`pyproject.toml` + `uv.lock`), linting | `uv` resolves and locks dependencies in seconds; Python 3.12 ensures full wheel compatibility with `onnxruntime` and `qdrant-client`. |
| **Config & Contracts** | **Pydantic v2**, **`pydantic-settings`** | Typed `.env` configuration (`app/core/config.py`), API request/response contracts (`app/schemas/api.py`), structured LLM output schemas | Catches misconfigurations early, gives automatic OpenAPI Swagger docs, and validates structured responses. |
| **LLM Abstraction** | **`langchain`**, **`langchain-core`**, **`langchain-google-genai`** | Unified `BaseChatModel` interface (`ChatGoogleGenerativeAI`), message primitives, `.with_structured_output()` | Alternative providers require the matching package extra, model and credentials or local server. |
| **Agent / Workflow Orchestration** | **`langgraph`**, **`langgraph-checkpoint-sqlite`**, **`aiosqlite`** | Explicit stateful graph (`StateGraph`), conditional routing, retry loop, async SQLite conversation memory (`AsyncSqliteSaver`) | Unlike rigid linear chains, LangGraph makes branching (`generate` vs. `rewrite_query` vs. `refuse`), cycles, per-thread memory, and live node streaming explicit and inspectable. |
| **Vector Database & Hybrid Search** | **`qdrant-client`**, **`langchain-qdrant`** | Embedded local disk storage (`data/storage/qdrant`), native **Hybrid Search** fusing dense cosine similarity + sparse BM25 via **Reciprocal Rank Fusion (RRF)** | Runs locally with zero Docker setup while scaling directly to Qdrant Cloud/Docker via `QDRANT_URL`; supports native metadata filtering (`metadata.source`) and hybrid search out of the box. |
| **Local Embeddings** | **`fastembed`** (`BAAI/bge-small-en-v1.5` + `Qdrant/bm25`) | Runs 384-dim dense embeddings and BM25 sparse lexical vectors locally on CPU via **ONNX Runtime** | Zero API cost for indexing/retrieval, ~70 MB footprint (avoids multi-GB PyTorch downloads), and works offline. Can switch to Gemini (`gemini-embedding-001`) or OpenAI embeddings in `.env`. |
| **Document Parsing & Generation** | **`pypdf`**, **`langchain-text-splitters`**, **`fpdf2`** | Extracts PDF text page-by-page (`pypdf`), splits text with regex section separators, generates synthetic ENSA Berrechid PDFs (`fpdf2`) | Pure Python, lightweight, preserves 1-based page numbers and Markdown section headings for accurate citations. |
| **Backend API** | **`fastapi`**, **`uvicorn`**, **`python-multipart`** | Async REST API, SSE streaming (`StreamingResponse`), lifespan resource management, multipart file uploads | Industry standard for Python AI backends; native async support for `graph.astream_events()` and auto-generated Swagger UI at `/docs`. |
| **Frontend UI** | **Vanilla HTML / CSS / JavaScript** (`app/static/`) | Streaming chat interface, live LangGraph step pills, expandable citations, drag-and-drop PDF upload, Mermaid viewer | Served directly by FastAPI with zero Node build step or external CDN failure points during a live presentation. |
| **Testing & Eval** | **`pytest`**, **`pytest-asyncio`**, **`httpx`** | Isolated unit/integration tests (`tests/`) + offline retrieval ablation & LLM-as-a-Judge benchmark (`eval/evaluate.py`) | Tests run in ~1 second without hitting any external API using in-memory Qdrant and scripted fake LLMs. |

---

## 3. Why retrieve documents?

Policies change. Reindexing a document lets the assistant use a revised calendar and show the text used to answer. Retrieval can still miss evidence, the grader can misclassify a passage, and the generator can misinterpret it. Readers can inspect the cited text directly.

## 4. Deep Dive: Offline Ingestion Pipeline

Files: [app/ingestion/loader.py](../app/ingestion/loader.py), [app/ingestion/splitter.py](../app/ingestion/splitter.py), [app/ingestion/pipeline.py](../app/ingestion/pipeline.py), [app/retrieval/store.py](../app/retrieval/store.py)

1. **Loading (`load_document`)**:
   - **PDFs (`.pdf`)**: Parsed page-by-page using `pypdf.PdfReader`. Whitespace is normalized while keeping paragraph boundaries, and metadata attaches `source`, `file_type="pdf"`, `page` (1-indexed), and `total_pages`.
   - **Markdown (`.md` / `.markdown`)**: Split along `## ` H2 headings so each logical FAQ topic stays intact and retains its heading in `metadata["section"]`.
   - **Text (`.txt`)**: Cleaned and wrapped as a single `Document`.
2. **Section-Aware Chunking (`split_documents`)**:
   - Uses `RecursiveCharacterTextSplitter` with `is_separator_regex=True`, prioritizing numbered section boundaries (`\n(?=\d+\.\s+)`), then blank lines, newlines, and sentences.
   - The default limit is 1,400 characters with up to 200 characters of overlap. PDF pages are processed separately, so an answer may span multiple chunks.
   - Carries forward detected numbered section titles across consecutive chunks of the same document.
   - Generates **deterministic UUID5 IDs** from `(source, page, chunk_index, sha256(content)[:12])`.
3. **Dual-Vector Hybrid Indexing (`HybridVectorStore`)**:
   - Creates a Qdrant collection with **two vector spaces**:
     - **Dense vector** (384 dimensions, Cosine similarity) from `BAAI/bge-small-en-v1.5` (captures semantic meaning, e.g., *"resit exam"* ↔ *"Rattrapage"*).
     - **Sparse vector** (`langchain-sparse`, IDF modifier) from `Qdrant/bm25` (captures exact codes, acronyms, emails, and form IDs like `ISIBD`, `GMSI`, `Form SCO-04`, `Form STG-01`, `LAMSAD`, `ensa.stages@uhp.ac.ma`).
   - `HybridVectorStore.replace` snapshots affected points in memory, writes replacements and removes stale IDs. A local lock serializes access. On ordinary exceptions it attempts to restore the snapshot. A full rebuild parses every file before replacing points.

---

## 5. Deep Dive: Online LangGraph Corrective RAG Workflow

Files: [app/graph/state.py](../app/graph/state.py), [app/graph/prompts.py](../app/graph/prompts.py), [app/graph/nodes.py](../app/graph/nodes.py), [app/graph/workflow.py](../app/graph/workflow.py)

### Graph Topology

```mermaid
flowchart TD
    START(["START"]) --> CTX["contextualize_query"]
    CTX --> RET["retrieve (Hybrid Dense + BM25 RRF)"]
    RET --> GRD["grade_documents (Pydantic Batch Grader)"]
    GRD -->|"usable evidence and search complete"| GEN["generate (Grounded + Inline Citations)"]
    GRD -->|"empty or partial, retries left"| REW["rewrite_query"]
    REW --> RET
    GRD -->|"invalid grade or no evidence after retries"| REF["refuse (Safe Fallback)"]
    GEN --> END(["END"])
    REF --> END
```

*(You can also inspect the live compiled Mermaid output at any time via `GET /api/v1/graph/mermaid` or the **Inspect LangGraph Flow** modal in the Web UI.)*

### State Design (`RAGState`)

- `messages: Annotated[list[AnyMessage], add_messages]` — Managed by LangGraph's built-in `add_messages` reducer and persisted per `thread_id` in SQLite (`AsyncSqliteSaver`), enabling seamless multi-turn memory across requests and server restarts.
- **Per-turn ephemeral fields** (`standalone_query`, `source_filter`, `retrieved_docs`, `relevant_docs`, `rewrite_count`, `refused`, `citations`, `steps`) — Explicitly reset at the start of each user turn (`new_turn` in `app/graph/state.py`) so previous turns' retrieval state never leaks into a new question.

### Node-by-Node Walkthrough

1. **`contextualize_query`**:
   - **Turn-1 Fast-Path**: If there are no prior messages in the thread, skips the LLM call entirely and uses the raw user question directly (saving latency and API quota).
   - **Turn-2+ Follow-ups**: Uses the last 6 messages of history to rewrite ambiguous follow-ups (*"What about for the Engineering Cycle?"*) into a self-contained search query.
2. **`retrieve`**:
   - Executes `store.hybrid_search(standalone_query, k=6, source_filter=...)` in Qdrant, fusing dense semantic rank and sparse BM25 rank via **Reciprocal Rank Fusion (RRF)** and optionally filtering by a single document chosen in the UI sidebar.
3. **`grade_documents`** batches the candidates. The model selects zero-based passage indices and can suggest a focused query in `missing`. A malformed grade gets one retry. A second failure stops generation.
4. **`route_after_grading`** requests another search when evidence is incomplete and budget remains. With no budget left it generates from the available evidence or refuses if none exists.
5. **`rewrite_query`** uses the missing-information query when available. Otherwise a separate model call rephrases the search. The next grade considers earlier relevant passages alongside new results against the original resolved question.
6. **`generate`** sends numbered evidence and the resolved question to the model. The answer must contain in-range one-based references. Invalid references get one retry. Only referenced passages are returned, retaining their numbers. This check cannot establish factual support.
7. **`refuse`** distinguishes lack of evidence from an invalid grade. The generator can also abstain or withhold an answer after a failed citation retry.

## 6. Deep Dive: FastAPI Backend & SSE Streaming

Files: [app/main.py](../app/main.py), [app/api/routes.py](../app/api/routes.py)

### Application Factory & Async Lifespan
- `create_app(...)` supports dependency injection of `settings`, `store`, `llm_factory`, and `checkpointer`, allowing the same app code to run locally (disk Qdrant + `AsyncSqliteSaver`) and in unit tests (`:memory:` Qdrant + `MemorySaver` + `ScriptedChatModel`).
- On startup, the async `lifespan` initializes Qdrant, auto-ingests `data/raw/` if the collection is empty, opens `AsyncSqliteSaver`, and compiles the LangGraph workflow; on shutdown, it cleanly closes both SQLite and Qdrant file locks.
- `_live_settings()` dynamically detects if `GOOGLE_API_KEY` is added to `.env` after startup without requiring a manual server restart.

### Endpoints

| Method | Path | Purpose |
| :--- | :--- | :--- |
| `GET` | `/` | Serves the self-contained Web UI (`app/static/index.html`) |
| `GET` | `/docs` | Auto-generated Swagger / OpenAPI interactive documentation |
| `GET` | `/api/v1/health` | System status, active LLM/embedding models, `llm_configured`, doc/chunk counts |
| `GET` | `/api/v1/graph/mermaid` | Live Mermaid source exported from `graph.get_graph().draw_mermaid()` |
| `POST` | `/api/v1/chat` | Synchronous JSON Q&A returning `answer`, `citations`, `steps`, `rewritten`, `refused`, `thread_id` |
| `POST` | `/api/v1/chat/stream` | **SSE streaming** endpoint emitting real-time events |
| `GET` | `/api/v1/documents` | Lists indexed documents with file type, chunk count, and page count |
| `POST` | `/api/v1/documents/ingest` | Multipart upload (`.pdf`, `.md`, `.txt`, max 20 MB, sanitized filename) + immediate Qdrant indexing |
| `POST` | `/api/v1/documents/reindex` | Replaces the indexed passages from `data/raw/` |
| `GET` | `/api/v1/documents/{source}/file` | Opens the current indexed source from the raw directory |
| `DELETE` | `/api/v1/documents/{source}` | Removes a document's chunks from Qdrant and deletes its file from `data/raw/` |

### SSE Event Protocol (`/api/v1/chat/stream`)
The stream starts with `meta` (thread ID) and reports graph progress through `status`. A provider may emit `draft_start` and incremental `draft` events. Clear any earlier draft on each start. Drafts are provisional and may contain invalid references.

The single `token` event contains the complete final text, including any refusal. Replace the draft with this text. The terminal `done` event carries the citations and trace. Treat `error` or a disconnect before `done` as a failed turn.

## 7. Evaluation

See [the benchmark](EVALUATION.md) for the measured retrieval results, limitations and optional comparison of answer variants.

## 8. Local storage

Run one server against the embedded index. The browser starts a new thread on request and SQLite retains older checkpoints. A citation stores the passage used for that answer. Its file link opens the current version, which may have changed or been deleted since the answer.

## 9. Recommended Code Reading Order (Study & Defense Guide)

If you want to understand every line before your university defense or internship:

1. [app/core/config.py](../app/core/config.py) & [app/core/llm.py](../app/core/llm.py) — Environment settings and provider factories.
2. [app/ingestion/loader.py](../app/ingestion/loader.py) → [app/ingestion/splitter.py](../app/ingestion/splitter.py) → [app/retrieval/store.py](../app/retrieval/store.py) — How PDFs become dense + BM25 hybrid vectors in Qdrant.
3. [app/graph/state.py](../app/graph/state.py) → [app/graph/prompts.py](../app/graph/prompts.py) → [app/graph/nodes.py](../app/graph/nodes.py) → [app/graph/workflow.py](../app/graph/workflow.py) — The heart of the Corrective RAG LangGraph agent.
4. [app/main.py](../app/main.py) & [app/api/routes.py](../app/api/routes.py) — FastAPI lifespan, SSE streaming, and file upload APIs.
5. [app/static/app.js](../app/static/app.js) — How the browser parses live SSE streams and renders citations.
6. [eval/evaluate.py](../eval/evaluate.py) & [tests/test_graph.py](../tests/test_graph.py) — How to quantitatively evaluate and unit-test non-deterministic LLM workflows.
