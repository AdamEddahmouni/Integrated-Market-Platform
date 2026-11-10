import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  getAssistantConversations: vi.fn(),
}));

vi.mock("../api/endpoints", () => ({ api: apiMocks }));
vi.mock("../api/hooks", () => ({
  queryKeys: { assistantConversations: ["assistant", "conversations"] },
}));

import { AssistantHistoryPage } from "./AssistantHistoryPage";

const NS = 1_000_000;

function conversation(id: string, messageCount: number, updatedMs: number) {
  return {
    conversation_id: id,
    principal_id: "RESEARCH-UI-001",
    title: `Session ${id}`,
    created_at_ns: Date.parse("2026-07-21T20:00:00Z") * NS,
    updated_at_ns: updatedMs * NS,
    message_count: messageCount,
  };
}

function renderPage(onOpenConversation = vi.fn()) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <AssistantHistoryPage onOpenConversation={onOpenConversation} />
    </QueryClientProvider>,
  );
  return onOpenConversation;
}

describe("AssistantHistoryPage (QA-022)", () => {
  beforeEach(() => {
    apiMocks.getAssistantConversations.mockReset();
  });

  it("lists only conversations with messages, with ET times and an open action", async () => {
    apiMocks.getAssistantConversations.mockResolvedValue({
      conversations: [
        conversation("empty", 0, Date.parse("2026-07-21T21:05:00Z")),
        conversation("older", 2, Date.parse("2026-07-21T20:30:00Z")),
        conversation("newer", 4, Date.parse("2026-07-21T21:01:00Z")),
      ],
    });
    const onOpen = renderPage();

    const items = await screen.findAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(screen.queryByText("Session empty")).not.toBeInTheDocument();
    // Most recently updated first, with readable Eastern timestamps.
    expect(items[0]).toHaveTextContent("Session newer");
    expect(items[0]).toHaveTextContent("4 messages");
    expect(items[0]).toHaveTextContent("Jul 21, 2026, 16:00 ET");
    expect(items[0]).toHaveTextContent("Jul 21, 2026, 17:01 ET");

    fireEvent.click(screen.getAllByRole("button", { name: /Open conversation/ })[0]);
    expect(onOpen).toHaveBeenCalledWith("newer");
    // The backend has no delete contract; none is invented.
    expect(screen.queryByRole("button", { name: /delete/i })).not.toBeInTheDocument();
  });

  it("explains an empty history when only empty conversations exist", async () => {
    apiMocks.getAssistantConversations.mockResolvedValue({
      conversations: [conversation("empty", 0, Date.parse("2026-07-21T21:05:00Z"))],
    });
    renderPage();
    expect(await screen.findByText(/No conversations yet/)).toBeInTheDocument();
    expect(screen.queryByRole("listitem")).not.toBeInTheDocument();
  });

  it("shows an error with Retry when conversations cannot load", async () => {
    apiMocks.getAssistantConversations.mockRejectedValue(new Error("down"));
    renderPage();
    expect(await screen.findByRole("alert")).toHaveTextContent("Conversations could not be loaded.");
    apiMocks.getAssistantConversations.mockResolvedValue({ conversations: [] });
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText(/No conversations yet/)).toBeInTheDocument();
  });
});
