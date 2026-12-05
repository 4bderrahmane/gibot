# Architecture & Technology Guide — ENSA Berrechid UniRAG Assistant

This document explains **every technology used in this project**, **why it was chosen**, and **how the system works end-to-end**—from document ingestion to hybrid retrieval, LangGraph Corrective RAG orchestration, FastAPI SSE streaming, evaluation, and testing.

It is structured to serve both as technical documentation for your **university report/defense (soutenance)** and as a reference for production **GenAI engineering** patterns (LangChain, LangGraph, Qdrant, FastAPI). For a concrete, code-level trace of a single PDF upload and a live multi-turn chat request from browser click to streamed tokens, see [STEP_BY_STEP_WALKTHROUGH.md](STEP_BY_STEP_WALKTHROUGH.md).

---

## 1. High-Level System Architecture

The application is split into two decoupled pipelines sharing a local **Qdrant** hybrid vector store:

1. **Offline Ingestion Pipeline**: Extracts text from PDF, Markdown, and TXT documents, splits them into section-aware overlapping chunks, computes both **dense semantic embeddings** and **sparse BM25 vectors**, and upserts them into Qdrant.
2. **Online Q&A Pipeline (FastAPI + LangGraph)**: Accepts user questions over REST or **Server-Sent Events (SSE)**, runs a stateful **Corrective RAG (CRAG)** graph with persistent multi-turn memory, streams live node statuses and LLM tokens to the Web UI, and returns verified page-level citations.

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
| **Config & Contracts** | **Pydantic v2**, **`pydantic-settings`** | Typed `.env` configuration (`app/core/config.py`), API request/response contracts (`app/schemas/api.py`), structured LLM output schemas | Catches misconfigurations early, gives automatic OpenAPI Swagger docs, and guarantees type-safe structured outputs from Gemini. |
| **LLM Abstraction** | **`langchain`**, **`langchain-core`**, **`langchain-google-genai`** | Unified `BaseChatModel` interface (`ChatGoogleGenerativeAI`), message primitives, `.with_structured_output()` | Avoids vendor lock-in: switching from Gemini (`gemini-3.5-flash-lite`) to OpenAI, Groq, or local Ollama is a 1-line `.env` change in `app/core/llm.py`. |
| **Agent / Workflow Orchestration** | **`langgraph`**, **`langgraph-checkpoint-sqlite`**, **`aiosqlite`** | Explicit stateful graph (`StateGraph`), conditional routing, retry loop, async SQLite conversation memory (`AsyncSqliteSaver`) | Unlike rigid linear chains, LangGraph makes branching (`generate` vs. `rewrite_query` vs. `refuse`), cycles, per-thread memory, and live node streaming explicit and inspectable. |
| **Vector Database & Hybrid Search** | **`qdrant-client`**, **`langchain-qdrant`** | Embedded local disk storage (`data/storage/qdrant`), native **Hybrid Search** fusing dense cosine similarity + sparse BM25 via **Reciprocal Rank Fusion (RRF)** | Runs locally with zero Docker setup while scaling directly to Qdrant Cloud/Docker via `QDRANT_URL`; supports native metadata filtering (`metadata.source`) and hybrid search out of the box. |
| **Local Embeddings** | **`fastembed`** (`BAAI/bge-small-en-v1.5` + `Qdrant/bm25`) | Runs 384-dim dense embeddings and BM25 sparse lexical vectors locally on CPU via **ONNX Runtime** | Zero API cost for indexing/retrieval, ~70 MB footprint (avoids multi-GB PyTorch downloads), and works offline. Can switch to Gemini (`gemini-embedding-001`) or OpenAI embeddings in `.env`. |
| **Document Parsing & Generation** | **`pypdf`**, **`langchain-text-splitters`**, **`fpdf2`** | Extracts PDF text page-by-page (`pypdf`), splits text with regex section separators, generates synthetic ENSA Berrechid PDFs (`fpdf2`) | Pure Python, lightweight, preserves 1-based page numbers and Markdown section headings for accurate citations. |
| **Backend API** | **`fastapi`**, **`uvicorn`**, **`python-multipart`** | Async REST API, SSE streaming (`StreamingResponse`), lifespan resource management, multipart file uploads | Industry standard for Python AI backends; native async support for `graph.astream_events()` and auto-generated Swagger UI at `/docs`. |
| **Frontend UI** | **Vanilla HTML / CSS / JavaScript** (`app/static/`) | Streaming chat interface, live LangGraph step pills, expandable citations, drag-and-drop PDF upload, Mermaid viewer | Served directly by FastAPI with zero Node build step or external CDN failure points during a live presentation. |
| **Testing & Eval** | **`pytest`**, **`pytest-asyncio`**, **`httpx`** | Isolated unit/integration tests (`tests/`) + offline retrieval ablation & LLM-as-a-Judge benchmark (`eval/evaluate.py`) | Tests run in ~1 second without hitting any external API using in-memory Qdrant and scripted fake LLMs. |

---

## 3. Why Corrective RAG Instead of Fine-Tuning?

1. **Dynamic Institutional Knowledge**: Academic calendars, exam schedules, PFE deadlines, and circulars change every semester. Fine-tuning bakes facts into model weights and requires curating datasets + GPU retraining on every change. With RAG, uploading a new PDF updates the assistant in seconds.
2. **Traceability & Citations**: Every factual claim links back to a specific document filename, page number, section, and verbatim excerpt (`[1]`, `[2]`).
3. **Hallucination Resistance**: A fine-tuned LLM still guesses when asked about something outside its training data. Our Corrective RAG pipeline explicitly grades retrieved evidence and routes unsupported questions to a deterministic `refuse` node.

---

## 4. Deep Dive: Offline Ingestion Pipeline

Files: [app/ingestion/loader.py](file:///home/akhbabez/batbot/app/ingestion/loader.py), [app/ingestion/splitter.py](file:///home/akhbabez/batbot/app/ingestion/splitter.py), [app/ingestion/pipeline.py](file:///home/akhbabez/batbot/app/ingestion/pipeline.py), [app/retrieval/store.py](file:///home/akhbabez/batbot/app/retrieval/store.py)

1. **Loading (`load_document`)**:
   - **PDFs (`.pdf`)**: Parsed page-by-page using `pypdf.PdfReader`. Whitespace is normalized while keeping paragraph boundaries, and metadata attaches `source`, `file_type="pdf"`, `page` (1-indexed), and `total_pages`.
   - **Markdown (`.md` / `.markdown`)**: Split along `## ` H2 headings so each logical FAQ topic stays intact and retains its heading in `metadata["section"]`.
   - **Text (`.txt`)**: Cleaned and wrapped as a single `Document`.
2. **Section-Aware Chunking (`split_documents`)**:
   - Uses `RecursiveCharacterTextSplitter` with `is_separator_regex=True`, prioritizing numbered section boundaries (`\n(?=\d+\.\s+)`), then blank lines, newlines, and sentences.
   - Configured to `CHUNK_SIZE=1400` characters with `CHUNK_OVERLAP=200` so multi-item lists (such as all 6 ENSA Berrechid engineering tracks or the full PFE submission checklist) remain intact in a single chunk instead of getting sliced mid-list.
   - Carries forward detected numbered section titles across consecutive chunks of the same document.
   - Generates **deterministic UUID5 IDs** from `(source, page, chunk_index, sha256(content)[:12])`.
3. **Dual-Vector Hybrid Indexing (`HybridVectorStore`)**:
   - Creates a Qdrant collection with **two vector spaces**:
     - **Dense vector** (384 dimensions, Cosine similarity) from `BAAI/bge-small-en-v1.5` (captures semantic meaning, e.g., *"resit exam"* ↔ *"Rattrapage"*).
     - **Sparse vector** (`langchain-sparse`, IDF modifier) from `Qdrant/bm25` (captures exact codes, acronyms, emails, and form IDs like `ISIBD`, `GMSI`, `Form SCO-04`, `Form STG-01`, `LAMSAD`, `ensa.stages@uhp.ac.ma`).
   - **Idempotent per-source replacement (`upsert_source_chunks`)**: Deletes any prior Qdrant points matching `metadata.source == filename` before inserting the new chunks, preventing duplicate or stale chunks if a PDF is edited and re-uploaded.

---

## 5. Deep Dive: Online LangGraph Corrective RAG Workflow

Files: [app/graph/state.py](file:///home/akhbabez/batbot/app/graph/state.py), [app/graph/prompts.py](file:///home/akhbabez/batbot/app/graph/prompts.py), [app/graph/nodes.py](file:///home/akhbabez/batbot/app/graph/nodes.py), [app/graph/workflow.py](file:///home/akhbabez/batbot/app/graph/workflow.py)

### Graph Topology

```mermaid
flowchart TD
    START(["START"]) --> CTX["contextualize_query"]
    CTX --> RET["retrieve (Hybrid Dense + BM25 RRF)"]
    RET --> GRD["grade_documents (Pydantic Batch Grader)"]
    GRD -->|"relevant_docs non-empty"| GEN["generate (Grounded + Inline Citations)"]
    GRD -->|"empty & rewrite_count < max"| REW["rewrite_query"]
    REW --> RET
    GRD -->|"empty & retries exhausted"| REF["refuse (Safe Fallback)"]
    GEN --> END(["END"])
    REF --> END
```

*(You can also inspect the live compiled Mermaid output at any time via `GET /api/v1/graph/mermaid` or the **Inspect LangGraph Flow** modal in the Web UI.)*

### State Design (`RAGState`)

- `messages: Annotated[list[AnyMessage], add_messages]` — Managed by LangGraph's built-in `add_messages` reducer and persisted per `thread_id` in SQLite (`AsyncSqliteSaver`), enabling seamless multi-turn memory across requests and server restarts.
- **Per-turn ephemeral fields** (`standalone_query`, `source_filter`, `retrieved_docs`, `relevant_docs`, `rewrite_count`, `refused`, `citations`, `steps`) — Explicitly reset at the start of each user turn (`_build_turn_input` in `app/api/routes.py`) so previous turns' retrieval state never leaks into a new question.

### Node-by-Node Walkthrough

1. **`contextualize_query`**:
   - **Turn-1 Fast-Path**: If there are no prior messages in the thread, skips the LLM call entirely and uses the raw user question directly (saving latency and API quota).
   - **Turn-2+ Follow-ups**: Uses the last 6 messages of history to rewrite ambiguous follow-ups (*"What about for the Engineering Cycle?"*) into a self-contained search query.
2. **`retrieve`**:
   - Executes `store.hybrid_search(standalone_query, k=6, source_filter=...)` in Qdrant, fusing dense semantic rank and sparse BM25 rank via **Reciprocal Rank Fusion (RRF)** and optionally filtering by a single document chosen in the UI sidebar.
3. **`grade_documents`**:
   - Instead of making 6 separate LLM calls (slow and rate-limit heavy), formats all retrieved chunks `[0]..[5]` into a **single batch prompt** using `llm.with_structured_output(BatchGradeResult)` returning `relevant_indices: list[int]` and `reasoning: str`.
   - Always validates relevance against the **Original User Question** (even after a query rewrite) to prevent query-drift hallucinations.
   - Fails fast on real API auth/quota errors, while gracefully falling back to the top 3 passages only on schema validation/parsing errors.
4. **Conditional Routing (`route_after_grading`)**:
   - Relevant passages found → **`generate`**
   - No relevant passages and `rewrite_count < MAX_QUERY_REWRITES` (default `1`) → **`rewrite_query`** → loops back to **`retrieve`**
   - No relevant passages and retries exhausted → **`refuse`**
5. **`rewrite_query`**:
   - Rephrases informal wording into clearer search terms in English while strictly preserving the user's core subject (never substituting unrelated engineering terms for an out-of-scope topic).
6. **`generate`**:
   - Formats the filtered `relevant_docs` into numbered blocks (`[1] Source: ... | Page: ... | Section: ...`) and instructs Gemini to answer strictly from those passages with inline bracketed citations `[1]`, `[2]`.
   - Passes LangGraph's `config` into `await llm.ainvoke(prompt_messages, config=config)` so `astream_events` captures live token chunks exclusively from this node.
7. **`refuse`**:
   - Deterministic, zero-LLM-call fallback stating that the indexed ENSA Berrechid documents do not contain verified information on that topic.

---

## 6. Deep Dive: FastAPI Backend & SSE Streaming

Files: [app/main.py](file:///home/akhbabez/batbot/app/main.py), [app/api/routes.py](file:///home/akhbabez/batbot/app/api/routes.py)

### Application Factory & Async Lifespan
- `create_app(...)` supports dependency injection of `settings`, `store`, `llm_factory`, and `checkpointer`, allowing the same app code to run in production (disk Qdrant + `AsyncSqliteSaver`) and in unit tests (`:memory:` Qdrant + `MemorySaver` + `ScriptedChatModel`).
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
| `POST` | `/api/v1/documents/reindex` | Drops and rebuilds the Qdrant collection from `data/raw/` |
| `DELETE` | `/api/v1/documents/{source}` | Removes a document's chunks from Qdrant and deletes its file from `data/raw/` |

### SSE Event Protocol (`/api/v1/chat/stream`)
Using `graph.astream_events(turn_input, config=config, version="v2")`, the server streams four typed SSE events:
1. `event: meta` — `{"thread_id": "..."}` (persisted by the frontend for follow-up turns)
2. `event: status` — `{"node": "retrieve", "label": "Searching university docs (Hybrid Dense + BM25)..."}` (drives live pipeline trace pills in the UI)
3. `event: token` — `{"content": "..."}` (streamed live only from `on_chat_model_stream` events where `metadata.langgraph_node == "generate"`, or emitted once for deterministic `refuse` responses)
4. `event: done` — `{"thread_id", "citations", "standalone_query", "rewritten", "refused", "steps"}`
5. `event: error` — `{"detail": "...", "code": "..."}` (graceful UI error card on missing API key or upstream failure)

---

## 7. Evaluation & Automated Testing

### Evaluation Suite (`eval/dataset.json`, `eval/evaluate.py`)
A 20-question golden benchmark tailored to ENSA Berrechid (13 single-doc, 3 multi-doc, 4 out-of-scope refusal traps):
- **Offline Retrieval Ablation (`--mode retrieval`)**: Compares **Dense-only** vs. **Hybrid (Dense + BM25 RRF)** on `Hit Rate@k`, `Source Recall@k`, and `MRR@k` with zero API cost.
- **Full End-to-End Benchmark (`--mode full`)**: Runs the Corrective RAG graph side-by-side against a **No-RAG baseline LLM** and grades both with a structured Pydantic LLM-as-a-Judge (`correctness`, `faithfulness`, `has_citations`, and `out_of_scope_refusal_accuracy`), saving timestamped JSON reports in `eval/results/`.

### Automated Test Suite (`tests/`)
13 fast `pytest` tests (~1 second total, zero external network calls):
- [tests/test_ingestion.py](file:///home/akhbabez/batbot/tests/test_ingestion.py): PDF page metadata, Markdown section splitting, unsupported file rejection, deterministic UUID5 IDs, Qdrant upsert/replace/search/delete.
- [tests/test_graph.py](file:///home/akhbabez/batbot/tests/test_graph.py): All 4 LangGraph paths—happy path with citations, self-correcting rewrite loop recovery, out-of-scope refusal, and multi-turn `MemorySaver` follow-up contextualization.
- [tests/test_api.py](file:///home/akhbabez/batbot/tests/test_api.py): `/`, `/health`, `/graph/mermaid`, `/chat`, `/chat/stream` SSE framing, file upload/validation/deletion, and HTTP `503` when credentials are missing.

---

## 8. Scaling Path to Full Production

Because every infrastructure boundary is abstracted behind interfaces and `.env` variables, moving from local laptop demo to cloud production requires minimal code changes:

1. **Vector Store**: Set `QDRANT_URL` and `QDRANT_API_KEY` in `.env` to point `HybridVectorStore` at a managed Qdrant Cloud cluster or Docker container (removing the single-process local file lock and enabling multi-worker Uvicorn/Gunicorn).
2. **Checkpointer**: Swap `AsyncSqliteSaver` in `app/main.py` for `langgraph-checkpoint-postgres` (`AsyncPostgresSaver`) for horizontally scaled multi-instance memory.
3. **LLM / Embeddings**: Switch `LLM_PROVIDER` (`google`, `openai`, `groq`, `ollama`) or `EMBEDDING_PROVIDER` (`fastembed`, `google`, `openai`) in `.env`.
4. **Observability**: Set `LANGCHAIN_TRACING_V2=true` and `LANGCHAIN_API_KEY` in `.env` to automatically trace every LangGraph node execution, latency, and token count in **LangSmith**.

---

## 9. Recommended Code Reading Order (Study & Defense Guide)

If you want to understand every line before your university defense or internship:

1. [app/core/config.py](file:///home/akhbabez/batbot/app/core/config.py) & [app/core/llm.py](file:///home/akhbabez/batbot/app/core/llm.py) — Environment settings and provider factories.
2. [app/ingestion/loader.py](file:///home/akhbabez/batbot/app/ingestion/loader.py) → [app/ingestion/splitter.py](file:///home/akhbabez/batbot/app/ingestion/splitter.py) → [app/retrieval/store.py](file:///home/akhbabez/batbot/app/retrieval/store.py) — How PDFs become dense + BM25 hybrid vectors in Qdrant.
3. [app/graph/state.py](file:///home/akhbabez/batbot/app/graph/state.py) → [app/graph/prompts.py](file:///home/akhbabez/batbot/app/graph/prompts.py) → [app/graph/nodes.py](file:///home/akhbabez/batbot/app/graph/nodes.py) → [app/graph/workflow.py](file:///home/akhbabez/batbot/app/graph/workflow.py) — The heart of the Corrective RAG LangGraph agent.
4. [app/main.py](file:///home/akhbabez/batbot/app/main.py) & [app/api/routes.py](file:///home/akhbabez/batbot/app/api/routes.py) — FastAPI lifespan, SSE streaming, and file upload APIs.
5. [app/static/app.js](file:///home/akhbabez/batbot/app/static/app.js) — How the browser parses live SSE streams and renders citations.
6. [eval/evaluate.py](file:///home/akhbabez/batbot/eval/evaluate.py) & [tests/test_graph.py](file:///home/akhbabez/batbot/tests/test_graph.py) — How to quantitatively evaluate and unit-test non-deterministic LLM workflows.
