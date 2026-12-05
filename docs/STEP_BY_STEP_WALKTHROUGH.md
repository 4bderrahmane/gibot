# Step-by-Step Execution Walkthrough (Code-Level Trace)

Follow one upload and an illustrative two-turn conversation through the [local architecture](ARCHITECTURE.md).

## Walkthrough 1: What Happens When You Start the Server (`uvicorn app.main:app`)

1. **App Construction — `create_app()` (`app/main.py`)**
   - Loads typed environment variables from `.env` via `Settings()` (`app/core/config.py`).
   - Mounts `/api/v1/*` routes (`app/api/routes.py`), mounts static files at `/static`, and serves `app/static/index.html` at `GET /`.
2. **Startup Lifespan — `lifespan()` (`app/main.py`)**
   - Instantiates `HybridVectorStore(active_settings)` (`app/retrieval/store.py`):
     - Loads local CPU ONNX embedding model `BAAI/bge-small-en-v1.5` (`LocalFastEmbedEmbeddings`) and sparse BM25 model `Qdrant/bm25` (`FastEmbedSparse`).
     - Opens the embedded local Qdrant folder `data/storage/qdrant` (`QdrantClient(path=...)`).
     - Calls `_ensure_collection()` (`app/retrieval/store.py`): if collection `university_docs` does not exist, probes vector dimension (`384`) and creates a dual-vector collection (384-dim dense Cosine + sparse `langchain-sparse` with IDF weighting).
   - **Auto-seed check (`app/main.py`)**: If `store.count_chunks() == 0` and `data/raw/` has files, automatically runs `pipeline.ingest_directory()`.
   - **Checkpointer & Graph compilation (`app/main.py`)**:
     - Opens an async SQLite connection (`AsyncSqliteSaver.from_conn_string("data/storage/checkpoints.sqlite")`).
     - Calls `build_rag_graph(...)` (`app/graph/workflow.py`), compiling the 6-node `StateGraph(RAGState)` with the SQLite checkpointer attached.
   - Stores `settings`, `live_settings`, `store`, `pipeline`, and `graph` on `app.state`.
3. **Browser Initial Load (`app/static/app.js`)**
   - Immediately fires `GET /api/v1/health` (populates the green model status badge and checks `llm_configured`) and `GET /api/v1/documents` (populates the sidebar document list and filter dropdown).

---

## Walkthrough 2: Step-by-Step Ingestion of One PDF File

Trace of uploading `ensab_internships_and_pfe_guide.pdf` (either via `scripts/ingest.py` or drag-and-drop in the Web UI):

### Step 1 — Receive & Validate File (`app/api/routes.py`, `ingest_document`)
- `_sanitize_filename()` strips any directory path (`Path(filename).name`) and rejects hidden filenames or slashes to prevent path traversal.
- Checks extension against `SUPPORTED_EXTENSIONS` (`{".pdf", ".md", ".markdown", ".txt"}`) and enforces `<= 20 MB`.
- Stages the upload in a temporary directory under the raw directory. The existing file stays in place during parsing and indexing.

### Step 2 — Page-by-Page Text Extraction (`app/ingestion/loader.py`, `load_pdf`)
- `pypdf.PdfReader` reads each page of the PDF.
- `_clean_text()` normalizes `\r\n`, collapses repeated spaces/tabs, and keeps paragraph breaks (`\n\n`).
- Produces a list of LangChain `Document` objects—one per non-empty page:
  ```python
  Document(
      page_content="ENSA BERRECHID (UH1) | Internship & Corporate Relations Office...\n1. Mandatory Internship Progression...",
      metadata={
          "source": "ensab_internships_and_pfe_guide.pdf",
          "file_type": "pdf",
          "page": 1,
          "total_pages": 2,
      },
  )
  ```
  *(For `.md` files, `load_markdown()` at `app/ingestion/loader.py` instead splits on `## ` headings so each FAQ section gets its own `section` metadata.)*

### Step 3 — Section-Aware Chunking & Deterministic IDs (`app/ingestion/splitter.py`, `split_documents`)
- Runs `RecursiveCharacterTextSplitter` with `chunk_size=1400`, `chunk_overlap=200`, `is_separator_regex=True`, and prioritized separators:
  1. `\n(?=\d+\.\s+)` — split right before numbered section headers (`1. ...`, `2. ...`, `3. ...`)
  2. `\n\n` — paragraph boundary
  3. `\n` — line boundary
  4. `\. `, `; `, `" "` — sentence / word fallback
- For each resulting chunk (`idx = 0, 1, 2, ...`):
  - Runs `_extract_section_hint()` regex to detect numbered headings (e.g., `"PFE Supervision, Submission Dossier & Defense Jury"`) and carries that section name forward to subsequent chunks in the same section.
  - Adds `chunk.metadata["chunk_index"] = idx`.
  - Computes a deterministic UUID5:
    ```python
    digest = hashlib.sha256(chunk.page_content.encode("utf-8")).hexdigest()[:12]
    chunk_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{source}:{page}:{idx}:{digest}"))
    ```

### Step 4 — Replace the indexed passages

1. `HybridVectorStore.replace` takes the local store lock and snapshots the affected points, including both vector types.
2. Calls `self.vector_store.add_documents(documents=chunks, ids=ids)`:
   - **Dense pass**: `LocalFastEmbedEmbeddings.embed_documents()` (`app/core/llm.py`) runs `BAAI/bge-small-en-v1.5` locally on CPU → produces a `384`-float unit vector per chunk.
   - **Sparse pass**: `FastEmbedSparse` (`Qdrant/bm25`) tokenizes, stems, removes stopwords, and produces `{token_id: term_frequency}` sparse vectors (Qdrant applies IDF weighting at search time).
3. Qdrant persists each chunk as a point on disk in `data/storage/qdrant`:
   ```json
   {
     "id": "a7f3c9d2-...",
     "vector": {
       "": [0.014, -0.052, "... (384 floats)"],
       "langchain-sparse": {"indices": [1042, 8821, "..."], "values": [1.0, 2.0, "..."]}
     },
     "payload": {
       "page_content": "3. PFE Supervision, Submission Dossier & Defense Jury ...",
       "metadata": {
         "source": "ensab_internships_and_pfe_guide.pdf",
         "file_type": "pdf",
         "page": 1,
         "total_pages": 2,
         "section": "PFE Supervision, Submission Dossier & Defense Jury",
         "chunk_index": 2
       }
     }
   }
   ```

---

The store removes obsolete IDs after insertion succeeds. The upload then renames the staged file into place. If either operation raises, the store attempts to restore the previous points. This snapshot lives in memory and cannot survive a crash.

## Walkthrough 3: Step-by-Step Live Chat Request (Multi-Turn + Streaming)

Example of a 2-turn conversation in the browser:
- **Turn 1**: `"What is the minimum PFE duration and June 2027 report deadline?"`
- **Turn 2**: `"What documents must I include in the dossier for it?"`

### Hop 1 — Browser Sends Streaming Request (`app/static/app.js`, `sendQuestion`)
1. Appends the user bubble (`appendUserMessage`) and creates an empty assistant bubble with an initial trace pill (`Starting LangGraph...`).
2. Sends an HTTP `POST` to `/api/v1/chat/stream`:
   ```json
   {
     "message": "What is the minimum PFE duration and June 2027 report deadline?",
     "thread_id": null,
     "source_filter": null
   }
   ```
3. Opens a `ReadableStream` via `res.body.getReader()` and parses incoming `event: <name>\ndata: <json>\n\n` SSE blocks as they arrive.

### Hop 2 — Prepare a turn

FastAPI chooses a thread ID and calls `new_turn(message, source_filter)`. This clears previous evidence, retries and failure flags. The browser receives the ID in a `meta` event and reuses it for follow-ups.

### Hop 3 — Checkpointer Loads Conversation History
- LangGraph queries `data/storage/checkpoints.sqlite` for `thread_id`:
  - **Turn 1**: No prior checkpoint → `state["messages"]` has length `1` (`[HumanMessage(Turn 1)]`).
  - **Turn 2**: Loads `[HumanMessage(Turn 1), AIMessage(Turn 1)]` and appends `HumanMessage(Turn 2)` via `add_messages` → length `3`.

### Hop 4 — Node 1: `contextualize_query` (`app/graph/nodes.py`)
- FastAPI detects `on_chain_start` for `contextualize_query` and emits:
  ```text
  event: status
  data: {"node": "contextualize_query", "label": "Analyzing question & chat context..."}
  ```
- **On Turn 1 (`prior_messages` is empty)**:
  - Takes the **fast path** (zero LLM calls!): returns `{"standalone_query": "What is the minimum PFE duration and June 2027 report deadline?", "steps": ["contextualize_query"]}`.
- **On Turn 2 (`prior_messages` has Turn 1 Q&A)**:
  - Formats up to the last 6 messages (`Student: ... / Assistant: ...`) + `CONTEXTUALIZE_SYSTEM_PROMPT` and calls `gemini-3.5-flash-lite`.
  - Resolves `"it"` → returns `standalone_query = "What documents must be included in the ENSA Berrechid PFE final submission dossier?"`.

### Hop 5 — Node 2: `retrieve` (`app/graph/nodes.py` → `app/retrieval/store.py`)
- FastAPI emits `event: status` (`"Searching university docs (Hybrid Dense + BM25)..."`).
- Calls `store.hybrid_search(standalone_query, k=6, source_filter=...)`:
  1. Embeds `standalone_query` into a 384-dim dense query vector AND a sparse BM25 query vector.
  2. Runs two parallel rankings inside Qdrant:
     - **Dense ranking**: cosine similarity against all 31 chunks (matches semantic meaning like *"duration"* ↔ *"16 weeks"*).
     - **Sparse BM25 ranking**: exact lexical match weighted by IDF (heavily boosts exact tokens like `"PFE"`, `"June"`, `"2027"`, `"dossier"`).
  3. Qdrant fuses both rankings using **Reciprocal Rank Fusion (RRF)**:
     $$\text{RRF}(d) = \frac{1}{k + \text{rank}_{\text{dense}}(d)} + \frac{1}{k + \text{rank}_{\text{bm25}}(d)}$$
  4. Returns the top `6` `Document` objects with `metadata["retrieval_score"]` attached.
- Updates `state["retrieved_docs"]` with these 6 chunks.

### Hop 6 — Grade the evidence

Imagine the first search finds the internship duration but misses the submission deadline. The structured grader might return the following result.

```json
{"relevant_indices": [0], "missing": "June 2027 PFE report deposit deadline", "reasoning": "The guide gives the minimum duration only."}
```

The graph keeps passage zero, searches for the deadline and grades the combined evidence against the original resolved question. It deduplicates repeated passages. If evidence remains incomplete after the configured retries, the prompt asks the model to explain what is missing.

### Hop 7 — Generate and inspect references

Suppose the grader selects the guide and the calendar. The generator sees them as passages 1 and 2. A possible answer is “The sample guide requires at least four months [1]. The sample calendar gives June 15, 2027 as the report deadline [2].”

The application checks that the references exist. Selecting a number expands the full passage. The document link opens the current file, with a page fragment for PDFs. If the model cites [99], generation retries once. A second invalid answer becomes a visible failure without citations.

### Hop 8 — Finish the stream

The browser displays incremental text as a draft when available. A retry clears that draft. A single `token` replaces it with the final answer, and `done` supplies citations and steps. A dropped connection cannot silently leave a partial answer looking complete.

SQLite checkpoints preserve the conversation for the next turn. The contextualizer can resolve “it” using recent messages. The generator gets the resolved question and current evidence so that old citation numbers do not carry over.

## Walkthrough 4 — When no passage helps

For an undocumented fee, the grader can select no passages. If budget remains, the graph rephrases the query and searches again. If nothing relevant turns up, the graph returns a refusal without citations. A malformed grade follows a separate path. It gets one parsing retry and then an explicit assessment failure.

See [evaluation](EVALUATION.md) for how to compare these paths with simpler alternatives.
