# ENSA Berrechid (UH1) UniRAG Assistant

A production-style **Corrective RAG (Retrieval-Augmented Generation)** Q&A chatbot tailored for the **National School of Applied Sciences of Berrechid (ENSA Berrechid / ENSAB — Hassan First University)**, built with **Python, LangChain, LangGraph, Qdrant Hybrid Search (Dense + BM25), Gemini API, and FastAPI**.

Designed both as a university NLP/AI project (complete with evaluation benchmarks, ablation study, and tailored ENSA Berrechid PDFs) and as hands-on practice with modern enterprise GenAI engineering patterns.

> **Documentation:**
> - [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Exact technology stack, why each tool was chosen, system diagrams, evaluation, and scaling path.
> - [docs/STEP_BY_STEP_WALKTHROUGH.md](docs/STEP_BY_STEP_WALKTHROUGH.md) — Code-level step-by-step execution trace (PDF → Qdrant points, Browser click → FastAPI SSE → LangGraph nodes → Gemini → citations, plus the rewrite/refusal loop).

---

## Why RAG Instead of Fine-Tuning a Transformer?

| Dimension | Fine-Tuned Transformer | Corrective RAG (This Project) |
| :--- | :--- | :--- |
| **Updating facts** (exam dates, tuition, policies) | Requires re-curating datasets & GPU retraining | Drop a new PDF in `data/raw/` or upload via UI (seconds) |
| **Hallucination control** | Model may fabricate plausible-sounding dates/fees | Strict grounding + passage relevance grading + safe refusal |
| **Traceability** | No built-in source attribution | Inline `[1]` citations with filename, page, and excerpt |
| **Cost & compute** | Expensive GPU training | Runs locally on CPU (FastEmbed + Qdrant) + lightweight LLM API |

---

## Architecture

### Corrective RAG LangGraph Workflow

```mermaid
flowchart TD
    START([START]) --> CTX[contextualize_query<br/>History -> standalone query]
    CTX --> RET[retrieve<br/>Qdrant Hybrid Dense + BM25 RRF]
    RET --> GRD[grade_documents<br/>Structured Pydantic batch grader]
    GRD -->|Relevant chunks found| GEN[generate<br/>Grounded answer + inline citations]
    GRD -->|None found & retries left| REW[rewrite_query<br/>Optimize search keywords]
    REW --> RET
    GRD -->|None found & exhausted| REF[refuse<br/>Safe anti-hallucination fallback]
    GEN --> END([END])
    REF --> END
```

### Tech Stack
- **Orchestration**: `LangGraph` (`StateGraph`, conditional routing, `AsyncSqliteSaver` persistent thread checkpointing)
- **LLM Abstraction**: `LangChain` (`langchain-google-genai` with `gemini-3.5-flash-lite` default; 1-line `.env` switch to OpenAI, Groq, or Ollama)
- **Retrieval**: `Qdrant` (embedded local file mode, zero Docker required) with **Hybrid Search** fusing `BAAI/bge-small-en-v1.5` (local CPU FastEmbed) + `Qdrant/bm25` sparse vectors via Reciprocal Rank Fusion (RRF)
- **API & Streaming**: `FastAPI` (lifespan management, Pydantic v2, SSE streaming emitting live LangGraph step badges + tokens)
- **Frontend**: Self-contained Web UI served directly by FastAPI (citations, drag-and-drop PDF upload, document filtering, live Mermaid workflow viewer)

---

## Quickstart

### 1. Install dependencies & configure `.env`
```bash
uv sync
cp .env.example .env
```
Open `.env` and add your free Google Gemini API key (`GOOGLE_API_KEY` from https://aistudio.google.com/apikey).

### 2. Generate sample university PDFs & index them into Qdrant
```bash
uv run python scripts/generate_sample_docs.py
uv run python scripts/ingest.py --reset
```

### 3. Run the FastAPI server & open the Web UI
```bash
uv run uvicorn app.main:app --reload
```
- **Web UI**: http://localhost:8000
- **Interactive Swagger API Docs**: http://localhost:8000/docs

---

## Swapping Fake Documents for Real Ones

Replacing or extending the ENSA Berrechid documents with official circulars or updated PDFs takes two steps:

1. Delete or move the sample files in `data/raw/` and copy your real `.pdf`, `.md`, or `.txt` files into `data/raw/`.
2. Re-index:
   ```bash
   uv run python scripts/ingest.py --reset
   ```
   *(Or upload/delete documents live directly in the sidebar of the Web UI!)*

---

## Evaluation & Tests

### Offline Retrieval Ablation (Dense-only vs. Hybrid Dense + BM25 — no API key needed)
```bash
uv run python eval/evaluate.py --mode retrieval
```

### Full End-to-End Evaluation (Corrective RAG vs. No-RAG Baseline + Out-of-Scope Refusal)
```bash
uv run python eval/evaluate.py --mode full
```

### Automated Unit & Integration Tests
```bash
uv run pytest -v
uv run ruff check .
```

---

## Project Structure & Learning Map

```text
app/
├── core/
│   ├── config.py        # pydantic-settings typed .env configuration
│   └── llm.py           # Multi-provider LLM & embedding factories
├── ingestion/
│   ├── loader.py        # PDF (pypdf), Markdown (section-aware), TXT loaders
│   ├── splitter.py      # Recursive chunking with deterministic UUID5 IDs
│   └── pipeline.py      # Idempotent per-source ingestion orchestrator
├── retrieval/
│   └── store.py         # Qdrant local/remote Hybrid Search (Dense + BM25 RRF)
├── graph/
│   ├── state.py         # Typed RAGState with LangGraph add_messages reducer
│   ├── prompts.py       # Grounded system prompts & BatchGradeResult schema
│   ├── nodes.py         # Corrective RAG nodes & conditional routing
│   └── workflow.py      # Compiled StateGraph + checkpointer
├── api/
│   └── routes.py        # REST + SSE (/chat/stream) + document upload/delete
├── static/              # Web UI (HTML/CSS/JS)
└── main.py              # FastAPI app factory & async lifespan
scripts/
├── generate_sample_docs.py
└── ingest.py
eval/
├── dataset.json         # 20 golden Q&A pairs (single-doc, multi-doc, out-of-scope)
└── evaluate.py          # Retrieval ablation + LLM-as-a-judge benchmark
tests/                   # Pytest suite with mocked LLM & in-memory Qdrant
```
