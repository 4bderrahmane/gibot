import { memo, useState } from "react";
import type { ChatMessage } from "../types";
import { Citations, citationAnchor } from "./Citations";
import { Markdown } from "./Markdown";
import { Trace } from "./Trace";

function AssistantMessage({ message }: { message: ChatMessage }) {
  const [activeCite, setActiveCite] = useState<number | null>(null);

  const showCitation = (n: number) => {
    setActiveCite(n);
    const el = document.getElementById(citationAnchor(message.id, n));
    const details = el?.closest("details");
    if (details) details.open = true;
    el?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  };

  const waiting = message.pending && !message.content && !message.error;

  return (
    <article className="msg msg-assistant" aria-busy={message.pending}>
      <header className="msg-head">
        <span className="msg-who">assistant</span>
        {message.refused && <span className="tag tag-refused">no evidence found</span>}
        {message.rewritten && !message.refused && (
          <span className="tag" title={message.standaloneQuery ?? undefined}>
            query rewritten
          </span>
        )}
      </header>

      <Trace steps={message.steps} activeLabel={message.activeLabel} />

      {waiting && (
        <div className="typing" aria-label="Thinking">
          <span />
          <span />
          <span />
        </div>
      )}

      {message.content &&
        (message.draft ? (
          // Unchecked draft: plain text, no clickable references until the final answer arrives.
          <div className="msg-body msg-body-draft msg-body-streaming" aria-live="off">
            <p>{message.content}</p>
          </div>
        ) : (
          <div
            className={`msg-body${message.refused ? " msg-body-refused" : ""}${
              message.pending ? " msg-body-streaming" : ""
            }`}
          >
            <Markdown text={message.content} onCite={showCitation} />
          </div>
        ))}

      {message.error && (
        <p className="msg-error" role="alert">
          {message.error}
        </p>
      )}

      <Citations messageId={message.id} citations={message.citations} active={activeCite} />
    </article>
  );
}

function UserMessage({ message }: { message: ChatMessage }) {
  return (
    <article className="msg msg-user">
      <p>{message.content}</p>
    </article>
  );
}

export const Message = memo(function Message({ message }: { message: ChatMessage }) {
  return message.role === "user" ? (
    <UserMessage message={message} />
  ) : (
    <AssistantMessage message={message} />
  );
});
