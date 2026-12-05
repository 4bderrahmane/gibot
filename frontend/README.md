# Frontend (React + TypeScript)

The web UI for the assistant, built with Vite, React 19 and TypeScript, styled with the
sabti.dev light theme (warm paper background, Caudex titles, Bricolage Grotesque body text,
Recursive casual mono accents, Caveat handwritten notes). Fonts are bundled locally, so the UI
works offline.

## How it is served

`npm run build` writes the production bundle into `../app/static/`, which FastAPI already serves
(`GET /` returns `index.html`, `/static/*` serves the hashed assets). The built files are committed,
so running the backend alone (`uv run uvicorn app.main:app --reload`) shows the UI without Node.

## Develop

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173, proxies /api and /docs to the backend on :8000
```

Start the backend first (`uv run uvicorn app.main:app --reload` from the repo root).

After changing anything in `src/`, rebuild so FastAPI serves the new version:

```bash
npm run build      # type-checks, then writes ../app/static/
```

## Structure

```text
src/
├── api.ts                 # typed REST client + SSE parser for /api/v1/chat/stream
├── types.ts               # mirrors app/schemas/api.py
├── hooks/
│   ├── useBackend.ts      # health + document list (polls health until the API key is set)
│   └── useChat.ts         # streaming chat state, thread id, abort on "New chat"
├── components/
│   ├── Sidebar.tsx        # status, documents (click to scope search), upload, re-index
│   ├── ChatFeed.tsx       # message list with stick-to-bottom scrolling
│   ├── Message.tsx        # answer, workflow trace, citation chips → sources
│   ├── Markdown.tsx       # small XSS-safe Markdown renderer (React nodes, no innerHTML)
│   ├── Citations.tsx      # numbered source passages
│   ├── Trace.tsx          # LangGraph path: contextualize → retrieve → grade → generate
│   ├── Composer.tsx       # auto-growing input, Enter to send
│   ├── Welcome.tsx        # landing screen with suggested questions
│   └── GraphDialog.tsx    # "How it works" dialog + Mermaid source
├── fonts.css              # Latin-only Recursive font face
└── styles.css             # theme tokens and layout
```
