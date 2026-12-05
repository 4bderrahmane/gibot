const SUGGESTIONS = [
  {
    tag: "Programs & tracks",
    prompt:
      "What engineering tracks (filieres) are offered at ENSA Berrechid, and how do students get admitted?",
  },
  {
    tag: "Internships & PFE",
    prompt:
      "What are the PFE internship duration requirements, submission dossier items, and contact email?",
  },
  {
    tag: "Grading & rattrapage",
    prompt:
      "What score out of 20 is needed to validate a module in API vs. the Engineering Cycle, and how does Rattrapage work?",
  },
  {
    tag: "Out-of-scope test",
    prompt: "What are the MCAT admission requirements for the ENSA Berrechid Medical School?",
  },
];

export function Welcome({ onPick, disabled }: { onPick: (q: string) => void; disabled: boolean }) {
  return (
    <div className="welcome">
      <div className="welcome-hero">
        <span className="note note-hi" aria-hidden="true">
          ask me
        </span>
        <h1>ENSA Berrechid Assistant</h1>
        <p className="tagline">grounded answers, cited from official school documents</p>
      </div>

      <p className="welcome-intro">
        Questions are matched against the indexed documents with hybrid search, the passages are
        checked for relevance, and the answer cites exactly where each fact comes from. If the
        documents don&apos;t cover it, the assistant says so instead of guessing.
      </p>

      <section className="suggestions">
        <h2>Try asking</h2>
        <ul>
          {SUGGESTIONS.map((s) => (
            <li key={s.tag}>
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
