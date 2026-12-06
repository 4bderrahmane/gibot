import { useEffect, useRef } from "react";
import type { Suggestion } from "../collections";
import type { ChatMessage } from "../types";
import { Message } from "./Message";
import { Welcome } from "./Welcome";

export function ChatFeed({
  messages,
  busy,
  suggestions,
  onPick,
}: {
  messages: ChatMessage[];
  busy: boolean;
  suggestions: Suggestion[];
  onPick: (q: string) => void;
}) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const stickToBottom = useRef(true);

  // Follow the stream only while the reader is already at the bottom.
  const onScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    stickToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
  };

  const last = messages[messages.length - 1];
  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    if (messages.length === 0) {
      // Fresh chat: show the welcome screen from the top.
      stickToBottom.current = true;
      el.scrollTop = 0;
    } else if (stickToBottom.current) {
      el.scrollTop = el.scrollHeight;
    }
  }, [messages.length, last?.content, last?.steps.length, last?.citations.length]);

  return (
    <div className="feed" ref={scrollRef} onScroll={onScroll}>
      <div className="feed-inner">
        {messages.length === 0 ? (
          <Welcome suggestions={suggestions} onPick={onPick} disabled={busy} />
        ) : (
          messages.map((m) => <Message key={m.id} message={m} />)
        )}
      </div>
    </div>
  );
}
