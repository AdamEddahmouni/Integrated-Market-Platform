import { act, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { DetachedWindowSpec } from "../../platform/shellCapabilities";

const contextState = vi.hoisted(() => ({
  value: {
    data: undefined as unknown,
    error: null as unknown,
    isLoading: false,
  },
}));

vi.mock("../../api/hooks", () => ({
  useContextQuery: () => contextState.value,
}));
vi.mock("../../platform/windowBridge", () => ({
  notifyDetachedClosed: vi.fn(),
  notifyReattach: vi.fn(),
  loadUiMode: () => uiMode.value,
  subscribeInstrument: () => () => undefined,
  subscribeUiMode: (handler: (mode: "DEMO" | "PAPER" | "LIVE") => void) => {
    uiMode.handlers.push(handler);
    return () => {
      uiMode.handlers = uiMode.handlers.filter((item) => item !== handler);
    };
  },
}));
vi.mock("../ModePortfolioRoute", () => ({
  ModePortfolioRoute: ({ mode }: { mode: string }) => (
    <div data-testid="portfolio-body" data-mode={mode}>
      portfolio body
    </div>
  ),
}));
vi.mock("../ModeResearchRoute", () => ({ ModeResearchRoute: () => null }));
vi.mock("../ModeLabRoute", () => ({ ModeLabRoute: () => null }));
vi.mock("../ModeRadarRoute", () => ({ ModeRadarRoute: () => null }));
vi.mock("../WorkspaceRoute", () => ({ WorkspaceRoute: () => <div>workspace body</div> }));
vi.mock("../options/ModeOptionsWorkspaceRoute", () => ({ ModeOptionsWorkspaceRoute: () => null }));
vi.mock("../squeeze/ModeSqueezeWorkspaceRoute", () => ({ ModeSqueezeWorkspaceRoute: () => null }));
vi.mock("../orderflow/ModeOrderFlowWorkspaceRoute", () => ({ ModeOrderFlowWorkspaceRoute: () => null }));
vi.mock("../orderbook/ModeOrderBookWorkspaceRoute", () => ({ ModeOrderBookWorkspaceRoute: () => null }));
vi.mock("../futures/ModeFuturesWorkspaceRoute", () => ({ ModeFuturesWorkspaceRoute: () => null }));
vi.mock("../catalyst/ModeCatalystWorkspaceRoute", () => ({ ModeCatalystWorkspaceRoute: () => null }));
vi.mock("../fundetf/ModeFundEtfWorkspaceRoute", () => ({ ModeFundEtfWorkspaceRoute: () => null }));
vi.mock("../largetransactions/ModeLargeTransactionsWorkspaceRoute", () => ({
  ModeLargeTransactionsWorkspaceRoute: () => null,
}));
vi.mock("../disclosure/ModeDisclosureWorkspaceRoute", () => ({ ModeDisclosureWorkspaceRoute: () => null }));
vi.mock("../institutional/ModeInstitutionalFlowWorkspaceRoute", () => ({
  ModeInstitutionalFlowWorkspaceRoute: () => null,
}));

const uiMode = vi.hoisted(() => ({
  value: "DEMO" as "DEMO" | "PAPER" | "LIVE",
  handlers: [] as Array<(mode: "DEMO" | "PAPER" | "LIVE") => void>,
}));

import { DetachedWindow } from "./DetachedWindow";

const replayContext = {
  as_of_context: {
    mode: "REPLAY",
    data_mode: "FIXTURE_REPLAY",
    execution_mode: "NONE",
    execution_authority: "BLOCKED",
    as_of_time: "2026-07-21T21:01:09Z",
    timezone: "America/New_York",
  },
  capability_states: [],
  quality_summary: { state: "GOOD" },
};

function spec(overrides: Partial<DetachedWindowSpec> = {}): DetachedWindowSpec {
  return {
    id: "w-1",
    kind: "portfolio",
    path: "/portfolio",
    instrument: null,
    pinned: false,
    label: "Portfolio",
    ...overrides,
  } as DetachedWindowSpec;
}

function renderWindow(windowSpec = spec()) {
  return render(
    <MemoryRouter>
      <DetachedWindow spec={windowSpec} />
    </MemoryRouter>,
  );
}

describe("DetachedWindow frame facts (QA-001)", () => {
  beforeEach(() => {
    uiMode.value = "DEMO";
    uiMode.handlers = [];
    contextState.value = { data: replayContext, error: null, isLoading: false };
  });

  it("repeats the dock's source chip, recording time, and replay marker", () => {
    renderWindow();
    const facts = screen.getByTestId("detached-frame-facts");
    expect(facts).toHaveAttribute("data-backend-data-mode", "FIXTURE_REPLAY");
    expect(facts).toHaveTextContent("FIXTURE_REPLAY");
    expect(facts).toHaveTextContent(/Recorded Jul 21, 2026/);
    expect(facts).toHaveTextContent("Historical replay · recorded data");
    expect(facts).not.toHaveTextContent(/just now|updated|healthy|current/i);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("follows a UI mode change made in the main window", () => {
    renderWindow(spec({ kind: "live-canary", path: "/live-canary", label: "Live Canary" }));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(uiMode.handlers).toHaveLength(1);
    act(() => {
      uiMode.value = "LIVE";
      for (const handler of uiMode.handlers) handler("LIVE");
    });
    expect(screen.getByRole("alert")).toHaveTextContent("Selected LIVE; backend reports DATA FIXTURE_REPLAY");
  });

  it("passes the synced UI mode to the panel route, not only to the alert", () => {
    renderWindow();
    expect(screen.getByTestId("portfolio-body")).toHaveAttribute("data-mode", "DEMO");
    act(() => {
      uiMode.value = "PAPER";
      for (const handler of uiMode.handlers) handler("PAPER");
    });
    expect(screen.getByTestId("portfolio-body")).toHaveAttribute("data-mode", "PAPER");
  });

  it("shows the backend mismatch alert when the UI mode is Live over a replay backend", () => {
    uiMode.value = "LIVE";
    renderWindow(spec({ kind: "live-canary", path: "/live-canary", label: "Live Canary" }));
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Selected LIVE; backend reports DATA FIXTURE_REPLAY");
    expect(alert).toHaveTextContent("Switch the UI mode to match the backend session.");
    expect(screen.getByTestId("detached-frame-facts")).toHaveTextContent(
      "Historical replay · recorded data",
    );
  });

  it("does not mark a current session as replay", () => {
    uiMode.value = "LIVE";
    contextState.value = {
      data: {
        ...replayContext,
        as_of_context: { ...replayContext.as_of_context, mode: "LIVE", data_mode: "LIVE_OBSERVATIONAL" },
      },
      error: null,
      isLoading: false,
    };
    renderWindow();
    const facts = screen.getByTestId("detached-frame-facts");
    expect(facts).toHaveTextContent("LIVE_OBSERVATIONAL");
    expect(facts).not.toHaveTextContent(/Historical replay|Recorded/);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("fails closed when the backend context cannot be read", () => {
    contextState.value = { data: undefined, error: new Error("down"), isLoading: false };
    renderWindow();
    const facts = screen.getByTestId("detached-frame-facts");
    expect(facts).toHaveAttribute("data-backend-data-mode", "");
    expect(facts).toHaveTextContent("Unavailable");
    expect(screen.getByText("Backend context unavailable.")).toBeInTheDocument();
  });

  it("names Workspace, not the Screener cockpit, as the Paper action surface (QA-038)", () => {
    renderWindow(spec({ kind: "workspace", path: "/workspace/BIYA", instrument: "BIYA", label: "Workspace" }));
    expect(screen.getByRole("note")).toHaveTextContent("use the main window's Workspace for Paper actions");
  });
});
