# Step-by-Step Execution Walkthrough (Code-Level Trace)

Whereas [ARCHITECTURE.md](ARCHITECTURE.md) explains the high-level components and technology choices, this guide traces **exactly what happens step by step inside the code**—with exact function names, line numbers, Python objects, Qdrant payloads, prompts, and HTTP/SSE frames.

---

## Walkthrough 1: What Happens When You Start the Server (`uvicorn app.main:app`)

1. **App Construction — `create_app()` (`app/main.py:30`)**
   - Loads typed environment variables from `.env` via `Settings()` (`app/core/config.py:13`).
   - Registers CORS middleware, mounts `/api/v1/*` routes (`app/api/routes.py`), mounts static files at `/static`, and serves `app/static/index.html` at `GET /`.
2. **Startup Lifespan — `lifespan()` (`app/main.py:54`)**
   - Instantiates `HybridVectorStore(active_settings)` (`app/retrieval/store.py:26`):
     - Loads local CPU ONNX embedding model `BAAI/bge-small-en-v1.5` (`LocalFastEmbedEmbeddings`) and sparse BM25 model `Qdrant/bm25` (`FastEmbedSparse`).
     - Opens the embedded local Qdrant folder `data/storage/qdrant` (`QdrantClient(path=...)`).
     - Calls `_ensure_collection()` (`app/retrieval/store.py:60`): if collection `university_docs` does not exist, probes vector dimension (`384`) and creates a dual-vector collection (384-dim dense Cosine + sparse `langchain-sparse` with IDF weighting).
   - **Auto-seed check (`app/main.py:60`)**: If `store.count_chunks() == 0` and `data/raw/` has files, automatically runs `pipeline.ingest_directory()`.
   - **Checkpointer & Graph compilation (`app/main.py:93`)**:
     - Opens an async SQLite connection (`AsyncSqliteSaver.from_conn_string("data/storage/checkpoints.sqlite")`).
     - Calls `build_rag_graph(...)` (`app/graph/workflow.py:19`), compiling the 6-node `StateGraph(RAGState)` with the SQLite checkpointer attached.
   - Stores `settings`, `live_settings`, `store`, `pipeline`, and `graph` on `app.state`.
3. **Browser Initial Load (`app/static/app.js:440`)**
   - Immediately fires `GET /api/v1/health` (populates the green model status badge and checks `llm_configured`) and `GET /api/v1/documents` (populates the sidebar document list and filter dropdown).

---

## Walkthrough 2: Step-by-Step Ingestion of One PDF File

Trace of uploading `ensab_internships_and_pfe_guide.pdf` (either via `scripts/ingest.py` or drag-and-drop in the Web UI):

### Step 1 — Receive & Validate File (`app/api/routes.py:236`, `ingest_document`)
- `_sanitize_filename()` strips any directory path (`Path(filename).name`) and rejects hidden filenames or slashes to prevent path traversal.
- Checks extension against `SUPPORTED_EXTENSIONS` (`{".pdf", ".md", ".markdown", ".txt"}`) and enforces `<= 20 MB`.
- Writes raw bytes to `data/raw/ensab_internships_and_pfe_guide.pdf` and calls `pipeline.ingest_file(target_path)` (`app/ingestion/pipeline.py:23`).

### Step 2 — Page-by-Page Text Extraction (`app/ingestion/loader.py:25`, `load_pdf`)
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
  *(For `.md` files, `load_markdown()` at `app/ingestion/loader.py:52` instead splits on `## ` headings so each FAQ section gets its own `section` metadata.)*

### Step 3 — Section-Aware Chunking & Deterministic IDs (`app/ingestion/splitter.py:22`, `split_documents`)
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

### Step 4 — Atomic Dual-Vector Upsert into Qdrant (`app/retrieval/store.py:98`, `upsert_source_chunks`)
1. Calls `delete_by_source("ensab_internships_and_pfe_guide.pdf")` (`app/retrieval/store.py:150`) to remove any older chunks of the same file (ensuring updates never leave stale duplicate chunks).
2. Calls `self.vector_store.add_documents(documents=chunks, ids=ids)`:
   - **Dense pass**: `LocalFastEmbedEmbeddings.embed_documents()` (`app/core/llm.py:29`) runs `BAAI/bge-small-en-v1.5` locally on CPU → produces a `384`-float unit vector per chunk.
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

## Walkthrough 3: Step-by-Step Live Chat Request (Multi-Turn + Streaming)

Trace of a real 2-turn conversation in the browser:
- **Turn 1**: `"What is the minimum PFE duration and June 2027 report deadline?"`
- **Turn 2**: `"What documents must I include in the dossier for it?"`

### Hop 1 — Browser Sends Streaming Request (`app/static/app.js:272`, `sendQuestion`)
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

### Hop 2 — FastAPI Prepares Per-Turn State (`app/api/routes.py:145`, `chat_stream`)
1. Generates a UUID `thread_id` (on Turn 2, reuses the `thread_id` sent back by the browser).
2. Calls `_build_turn_input(payload)` (`app/api/routes.py:45`):
   ```python
   {
       "messages": [HumanMessage(content="What is the minimum PFE duration and June 2027 report deadline?")],
       "source_filter": None,
       "standalone_query": "",
       "retrieved_docs": [],
       "relevant_docs": [],
       "rewrite_count": 0,
       "refused": False,
       "citations": [],
       "steps": [],
   }
   ```
   > **Why reset per-turn fields explicitly?** Because `AsyncSqliteSaver` persists the entire `RAGState` dictionary across turns. Resetting `rewrite_count`, `refused`, `steps`, and `citations` guarantees Turn 2 starts clean while `messages` accumulates via LangGraph's `add_messages` reducer.
3. Immediately yields the first SSE frame:
   ```text
   event: meta
   data: {"thread_id": "9c2e1b4a-..."}
   ```
4. Begins consuming `async for event in graph.astream_events(turn_input, config={"configurable": {"thread_id": thread_id}}, version="v2")`.

### Hop 3 — Checkpointer Loads Conversation History
- LangGraph queries `data/storage/checkpoints.sqlite` for `thread_id`:
  - **Turn 1**: No prior checkpoint → `state["messages"]` has length `1` (`[HumanMessage(Turn 1)]`).
  - **Turn 2**: Loads `[HumanMessage(Turn 1), AIMessage(Turn 1)]` and appends `HumanMessage(Turn 2)` via `add_messages` → length `3`.

### Hop 4 — Node 1: `contextualize_query` (`app/graph/nodes.py:108`)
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

### Hop 5 — Node 2: `retrieve` (`app/graph/nodes.py:151` → `app/retrieval/store.py:112`)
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

### Hop 6 — Node 3: `grade_documents` (`app/graph/nodes.py:167`)
- FastAPI emits `event: status` (`"Evaluating passage relevance..."`).
- Formats all 6 retrieved chunks as `[0]`..`[5]` along with the **Original User Question** (and rewritten search query if different).
- Wraps Gemini with Pydantic structured output:
  ```python
  structured_grader = llm.with_structured_output(BatchGradeResult)
  grade_result = await structured_grader.ainvoke(prompt_messages, config=config)
  ```
- In **one single LLM call**, Gemini inspects all 6 chunks and returns a validated Pydantic object:
  ```python
  BatchGradeResult(
      relevant_indices=[0, 2],
      reasoning="Passage 0 provides the June 15, 2027 PFE report deadline and Passage 2 specifies the 4-month (16-week) minimum PFE duration."
  )
  ```
- Filters `retrieved_docs` down to just those 2 chunks (`relevant_docs = [retrieved[0], retrieved[2]]`) and calls `build_citations(relevant_docs)` (`app/graph/nodes.py:48`) to assign 1-based indices `[1]`, `[2]` with source filename, page number, section, and a 260-char excerpt.

### Hop 7 — Conditional Edge: `route_after_grading` (`app/graph/nodes.py:290`)
```python
if state.get("relevant_docs"):
    return "generate"
if state.get("rewrite_count", 0) < self.settings.max_query_rewrites:
    return "rewrite_query"
return "refuse"
```
Since `relevant_docs` has 2 chunks, LangGraph routes directly to **`generate`**.

### Hop 8 — Node 4: `generate` + Live Token Streaming (`app/graph/nodes.py:251` & `app/api/routes.py:174`)
- FastAPI emits `event: status` (`"Synthesizing cited answer..."`).
- `format_context(relevant_docs)` builds the grounded context block:
  ```text
  [1] Source: ensab_academic_calendar_2026_2027.pdf | Page: 1 | Section: Spring Semester 2027 ...
  Fifth-year PFE final reports must be deposited with the Internship Office (ensa.stages@uhp.ac.ma) no later than June 15, 2027...

  ---

  [2] Source: ensab_internships_and_pfe_guide.pdf | Page: 1 | Section: Mandatory Internship Progression ...
  End-of-Studies Project (PFE, Year 5 / Semester 10): Mandatory full-time capstone project lasting a minimum of 4 months (16 weeks)...
  ```
- Injects that context into `GENERATE_SYSTEM_PROMPT`, appends up to 4 recent chat messages for conversational continuity + the current `HumanMessage`, and calls:
  ```python
  response = await llm.ainvoke(prompt_messages, config=config)
  ```
- **How live token streaming works**: Because `config` passes LangGraph's async callback manager into `ChatGoogleGenerativeAI`, every chunk streamed back from Gemini fires an `on_chat_model_stream` event with `metadata["langgraph_node"] == "generate"`.
  - `chat_stream()` ignores token events from earlier nodes (`contextualize_query`, `grade_documents`, `rewrite_query`) and streams ONLY `generate` tokens as:
    ```text
    event: token
    data: {"content": "The minimum PFE duration is **4 months (16 weeks)** [2]..."}
    ```
  - In the browser (`app/static/app.js:318`), each `token` event appends text to `accumulated`, converts Markdown + `[1]`/`[2]` into styled `<span class="cite-chip">[2]</span>` chips via `renderMarkdown()`, and auto-scrolls the chat feed.

### Hop 9 — Save Checkpoint & Finalize UI (`app/api/routes.py:183`)
1. `generate` returns `{"messages": [AIMessage(content=answer_text)], "citations": [...], "refused": False, "steps": [...]}`.
2. LangGraph writes the updated checkpoint (now including both the user question and assistant answer) to `data/storage/checkpoints.sqlite`.
3. `chat_stream()` catches `on_chain_end` (`name == "LangGraph"`) and emits:
   ```text
   event: done
   data: {
     "thread_id": "9c2e1b4a-...",
     "citations": [
       {"index": 1, "source": "ensab_academic_calendar_2026_2027.pdf", "page": 1, "section": "...", "excerpt": "..."},
       {"index": 2, "source": "ensab_internships_and_pfe_guide.pdf", "page": 1, "section": "...", "excerpt": "..."}
     ],
     "standalone_query": "...",
     "rewritten": false,
     "refused": false,
     "steps": ["contextualize_query", "retrieve", "grade_documents", "generate"]
   }
   ```
4. The browser finalizes the trace pills and expands the **Sources (2 verified passages)** citation cards under the answer (`renderCitations` in `app/static/app.js:250`).

---

## Walkthrough 4: Step-by-Step Self-Correction & Safe Refusal Loop

What happens when the first retrieval does **not** contain relevant evidence?

### Case A — Out-of-Scope Question (Refusal Path)
User asks: `"What are the MCAT admission requirements for ENSA Berrechid Medical School?"`

1. `contextualize_query` → `standalone_query = "What are the MCAT admission requirements for ENSA Berrechid Medical School?"`
2. `retrieve` → Qdrant returns 6 engineering admissions/programs chunks (closest available vectors, even though none mention Medical School or MCAT).
3. `grade_documents` → Gemini checks all 6 chunks against the user question and returns `BatchGradeResult(relevant_indices=[], reasoning="Documents describe an engineering school, not a medical school or MCAT.")`.
4. `route_after_grading` → `relevant_docs` is empty AND `rewrite_count (0) < max_query_rewrites (1)` → routes to **`rewrite_query`** (UI displays an amber `rewrite_query` pill).
5. `rewrite_query` (`app/graph/nodes.py:229`) → increments `rewrite_count = 1` and preserves the core topic (does **not** drift to generic engineering admissions) → loops edge back to **`retrieve`**.
6. `retrieve` → `grade_documents` → again evaluates against the original question and returns `relevant_indices=[]`.
7. `route_after_grading` → `relevant_docs` is empty AND `rewrite_count (1) >= max_query_rewrites (1)` → routes to **`refuse`**.
8. `refuse` (`app/graph/nodes.py:279`) → returns the deterministic `REFUSAL_MESSAGE` (`refused=True`, `citations=[]`, zero generation LLM call!).
9. Because no streaming LLM tokens fired, `chat_stream()` (`app/api/routes.py:189`) sees `emitted_tokens == False`, extracts the refusal `AIMessage` from `final_output`, sends it as a single `event: token` + `event: done`, and the UI highlights the red `refuse` trace badge.

### Case B — Vague In-Scope Question (Recovery Path)
User asks: `"how do I redo a failed module?"`
- Attempt 1: If `grade_documents` returns `[]` → `rewrite_query` expands `"redo a failed module"` to `"Rattrapage resit session module validation rules ENSA Berrechid"` (`rewrite_count = 1`) → loops back to `retrieve` → Qdrant hybrid search hits `ensab_academic_regulations.pdf` → `grade_documents` selects the Rattrapage chunk → `route_after_grading` routes to **`generate`** → streams the cited answer!
