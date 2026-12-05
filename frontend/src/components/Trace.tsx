const STEP_LABELS: Record<string, string> = {
  contextualize_query: "contextualize",
  retrieve: "retrieve",
  grade_documents: "grade",
  rewrite_query: "rewrite",
  generate: "generate",
  refuse: "refuse",
};

/** The LangGraph path this answer took, e.g. contextualize → retrieve → grade → generate. */
export function Trace({ steps, activeLabel }: { steps: string[]; activeLabel: string | null }) {
  // While streaming, the latest step is the one in progress; show its label instead.
  const done = activeLabel ? steps.slice(0, -1) : steps;
  if (!done.length && !activeLabel) return null;

  return (
    <ol className="trace" aria-label="Workflow steps">
      {done.map((step, i) => (
        <li key={`${step}-${i}`} className={`trace-step trace-${step}`}>
          {STEP_LABELS[step] ?? step}
        </li>
      ))}
      {activeLabel && (
        <li className="trace-step trace-active" aria-live="polite">
          <span className="pulse" aria-hidden="true" />
          {activeLabel}
        </li>
      )}
    </ol>
  );
}
