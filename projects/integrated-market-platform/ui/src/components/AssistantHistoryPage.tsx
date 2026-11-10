import { useQuery } from "@tanstack/react-query";
import { api } from "../api/endpoints";
import { queryKeys } from "../api/hooks";
import { formatEt } from "../lib/formatEt";
import { ErrorState } from "./imp-ui/FeedbackStates";

type Props = {
  /** Opens the conversation in the assistant sidecar. */
  onOpenConversation?: (conversationId: string) => void;
};

/**
 * Prior assistant conversations. Conversations with no messages are not
 * listed: opening the assistant no longer creates one, and an empty record
 * has nothing to return to. The backend exposes no delete contract, so no
 * delete control is offered.
 */
export function AssistantHistoryPage({ onOpenConversation }: Props) {
  const conversationsQuery = useQuery({
    queryKey: queryKeys.assistantConversations,
    queryFn: () => api.getAssistantConversations(),
  });
  const conversations = (conversationsQuery.data?.conversations ?? [])
    .filter((conversation) => conversation.message_count > 0)
    .sort((left, right) => right.updated_at_ns - left.updated_at_ns);

  return (
    <section className="page assistant-history-page">
      <header className="page-header">
        <h2>Assistant history</h2>
        <p>Audited research prompts. Open a conversation to continue it in the assistant.</p>
      </header>
      {conversationsQuery.isLoading ? <p role="status">Loading conversations…</p> : null}
      {conversationsQuery.isError ? (
        <ErrorState
          title="Conversations could not be loaded."
          affects="Saved assistant conversations are not shown."
          onRetry={() => void conversationsQuery.refetch()}
        />
      ) : null}
      {conversationsQuery.data && conversations.length === 0 ? (
        <p>No conversations yet. Open the assistant (press A) and send a message to start one.</p>
      ) : null}
      {conversations.length > 0 ? (
        <ul className="assistant-history-list">
          {conversations.map((conversation) => (
            <li key={conversation.conversation_id}>
              <div className="assistant-history-main">
                <strong>{conversation.title}</strong>
                <span>
                  {conversation.message_count} {conversation.message_count === 1 ? "message" : "messages"}
                </span>
              </div>
              <dl className="assistant-history-times">
                <div>
                  <dt>Created</dt>
                  <dd>{formatEt(conversation.created_at_ns)}</dd>
                </div>
                <div>
                  <dt>Updated</dt>
                  <dd>{formatEt(conversation.updated_at_ns)}</dd>
                </div>
              </dl>
              {onOpenConversation ? (
                <button
                  type="button"
                  className="imp-ui-button imp-ui-button--secondary"
                  onClick={() => onOpenConversation(conversation.conversation_id)}
                  aria-label={`Open conversation ${conversation.title}, updated ${formatEt(conversation.updated_at_ns)}`}
                >
                  Open in assistant
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
