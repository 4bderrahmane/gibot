import type { Citation } from "../types";

export function citationAnchor(messageId: string, index: number) {
  return `cite-${messageId}-${index}`;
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
        Sources <span className="sources-count">{citations.length} passages</span>
      </summary>
      <ol className="source-list">
        {citations.map((c) => (
          <li
            key={c.index}
            id={citationAnchor(messageId, c.index)}
            className={`source${active === c.index ? " source-active" : ""}`}
          >
            <span className="source-num">{c.index}</span>
            <div className="source-body">
              <div className="source-head">
                <span className="source-file">{c.source}</span>
                {c.page != null && <span className="source-meta">p. {c.page}</span>}
                {c.section && <span className="source-meta">{c.section}</span>}
              </div>
              <p className="source-excerpt">{c.excerpt}</p>
            </div>
          </li>
        ))}
      </ol>
    </details>
  );
}
