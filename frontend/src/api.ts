import type {
  ChatRequest,
  DocumentListResponse,
  Health,
  IngestResponse,
  ReindexResponse,
  StreamEvent,
} from "./types";

const BASE = "/api/v1";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** FastAPI returns `detail` as a string, or as a list of validation errors (422). */
function describeDetail(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail
        .map((d) => (d && typeof d === "object" && "msg" in d ? String(d.msg) : JSON.stringify(d)))
        .join("; ");
    }
  }
  return fallback;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(BASE + path, init);
  const body: unknown = await res.json().catch(() => null);
  if (!res.ok) {
    throw new ApiError(describeDetail(body, res.statusText || `HTTP ${res.status}`), res.status);
  }
  return body as T;
}

export const api = {
  health: () => request<Health>("/health"),
  documents: () => request<DocumentListResponse>("/documents"),
  mermaid: () => request<{ mermaid: string }>("/graph/mermaid"),
  reindex: () => request<ReindexResponse>("/documents/reindex", { method: "POST" }),
  deleteDocument: (source: string) =>
    request<{ source: string; deleted: boolean; message: string }>(
      `/documents/${encodeURIComponent(source)}`,
      { method: "DELETE" },
    ),
  ingest: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<IngestResponse>("/documents/ingest", { method: "POST", body: form });
  },
};

function parseEventBlock(block: string): StreamEvent | null {
  let eventName = "message";
  const dataLines: string[] = [];
  for (const rawLine of block.split("\n")) {
    const line = rawLine.replace(/\r$/, "");
    if (line.startsWith("event:")) eventName = line.slice(6).trim();
    else if (line.startsWith("data:")) dataLines.push(line.slice(5).trimStart());
  }
  if (!dataLines.length) return null;
  try {
    const payload = JSON.parse(dataLines.join("\n")) as Record<string, unknown>;
    return { type: eventName, ...payload } as StreamEvent;
  } catch {
    return null;
  }
}

/**
 * POST a question to the LangGraph SSE endpoint and call `onEvent` for each event
 * (meta, status, token, done, error) as it arrives.
 */
export async function streamChat(
  payload: ChatRequest,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(`${BASE}/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });

  if (!res.ok || !res.body) {
    const body: unknown = await res.json().catch(() => null);
    throw new ApiError(describeDetail(body, `HTTP ${res.status}`), res.status);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split(/\r?\n\r?\n/);
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      const event = parseEventBlock(block);
      if (event) onEvent(event);
    }
  }
  buffer += decoder.decode();
  if (buffer.trim()) {
    const event = parseEventBlock(buffer);
    if (event) onEvent(event);
  }
}
