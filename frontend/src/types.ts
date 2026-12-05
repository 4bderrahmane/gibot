// Mirrors the Pydantic contracts in app/schemas/api.py

export interface Citation {
  index: number;
  source: string;
  page: number | null;
  section: string | null;
  excerpt: string;
}

export interface Health {
  status: string;
  app_name: string;
  version: string;
  llm_provider: string;
  llm_model: string;
  llm_configured: boolean;
  embedding_provider: string;
  embedding_model: string;
  vector_store: string;
  indexed_documents: number;
  indexed_chunks: number;
}

export interface DocumentInfo {
  source: string;
  file_type: string;
  chunk_count: number;
  pages: number | null;
}

export interface DocumentListResponse {
  documents: DocumentInfo[];
  total_chunks: number;
}

export interface IngestResponse {
  source: string;
  chunks_indexed: number;
  message: string;
}

export interface ReindexResponse {
  reindexed_files: number;
  total_chunks: number;
  details: Record<string, number>;
}

export interface ChatRequest {
  message: string;
  thread_id: string | null;
  source_filter: string | null;
}

export interface DonePayload {
  thread_id: string;
  citations: Citation[];
  standalone_query: string;
  rewritten: boolean;
  refused: boolean;
  steps: string[];
}

/** Server-sent events emitted by POST /api/v1/chat/stream */
export type StreamEvent =
  | { type: "meta"; thread_id: string }
  | { type: "status"; node: string; label: string }
  | { type: "token"; content: string }
  | ({ type: "done" } & DonePayload)
  | { type: "error"; detail: string; code: string };

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  pending: boolean;
  steps: string[];
  activeLabel: string | null;
  citations: Citation[];
  refused: boolean;
  rewritten: boolean;
  standaloneQuery: string | null;
  error: string | null;
}
