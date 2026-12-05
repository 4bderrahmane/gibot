import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import type { DocumentListResponse, Health } from "../types";

export type HealthState =
  | { kind: "loading" }
  | { kind: "ok"; data: Health }
  | { kind: "error"; message: string };

/**
 * Health + document list, with a refresh function shared by every action that changes the index.
 * While the LLM key is missing we poll health, so the banner clears on its own once `.env` is edited
 * (the backend re-reads `.env` when asked).
 */
export function useBackend() {
  const [health, setHealth] = useState<HealthState>({ kind: "loading" });
  const [docs, setDocs] = useState<DocumentListResponse | null>(null);
  const [docsError, setDocsError] = useState<string | null>(null);

  const refreshHealth = useCallback(async () => {
    try {
      setHealth({ kind: "ok", data: await api.health() });
    } catch (err) {
      setHealth({ kind: "error", message: err instanceof Error ? err.message : String(err) });
    }
  }, []);

  const refreshDocs = useCallback(async () => {
    try {
      setDocs(await api.documents());
      setDocsError(null);
    } catch (err) {
      setDocsError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  const refresh = useCallback(async () => {
    await Promise.all([refreshHealth(), refreshDocs()]);
  }, [refreshHealth, refreshDocs]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const needsPolling = health.kind === "error" || (health.kind === "ok" && !health.data.llm_configured);
  useEffect(() => {
    if (!needsPolling) return;
    const id = window.setInterval(() => void refreshHealth(), 10_000);
    return () => window.clearInterval(id);
  }, [needsPolling, refreshHealth]);

  return { health, docs, docsError, refresh };
}
