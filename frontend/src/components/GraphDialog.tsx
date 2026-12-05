import { useEffect, useRef, useState } from "react";
import { api } from "../api";

const STEPS: { name: string; text: string }[] = [
  { name: "contextualize_query", text: "turns a follow-up into a standalone question using the chat history" },
  { name: "retrieve", text: "hybrid search in Qdrant: dense embeddings + BM25 keywords, fused with RRF" },
  { name: "grade_documents", text: "the model keeps only the passages that actually answer the question" },
];

const BRANCHES: { cls: string; when: string; name: string; text: string }[] = [
  { cls: "ok", when: "relevant passages found", name: "generate", text: "answers from those passages, with [n] citations" },
  { cls: "retry", when: "nothing relevant, retry left", name: "rewrite_query", text: "rephrases the search, then retrieves again" },
  { cls: "stop", when: "still nothing relevant", name: "refuse", text: "says it can't find it, instead of guessing" },
];

export function GraphDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [mermaid, setMermaid] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  useEffect(() => {
    if (!open || mermaid) return;
    api
      .mermaid()
      .then((r) => setMermaid(r.mermaid))
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)));
  }, [open, mermaid]);

  const copy = async () => {
    if (!mermaid) return;
    try {
      await navigator.clipboard.writeText(mermaid);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      setError("Clipboard is not available in this browser.");
    }
  };

  return (
    <dialog
      ref={ref}
      className="dialog"
      onClose={onClose}
      onClick={(e) => {
        if (e.target === ref.current) onClose();
      }}
      aria-labelledby="graph-title"
    >
      <div className="dialog-inner">
        <header className="dialog-head">
          <h2 id="graph-title">How an answer is made</h2>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close">
            ×
          </button>
        </header>

        <p className="muted">
          Every question runs through a LangGraph &ldquo;corrective RAG&rdquo; workflow. The badges
          above each answer show the path it took.
        </p>

        <ol className="flow">
          {STEPS.map((s) => (
            <li key={s.name}>
              <code>{s.name}</code>
              <span>{s.text}</span>
            </li>
          ))}
        </ol>
        <ul className="flow-branches">
          {BRANCHES.map((b) => (
            <li key={b.name} className={`branch branch-${b.cls}`}>
              <span className="branch-when">{b.when}</span>
              <code>{b.name}</code>
              <span>{b.text}</span>
            </li>
          ))}
        </ul>

        <div className="mermaid-head">
          <h3>Mermaid source</h3>
          <button type="button" className="link-btn" onClick={() => void copy()} disabled={!mermaid}>
            {copied ? "copied" : "copy"}
          </button>
        </div>
        <pre className="mermaid">{error ?? mermaid ?? "Loading…"}</pre>
      </div>
    </dialog>
  );
}
