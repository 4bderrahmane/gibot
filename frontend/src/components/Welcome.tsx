import type { Suggestion } from "../collections";

export function Welcome({
  suggestions,
  onPick,
  disabled,
}: {
  suggestions: Suggestion[];
  onPick: (q: string) => void;
  disabled: boolean;
}) {
  return (
    <div className="welcome">
      <div className="welcome-hero">
        <span className="note note-hi" aria-hidden="true">
          ask me
        </span>
        <h1>ENSA Berrechid Assistant</h1>
        <p className="tagline">grounded answers, cited from school documents</p>
      </div>

      <p className="welcome-intro">
        Ask in English. Every answer cites the passages it relies on: select a numbered reference to
        read the passage behind it. If the documents don&apos;t cover a question, the assistant says
        so instead of guessing.
      </p>

      <section className="suggestions">
        <h2>Try asking</h2>
        <ul>
          {suggestions.map((s) => (
            <li key={s.prompt}>
              <button type="button" onClick={() => onPick(s.prompt)} disabled={disabled}>
                <span className="suggestion-tag">{s.tag}</span>
                <span className="suggestion-text">{s.prompt}</span>
              </button>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
