import { Fragment, type ReactNode } from "react";

/**
 * Minimal, XSS-safe Markdown renderer for LLM answers: paragraphs, bullet and numbered
 * lists, headings, `code`, **bold**, *italic*, and clickable [n] citation markers.
 * Everything is rendered as React nodes, never as raw HTML.
 */

const INLINE = /(`[^`]+`|\*\*[^*]+\*\*|\*[^*\s][^*]*\*|\[\d+\])/g;

function renderInline(text: string, onCite?: (n: number) => void): ReactNode[] {
  return text.split(INLINE).map((part, i) => {
    if (!part) return null;
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return <code key={i}>{part.slice(1, -1)}</code>;
    }
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("*") && part.endsWith("*") && part.length > 2) {
      return <em key={i}>{part.slice(1, -1)}</em>;
    }
    const cite = /^\[(\d+)\]$/.exec(part);
    if (cite) {
      const n = Number(cite[1]);
      return (
        <button
          key={i}
          type="button"
          className="cite-chip"
          onClick={() => onCite?.(n)}
          aria-label={`Show source ${n}`}
        >
          {n}
        </button>
      );
    }
    return <Fragment key={i}>{part}</Fragment>;
  });
}

type Block =
  | { kind: "p"; text: string }
  | { kind: "h"; text: string }
  | { kind: "ul" | "ol"; items: string[] };

function parseBlocks(raw: string): Block[] {
  const blocks: Block[] = [];
  let paragraph: string[] = [];

  const flushParagraph = () => {
    if (paragraph.length) blocks.push({ kind: "p", text: paragraph.join(" ") });
    paragraph = [];
  };

  for (const line of raw.split("\n")) {
    const trimmed = line.trim();
    const bullet = /^[-*•]\s+(.*)$/.exec(trimmed);
    const numbered = /^\d+[.)]\s+(.*)$/.exec(trimmed);
    const heading = /^#{1,6}\s+(.*)$/.exec(trimmed);

    if (bullet || numbered) {
      flushParagraph();
      const kind = bullet ? "ul" : "ol";
      const item = (bullet ?? numbered)![1];
      const last = blocks[blocks.length - 1];
      if (last && last.kind === kind) last.items.push(item);
      else blocks.push({ kind, items: [item] });
    } else if (heading) {
      flushParagraph();
      blocks.push({ kind: "h", text: heading[1] });
    } else if (!trimmed) {
      flushParagraph();
    } else {
      paragraph.push(trimmed);
    }
  }
  flushParagraph();
  return blocks;
}

export function Markdown({ text, onCite }: { text: string; onCite?: (n: number) => void }) {
  return (
    <>
      {parseBlocks(text).map((block, i) => {
        switch (block.kind) {
          case "h":
            return (
              <p key={i} className="md-heading">
                {renderInline(block.text, onCite)}
              </p>
            );
          case "ul":
          case "ol": {
            const List = block.kind;
            return (
              <List key={i}>
                {block.items.map((item, j) => (
                  <li key={j}>{renderInline(item, onCite)}</li>
                ))}
              </List>
            );
          }
          default:
            return <p key={i}>{renderInline(block.text, onCite)}</p>;
        }
      })}
    </>
  );
}
