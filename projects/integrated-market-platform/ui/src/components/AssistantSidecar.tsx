import { useEffect, useRef, type FormEvent, type KeyboardEvent } from "react";
import { Link } from "react-router-dom";
import type { AssistantMessage, AssistantStatus } from "../api/schemas";

type Props = {
  open: boolean;
  status: AssistantStatus | undefined;
  messages: AssistantMessage[];
  loading: boolean;
  /**
   * Null until the first message is sent. Opening the assistant never creates a
   * conversation; the shell creates it lazily on the first submit.
   */
  conversationId: string | null;
  selectionRef?: string | null;
  /** The conversation's messages could not be loaded. */
  messagesError?: boolean;
  onRetryMessages?: () => void;
  /** The last prompt could not be sent. */
  submitError?: string | null;
  /**
   * The hosting frame already provides the title and the Close control, so the
   * sidecar renders neither (one title, one Close).
   */
  embedded?: boolean;
  onClose: () => void;
  onSubmit: (prompt: string) => void;
  onCitationClick?: (ref: string) => void;
};

const QUICK_ACTIONS = [
  { label: "Explain selection", prompt: "Explain the selected evidence." },
  { label: "What changed?", prompt: "What changed at this replay cursor?" },
  { label: "Show conflicting evidence", prompt: "Show conflicting evidence across families." },
] as const;

export function AssistantSidecar({
  open,
  status,
  messages,
  loading,
  conversationId,
  selectionRef,
  messagesError = false,
  onRetryMessages,
  submitError,
  embedded = false,
  onClose,
  onSubmit,
  onCitationClick,
}: Props) {
  const inputRef = useRef<HTMLInputElement | null>(null);

  // Opening the assistant moves focus into it.
  useEffect(() => {
    if (open) inputRef.current?.focus();
  }, [open]);

  if (!open) return null;

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const input = form.elements.namedItem("prompt") as HTMLInputElement;
    const value = input.value.trim();
    if (!value) return;
    onSubmit(value);
    input.value = "";
  };

  const handleCitation = (ref: string) => {
    if (!onCitationClick) return;
    if (ref.startsWith("explain:")) {
      onCitationClick(ref);
      return;
    }
    if (ref.startsWith("inspect:")) {
      onCitationClick(ref);
    }
  };

  // The shell's shortcut listener ignores keys typed in a field, so Escape is
  // handled here to close the assistant from its own input.
  const handleKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    event.stopPropagation();
    onClose();
  };

  const meta = status ? `${status.as_of_context.instrument_id} @ ${status.as_of_context.mode}` : null;

  return (
    <aside className="assistant-sidecar" aria-label="AI research assistant" onKeyDown={handleKeyDown}>
      <header>
        <div>
          {embedded ? null : <h2>Research assistant</h2>}
          {meta ? <p className="assistant-meta">{meta}</p> : null}
        </div>
        {embedded ? null : (
          <button type="button" onClick={onClose} aria-label="Close assistant">
            Close
          </button>
        )}
      </header>
      <p className="assistant-disclaimer">
        Read-only citations. No order, risk, or execution authority.
        {status?.provider_id ? ` Provider: ${status.provider_id}.` : ""}
      </p>
      {selectionRef ? (
        <p className="assistant-selection">
          Selection: <code>{selectionRef}</code>
        </p>
      ) : null}
      <div className="assistant-quick-actions">
        {QUICK_ACTIONS.map((action) => (
          <button
            key={action.label}
            type="button"
            className="imp-ui-button imp-ui-button--secondary"
            disabled={loading}
            onClick={() => onSubmit(action.prompt)}
          >
            {action.label}
          </button>
        ))}
      </div>
      <div className="assistant-messages" aria-live="polite">
        {messagesError ? (
          <div className="assistant-error" role="alert">
            <p>This conversation could not be loaded.</p>
            {onRetryMessages ? (
              <button type="button" className="imp-ui-button imp-ui-button--secondary" onClick={onRetryMessages}>
                Retry
              </button>
            ) : null}
          </div>
        ) : loading && messages.length === 0 ? (
          <p>{conversationId ? "Loading conversation…" : "Sending…"}</p>
        ) : messages.length === 0 ? (
          <p className="assistant-empty">
            No messages yet. A conversation is saved only after you send the first message.
          </p>
        ) : null}
        {submitError ? (
          <p className="assistant-error" role="alert">
            {submitError}
          </p>
        ) : null}
        {messagesError
          ? null
          : messages.map((message) => (
              <article key={message.message_id} className={`assistant-message role-${message.role}`}>
                <header>{message.role}</header>
                <p>{message.content || "—"}</p>
                {message.provenance?.abstained ? (
                  <p className="assistant-abstain">
                    Abstained: {message.provenance.abstention_reason ?? "no provider"}
                  </p>
                ) : null}
                {message.provenance?.citation_refs?.length ? (
                  <ul className="assistant-citations">
                    {message.provenance.citation_refs.map((ref) => (
                      <li key={ref}>
                        {onCitationClick && (ref.startsWith("explain:") || ref.startsWith("inspect:")) ? (
                          <button type="button" className="link-button" onClick={() => handleCitation(ref)}>
                            <code>{ref}</code>
                          </button>
                        ) : (
                          <code>{ref}</code>
                        )}
                      </li>
                    ))}
                  </ul>
                ) : null}
              </article>
            ))}
      </div>
      <form className="assistant-form" onSubmit={handleSubmit}>
        <label className="sr-only" htmlFor="assistant-prompt">
          Ask about visible context
        </label>
        <input
          ref={inputRef}
          id="assistant-prompt"
          name="prompt"
          type="text"
          placeholder="Ask about the visible context…"
          disabled={loading}
        />
        <button type="submit" className="imp-ui-button imp-ui-button--primary" disabled={loading}>
          Send
        </button>
      </form>
      <footer className="assistant-footer">
        <Link to="/assistant/history">Conversation history</Link>
      </footer>
    </aside>
  );
}
