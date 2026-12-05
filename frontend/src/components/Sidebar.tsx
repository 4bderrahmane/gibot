import { useEffect, useRef, useState, type DragEvent } from "react";
import { api } from "../api";
import type { HealthState } from "../hooks/useBackend";
import type { DocumentListResponse } from "../types";

type Feedback = { text: string; error: boolean } | null;

function StatusBlock({ health }: { health: HealthState }) {
  if (health.kind === "loading") {
    return (
      <div className="status">
        <span className="dot" /> Connecting…
      </div>
    );
  }
  if (health.kind === "error") {
    return (
      <div className="status">
        <div className="status-line">
          <span className="dot dot-err" /> Backend unreachable
        </div>
        <p className="status-meta">{health.message}</p>
      </div>
    );
  }
  const h = health.data;
  return (
    <div className="status">
      <div className="status-line">
        <span className={`dot ${h.llm_configured ? "dot-ok" : "dot-warn"}`} />
        {h.llm_configured ? "Ready" : "API key needed"}
      </div>
      <dl className="status-meta">
        <div>
          <dt>model</dt>
          <dd>
            {h.llm_provider} / {h.llm_model}
          </dd>
        </div>
        <div>
          <dt>embeddings</dt>
          <dd>{h.embedding_model}</dd>
        </div>
      </dl>
    </div>
  );
}

export function Sidebar({
  health,
  docs,
  docsError,
  sourceFilter,
  onFilter,
  onChanged,
  onShowGraph,
}: {
  health: HealthState;
  docs: DocumentListResponse | null;
  docsError: string | null;
  sourceFilter: string | null;
  onFilter: (source: string | null) => void;
  onChanged: () => Promise<void>;
  onShowGraph: () => void;
}) {
  const [feedback, setFeedback] = useState<Feedback>(null);
  const [uploading, setUploading] = useState(false);
  const [reindexing, setReindexing] = useState(false);
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => () => window.clearTimeout(timer.current), []);

  const flash = (text: string, error = false) => {
    setFeedback({ text, error });
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setFeedback(null), 6000);
  };

  const upload = async (file: File | undefined) => {
    if (!file || uploading) return;
    setUploading(true);
    setFeedback({ text: `Indexing ${file.name}…`, error: false });
    try {
      const res = await api.ingest(file);
      flash(res.message);
      await onChanged();
    } catch (err) {
      flash(err instanceof Error ? err.message : String(err), true);
    } finally {
      setUploading(false);
    }
  };

  const remove = async (source: string) => {
    if (!window.confirm(`Remove "${source}" from the index? This also deletes the file from data/raw/.`)) {
      return;
    }
    try {
      const res = await api.deleteDocument(source);
      if (sourceFilter === source) onFilter(null);
      flash(res.message);
      await onChanged();
    } catch (err) {
      flash(err instanceof Error ? err.message : String(err), true);
    }
  };

  const reindex = async () => {
    setReindexing(true);
    try {
      const res = await api.reindex();
      flash(`Re-indexed ${res.reindexed_files} files (${res.total_chunks} chunks).`);
      await onChanged();
    } catch (err) {
      flash(err instanceof Error ? err.message : String(err), true);
    } finally {
      setReindexing(false);
    }
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    void upload(e.dataTransfer.files?.[0]);
  };

  const documents = docs?.documents ?? [];

  return (
    <div className="sidebar-inner">
      <StatusBlock health={health} />

      <section className="side-section">
        <h2>
          Documents
          {docs && <span className="count">{docs.total_chunks} chunks</span>}
        </h2>

        {docsError && <p className="feedback feedback-error">{docsError}</p>}

        {docs && documents.length === 0 && (
          <p className="muted small">No documents indexed yet. Upload one below.</p>
        )}

        <ul className="doc-list">
          {documents.map((d) => {
            const selected = sourceFilter === d.source;
            return (
              <li key={d.source} className={selected ? "doc doc-selected" : "doc"}>
                <button
                  type="button"
                  className="doc-main"
                  onClick={() => onFilter(selected ? null : d.source)}
                  aria-pressed={selected}
                  title={selected ? "Search all documents" : "Search only this document"}
                >
                  <span className="doc-name">{d.source}</span>
                  <span className="doc-meta">
                    {d.file_type.toUpperCase()} · {d.chunk_count} chunks
                    {d.pages ? ` · ${d.pages} p.` : ""}
                  </span>
                </button>
                <button
                  type="button"
                  className="doc-del"
                  onClick={() => void remove(d.source)}
                  aria-label={`Remove ${d.source}`}
                  title="Remove document"
                >
                  ×
                </button>
              </li>
            );
          })}
        </ul>
        {documents.length > 0 && (
          <p className="muted small">Click a document to search only inside it.</p>
        )}
      </section>

      <section className="side-section">
        <h2>Add a document</h2>
        <label
          className={`dropzone${dragging ? " dropzone-over" : ""}${uploading ? " dropzone-busy" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
        >
          <input
            ref={inputRef}
            type="file"
            accept=".pdf,.md,.markdown,.txt"
            className="sr-only"
            disabled={uploading}
            onChange={(e) => {
              void upload(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
          <span className="dropzone-title">{uploading ? "Indexing…" : "Drop a file or browse"}</span>
          <span className="dropzone-hint">PDF, Markdown or plain text · up to 20 MB</span>
        </label>
        {feedback && (
          <p className={`feedback${feedback.error ? " feedback-error" : ""}`} role="status">
            {feedback.text}
          </p>
        )}
      </section>

      <div className="side-actions">
        <button type="button" className="link-btn" onClick={onShowGraph}>
          How it works
        </button>
        <button type="button" className="link-btn" onClick={() => void reindex()} disabled={reindexing}>
          {reindexing ? "Re-indexing…" : "Re-index data/raw"}
        </button>
      </div>
    </div>
  );
}
