import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { AssistantSidecar } from "./AssistantSidecar";

const status = {
  available: true,
  authority_boundary: "READ_ONLY_NO_EXECUTION",
  citation_required: true,
  default_principal_id: "RESEARCH-UI-001",
  epistemic_class: "RESEARCH_ASSISTANT_GROUNDED",
  logical_id: "assistant.status",
  model_id: "deterministic.v1",
  provider_id: "grounded.evidence",
  store_fingerprint: "abc",
  as_of_context: {
    as_of_time: "2026-07-21T21:01:09.000000000Z",
    instrument_id: "BIYA",
    mode: "REPLAY",
    replay_session_id: "session-1",
    timezone: "America/New_York",
  },
};

describe("AssistantSidecar", () => {
  it("renders quick actions and submits prompts", () => {
    const onSubmit = vi.fn();
    render(
      <MemoryRouter>
        <AssistantSidecar
          open
          status={status}
          messages={[]}
          loading={false}
          conversationId="conv-1"
          selectionRef="explain:quality:system"
          onClose={() => {}}
          onSubmit={onSubmit}
        />
      </MemoryRouter>,
    );
    expect(screen.getByText(/grounded\.evidence/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "What changed?" }));
    expect(onSubmit).toHaveBeenCalledWith("What changed at this replay cursor?");
  });

  function renderSidecar(props: Partial<React.ComponentProps<typeof AssistantSidecar>> = {}) {
    const handlers = { onSubmit: vi.fn(), onClose: vi.fn(), onRetryMessages: vi.fn() };
    render(
      <MemoryRouter>
        <AssistantSidecar
          open
          status={status}
          messages={[]}
          loading={false}
          conversationId={null}
          {...handlers}
          {...props}
        />
      </MemoryRouter>,
    );
    return handlers;
  }

  it("accepts the first message before any conversation exists (QA-022)", () => {
    const { onSubmit } = renderSidecar();
    const input = screen.getByLabelText("Ask about visible context");
    expect(input).toBeEnabled();
    // Opening the assistant moves focus into it (QA-013).
    expect(input).toHaveFocus();
    expect(screen.getByText(/saved only after you send the first message/)).toBeInTheDocument();
    fireEvent.change(input, { target: { value: "What moved?" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(onSubmit).toHaveBeenCalledWith("What moved?");
  });

  it("shows a message-load error with Retry instead of a blank body (QA-021)", () => {
    const { onRetryMessages } = renderSidecar({ conversationId: "conv-1", messagesError: true });
    expect(screen.getByRole("alert")).toHaveTextContent("This conversation could not be loaded.");
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(onRetryMessages).toHaveBeenCalledTimes(1);
  });

  it("renders no second title or Close when the hosting frame provides them (QA-021)", () => {
    renderSidecar({ embedded: true });
    expect(screen.queryByRole("heading", { name: "Research assistant" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Close assistant" })).not.toBeInTheDocument();
  });

  it("closes on Escape from its own input (QA-013)", () => {
    const { onClose } = renderSidecar();
    fireEvent.keyDown(screen.getByLabelText("Ask about visible context"), { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
