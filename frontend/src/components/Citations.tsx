import { useEffect, useState } from "react";
import type { Citation } from "../types";

export function citationAnchor(messageId: string, index: number) {
  return `cite-${messageId}-${index}`;
}

/** The locally indexed original, opened at the cited page for PDFs. */
function localCopyUrl(c: Citation) {
  const pdf = c.source.toLowerCase().endsWith(".pdf");
  const page = pdf && c.page ? `#page=${c.page}` : "";
  return `/api/v1/documents/${encodeURIComponent(c.source)}/file${page}`;
}

function SourceItem({
  messageId,
  citation: c,
  active,
}: {
  messageId: string;
  citation: Citation;
  active: boolean;
}) {
  const [expanded, setExpanded] = useState(false);
  const pdf = c.source.toLowerCase().endsWith(".pdf");

  // Selecting the [n] reference in the answer opens the full passage.
  useEffect(() => {
    if (active) setExpanded(true);
  }, [active]);

  return (
    <li
      id={citationAnchor(messageId, c.index)}
      className={`source${active ? " source-active" : ""}`}
    >
      <span className="source-num">{c.index}</span>
      <div className="source-body">
        <div className="source-head">
          <span className="source-file">{c.source}</span>
          {pdf && c.page != null && <span className="source-meta">p. {c.page}</span>}
          {c.section && <span className="source-meta">{c.section}</span>}
        </div>

        <p className={`source-excerpt${expanded ? "" : " source-excerpt-clamped"}`}>{c.excerpt}</p>

        {c.ocr && (
          <p className="source-ocr">OCR transcription. Check the original for numbers and layout.</p>
        )}

        <div className="source-links">
          <button
            type="button"
            className="link-btn"
            onClick={() => setExpanded((v) => !v)}
            aria-expanded={expanded}
          >
            {expanded ? "show less" : "full passage"}
          </button>
          <a href={localCopyUrl(c)} target="_blank" rel="noopener noreferrer">
            local copy ↗
          </a>
          {c.source_url && (
            <a href={c.source_url} target="_blank" rel="noopener noreferrer">
              school website ↗
            </a>
          )}
        </div>
      </div>
    </li>
  );
}

export function Citations({
  messageId,
  citations,
  active,
}: {
  messageId: string;
  citations: Citation[];
  active: number | null;
}) {
  if (!citations.length) return null;

  return (
    <details className="sources" open>
      <summary>
        Cited passages <span className="sources-count">{citations.length}</span>
      </summary>
      <ol className="source-list">
        {citations.map((c) => (
          <SourceItem key={c.index} messageId={messageId} citation={c} active={active === c.index} />
        ))}
      </ol>
    </details>
  );
}
