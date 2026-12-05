import { useCallback, useRef, useState } from "react";
import { streamChat } from "../api";
import type { ChatMessage, StreamEvent } from "../types";

let counter = 0;
const nextId = () => `m${Date.now().toString(36)}${(counter++).toString(36)}`;

function emptyMessage(role: ChatMessage["role"], content = ""): ChatMessage {
  return {
    id: nextId(),
    role,
    content,
    pending: role === "assistant",
    steps: [],
    activeLabel: role === "assistant" ? "Starting…" : null,
    citations: [],
    refused: false,
    rewritten: false,
    standaloneQuery: null,
    error: null,
  };
}

export function useChat() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [threadId, setThreadId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const threadRef = useRef<string | null>(null);

  const patch = useCallback((id: string, update: (m: ChatMessage) => Partial<ChatMessage>) => {
    setMessages((prev) => prev.map((m) => (m.id === id ? { ...m, ...update(m) } : m)));
  }, []);

  const send = useCallback(
    async (question: string, sourceFilter: string | null) => {
      const text = question.trim();
      if (!text || busy) return;

      const user = emptyMessage("user", text);
      const assistant = emptyMessage("assistant");
      setMessages((prev) => [...prev, user, assistant]);
      setBusy(true);

      const controller = new AbortController();
      abortRef.current = controller;

      const onEvent = (event: StreamEvent) => {
        switch (event.type) {
          case "meta":
            threadRef.current = event.thread_id;
            setThreadId(event.thread_id);
            break;
          case "status":
            patch(assistant.id, (m) => ({
              steps: [...m.steps, event.node],
              activeLabel: event.label || event.node,
            }));
            break;
          case "token":
            patch(assistant.id, (m) => ({ content: m.content + (event.content ?? "") }));
            break;
          case "done":
            patch(assistant.id, (m) => ({
              pending: false,
              activeLabel: null,
              steps: event.steps?.length ? event.steps : m.steps,
              citations: event.citations ?? [],
              refused: event.refused,
              rewritten: event.rewritten,
              standaloneQuery: event.standalone_query,
            }));
            break;
          case "error":
            patch(assistant.id, () => ({
              pending: false,
              activeLabel: null,
              error: event.detail || "Unknown error",
            }));
            break;
        }
      };

      try {
        await streamChat(
          { message: text, thread_id: threadRef.current, source_filter: sourceFilter },
          onEvent,
          controller.signal,
        );
      } catch (err) {
        if (!controller.signal.aborted) {
          patch(assistant.id, () => ({
            error: err instanceof Error ? err.message : String(err),
          }));
        }
      } finally {
        // A stream that ends without `done` or `error` must not leave a spinner behind.
        patch(assistant.id, (m) => (m.pending ? { pending: false, activeLabel: null } : {}));
        if (abortRef.current === controller) {
          abortRef.current = null;
          setBusy(false);
        }
      }
    },
    [busy, patch],
  );

  const reset = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    threadRef.current = null;
    setThreadId(null);
    setMessages([]);
    setBusy(false);
  }, []);

  return { messages, threadId, busy, send, reset };
}
