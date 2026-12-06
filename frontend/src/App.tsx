import { useEffect, useState } from "react";
import { collectionFor } from "./collections";
import { ChatFeed } from "./components/ChatFeed";
import { Composer } from "./components/Composer";
import { GraphDialog } from "./components/GraphDialog";
import { Sidebar } from "./components/Sidebar";
import { useBackend } from "./hooks/useBackend";
import { useChat } from "./hooks/useChat";

export function App() {
  const { health, docs, docsError, refresh } = useBackend();
  const { messages, threadId, busy, send, reset } = useChat();
  const [sourceFilter, setSourceFilter] = useState<string | null>(null);
  const [graphOpen, setGraphOpen] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);

  // Close the mobile drawer with Escape.
  useEffect(() => {
    if (!drawerOpen) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setDrawerOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [drawerOpen]);

  const ask = (q: string) => void send(q, sourceFilter);
  const keyMissing = health.kind === "ok" && !health.data.llm_configured;
  const provider = health.kind === "ok" ? health.data.llm_provider : null;
  const collection = collectionFor(health.kind === "ok" ? health.data.app_name : undefined);

  return (
    <div className="app">
      <a className="skip" href="#question">
        Skip to question
      </a>

      <header className="band">
        <div className="band-inner">
          <button
            type="button"
            className="band-menu"
            onClick={() => setDrawerOpen((v) => !v)}
            aria-expanded={drawerOpen}
            aria-controls="sidebar"
          >
            Documents
          </button>
          <a className="brand" href="/" onClick={(e) => (e.preventDefault(), reset())}>
            <span className="brand-name">ENSA Berrechid</span>
            <span className="brand-sub">Assistant</span>
          </a>
          <nav className="band-nav" aria-label="Main">
            {threadId && (
              <span className="thread" title={threadId}>
                thread {threadId.slice(0, 8)}
              </span>
            )}
            <button type="button" onClick={() => setGraphOpen(true)}>
              How it works
            </button>
            <a href="/docs" target="_blank" rel="noopener noreferrer">
              API ↗
            </a>
            <button type="button" className="band-cta" onClick={reset} disabled={messages.length === 0}>
              New chat
            </button>
          </nav>
        </div>
      </header>

      {health.kind === "ok" && <p className="collection-note">{collection.notice}</p>}

      <div className="layout">
        <aside id="sidebar" className={`sidebar${drawerOpen ? " sidebar-open" : ""}`}>
          <Sidebar
            health={health}
            docs={docs}
            docsError={docsError}
            sourceFilter={sourceFilter}
            onFilter={(s) => {
              setSourceFilter(s);
              setDrawerOpen(false);
            }}
            onChanged={refresh}
            onShowGraph={() => setGraphOpen(true)}
          />
        </aside>
        {drawerOpen && <div className="scrim" onClick={() => setDrawerOpen(false)} aria-hidden="true" />}

        <main className="chat">
          {keyMissing && (
            <div className="notice" role="status">
              <strong>Chat model credentials are missing.</strong>{" "}
              {provider === "google" || !provider ? (
                <>
                  Add <code>GOOGLE_API_KEY</code> to <code>.env</code> (free at
                  aistudio.google.com/apikey).
                </>
              ) : (
                <>
                  Add the <code>{provider.toUpperCase()}_API_KEY</code> to <code>.env</code>.
                </>
              )}{" "}
              Search and document upload already work; answers start as soon as the key is in place.
            </div>
          )}
          <ChatFeed
            messages={messages}
            busy={busy}
            suggestions={collection.suggestions}
            onPick={ask}
          />
          <Composer
            busy={busy}
            sourceFilter={sourceFilter}
            onClearFilter={() => setSourceFilter(null)}
            onSend={ask}
          />
        </main>
      </div>

      <GraphDialog open={graphOpen} onClose={() => setGraphOpen(false)} />
    </div>
  );
}
