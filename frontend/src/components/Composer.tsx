import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

export function Composer({
  busy,
  sourceFilter,
  onClearFilter,
  onSend,
}: {
  busy: boolean;
  sourceFilter: string | null;
  onClearFilter: () => void;
  onSend: (q: string) => void;
}) {
  const [value, setValue] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`;
  }, [value]);

  // Return focus to the box when an answer finishes (not on first load: that would pop up
  // the keyboard on phones).
  const wasBusy = useRef(busy);
  useEffect(() => {
    if (wasBusy.current && !busy) ref.current?.focus();
    wasBusy.current = busy;
  }, [busy]);

  const submit = (e?: FormEvent) => {
    e?.preventDefault();
    const q = value.trim();
    if (!q || busy) return;
    onSend(q);
    setValue("");
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      submit();
    }
  };

  return (
    <form className="composer" onSubmit={submit}>
      {sourceFilter && (
        <div className="scope">
          <span>
            Searching only <strong>{sourceFilter}</strong>
          </span>
          <button type="button" className="link-btn" onClick={onClearFilter}>
            search all
          </button>
        </div>
      )}
      <div className="composer-box">
        <label htmlFor="question" className="sr-only">
          Ask a question in English
        </label>
        <textarea
          id="question"
          ref={ref}
          rows={1}
          value={value}
          maxLength={2000}
          placeholder="Ask in English about tracks, PFE, resits, scholarships…"
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={onKeyDown}
        />
        <button type="submit" className="btn btn-primary" disabled={busy || !value.trim()}>
          {busy ? "Answering…" : "Ask"}
        </button>
      </div>
      <p className="composer-hint">Enter to send · Shift + Enter for a new line</p>
    </form>
  );
}
