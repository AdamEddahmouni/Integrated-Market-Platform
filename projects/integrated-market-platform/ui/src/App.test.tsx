import { act, configure, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useSyncExternalStore } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { publishInstrument } from "./platform/windowBridge";

// The shell lazy-loads its dock and panels; under parallel test files a dynamic
// import can briefly exceed the 1s default even though nothing is wrong.
configure({ asyncUtilTimeout: 3000 });

const contextMocks = vi.hoisted(() => ({
  data: {
    as_of_context: {
      mode: "LIVE",
      data_mode: "LIVE_OBSERVATIONAL",
      execution_mode: "NONE",
      execution_authority: "BLOCKED",
      as_of_time: "2026-10-10T13:00:00Z",
      timezone: "America/New_York",
    },
    capability_states: [],
    quality_summary: { state: "GOOD" },
    scope_symbols: [],
  } as Record<string, unknown>,
  listeners: new Set<() => void>(),
}));

const replayMocks = vi.hoisted(() => ({ data: null as Record<string, unknown> | null }));

const screenerMocks = vi.hoisted(() => ({
  context: {
    as_of_context: {
      mode: "LIVE",
      data_mode: "LIVE_OBSERVATIONAL",
      execution_mode: "NONE",
      execution_authority: "BLOCKED",
      as_of_time: "2026-10-10T13:00:00Z",
      timezone: "America/New_York",
    },
    capability_states: [],
    quality_summary: { state: "GOOD" },
    scope_symbols: [],
  } as Record<string, unknown>,
}));

vi.mock("./auth/AuthProvider", () => ({
  AuthProvider: ({ children }: { children: unknown }) => children,
  useOptionalAuth: () => ({ permitsCapability: () => true }),
}));

vi.mock("./auth/OperatorLoginGate", () => ({
  OperatorLoginGate: ({ children }: { children: unknown }) => children,
}));

vi.mock("./platform/useShellReadiness", () => ({
  useShellReadiness: () => ({ state: "READY", retry: vi.fn() }),
}));

const apiMocks = vi.hoisted(() => ({
  createAssistantConversation: vi.fn(),
  submitAssistantPrompt: vi.fn(),
  searchInstruments: vi.fn(),
}));

vi.mock("./api/endpoints", () => ({
  api: {
    getContext: vi.fn(async () => screenerMocks.context),
    createAssistantConversation: apiMocks.createAssistantConversation,
    submitAssistantPrompt: apiMocks.submitAssistantPrompt,
    searchInstruments: apiMocks.searchInstruments,
  },
}));

vi.mock("./api/hooks", async (importOriginal) => ({
  ...await importOriginal<typeof import("./api/hooks")>(),
  queryKeys: {
    context: ["context"],
    attention: ["attention"],
    opportunitiesSummary: ["opportunities", "summary"],
    replaySession: ["replay", "session"],
    assistantMessages: (id: string | null) => ["assistant", id],
    assistantConversations: ["assistant-conversations"],
    instrumentSearch: (query: string, limit: number) => ["is", query, String(limit)],
  },
  // The shell must see a session change mid-test, so the context is a subscribable store.
  useContextQuery: () => ({
    isLoading: false,
    error: null,
    data: useSyncExternalStore(
      (listener) => {
        contextMocks.listeners.add(listener);
        return () => contextMocks.listeners.delete(listener);
      },
      () => contextMocks.data,
    ),
    refetch: vi.fn(),
  }),
  useReplaySessionQuery: () => ({ isLoading: false, error: null, data: replayMocks.data }),
  useAssistantStatusQuery: () => ({ data: undefined }),
  useAssistantMessagesQuery: () => ({ data: undefined, isLoading: false }),
  usePaperPortfolioQuery: () => ({ data: undefined }),
  useAttentionQuery: () => ({ data: { items: [] }, isLoading: false, isError: false }),
}));

vi.mock("./components/paper-now/PaperNowPage", () => ({
  PaperNowPage: () => <section data-testid="paper-command-probe"><h1>Paper Command</h1></section>,
}));

vi.mock("./components/mode-session/StatusBar", () => ({
  StatusBar: ({ mode }: { mode: string }) => (
    <div role="region" aria-label="Session environment">
      {mode}
    </div>
  ),
}));

vi.mock("./components/imp-product/ImpContextTrustLayer", () => ({
  ImpContextTrustLayer: () => <div data-testid="trust-layer" />,
}));

vi.mock("./components/screener/ScreenerPage", async () => {
  const React = await import("react");
  function ScreenerPage({ sessionGate }: { sessionGate?: { title: string } }) {
    const [value, setValue] = React.useState("");
    return (
      <div data-testid="screener-probe">
        <h1>Main Screener</h1>
        {sessionGate ? <p role="status">{sessionGate.title}</p> : null}
        <input
          aria-label="Screener probe"
          value={value}
          onChange={(event) => setValue(event.target.value)}
        />
      </div>
    );
  }
  return { ScreenerPage };
});

vi.mock("./components/ModePortfolioRoute", () => ({
  ModePortfolioRoute: () => (
    <section>
      <h2>Portfolio panel content</h2>
    </section>
  ),
}));

vi.mock("./components/ModeResearchRoute", () => ({
  ModeResearchRoute: () => (
    <section>
      <h2>Research panel content</h2>
    </section>
  ),
}));

vi.mock("./components/ModeLabRoute", () => ({
  ModeLabRoute: () => (
    <section>
      <h2>Lab workbench content</h2>
    </section>
  ),
}));

vi.mock("./components/OperatorSettingsPage", () => ({
  OperatorSettingsPage: () => <h2>Operator settings content</h2>,
}));

vi.mock("./components/live/ProviderHealthPanel", () => ({
  ProviderHealthPanel: () => <h2>Provider health content</h2>,
}));

function resetContext() {
  contextMocks.data = {
    as_of_context: {
      mode: "LIVE",
      data_mode: "LIVE_OBSERVATIONAL",
      execution_mode: "NONE",
      execution_authority: "BLOCKED",
      as_of_time: "2026-10-10T13:00:00Z",
      timezone: "America/New_York",
    },
    capability_states: [],
    quality_summary: { state: "GOOD" },
    scope_symbols: [],
  };
  screenerMocks.context = contextMocks.data;
  replayMocks.data = null;
  contextMocks.listeners.clear();
}

function contextWith(asOfContext: Record<string, unknown>) {
  return { ...(contextMocks.data as Record<string, unknown>), as_of_context: asOfContext };
}

function liveContext() {
  return contextWith({ mode: "LIVE", data_mode: "LIVE_OBSERVATIONAL", execution_mode: "NONE",
    execution_authority: "BLOCKED", as_of_time: "2026-10-10T15:00:00Z", timezone: "America/New_York" });
}

function paperContext() {
  return contextWith({ mode: "PAPER", data_mode: "LIVE_OBSERVATIONAL", execution_mode: "INTERNAL_SIMULATION",
    execution_authority: "PAPER_ONLY", as_of_time: "2026-10-10T15:00:00Z", timezone: "America/New_York" });
}

/** Replace the reported session as a refetch would, and let the shell re-render. */
function pushContext(next: Record<string, unknown>) {
  contextMocks.data = next;
  screenerMocks.context = next;
  act(() => contextMocks.listeners.forEach((listener) => listener()));
}

async function renderShell(path = "/screener") {
  window.history.replaceState({}, "", path);
  render(<App />);
  await screen.findByTestId("platform-shell");
  await screen.findByRole("heading", { name: "Main Screener" });
}

function primaryNav() {
  return screen.getByRole("navigation", { name: "Primary" });
}

describe("Lane A unified shell", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    apiMocks.searchInstruments.mockResolvedValue({ query: "", results: [] });
    localStorage.clear();
    resetContext();
    Object.defineProperty(window, "matchMedia", {
      writable: true,
      value: vi.fn().mockImplementation((query: string) => ({
        matches: false,
        media: query,
        onchange: null,
        addListener: vi.fn(),
        removeListener: vi.fn(),
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        dispatchEvent: vi.fn(),
      })),
    });
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({ ok: true, json: async () => ({}) })),
    );
  });

  it("opens directly on the permanent Main Screener with the analysis workflow", async () => {
    await renderShell("/");

    const nav = primaryNav();
    const tabs = within(nav).getAllByRole("button");
    expect(tabs.map((tab) => tab.textContent)).toEqual(["Screener", "Workspace", "Portfolio", "Research"]);
    expect(within(nav).getByRole("button", { name: "Screener" })).toHaveAttribute("aria-pressed", "true");
    // The chip follows the reported session (live observations, no execution authority), not a stored Demo.
    await waitFor(() => expect(screen.getByRole("region", { name: "Session environment" })).toHaveTextContent("LIVE"));
    expect(document.querySelector(".imp-product-sidebar")).toBeNull();
    expect(screen.queryByRole("button", { name: "Command" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Radar" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Lab" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Control" })).not.toBeInTheDocument();
  });

  it("opens Portfolio beside the Screener without unmounting it or losing Screener state", async () => {
    await renderShell();
    const probe = screen.getByLabelText("Screener probe");
    fireEvent.change(probe, { target: { value: "BIYA" } });

    fireEvent.click(within(primaryNav()).getByRole("button", { name: "Portfolio" }));

    expect(await screen.findByLabelText("Portfolio panel")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Portfolio panel content" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/portfolio");
    expect(screen.getByLabelText("Screener probe")).toBe(probe);
    expect(screen.getByLabelText("Screener probe")).toHaveValue("BIYA");
    expect(within(primaryNav()).getByRole("button", { name: "Portfolio" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("ranks Portfolio first for a destination prefix and withholds unmatched symbols", async () => {
    await renderShell();
    const search = screen.getByRole("searchbox", { name: "Search symbols, panels, or tools" });
    fireEvent.focus(search);
    fireEvent.change(search, { target: { value: "por" } });
    expect(screen.getByRole("option", { name: /Portfolio/ })).toHaveAttribute("aria-selected", "true");
    fireEvent.change(search, { target: { value: "ZZZNOTREAL" } });
    expect(await screen.findByText("No matches")).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: /ZZZNOTREAL/ })).not.toBeInTheDocument();
  });

  it("keeps focus in command search when Escape closes its suggestions", async () => {
    await renderShell();
    const search = screen.getByRole("searchbox", { name: "Search symbols, panels, or tools" });
    act(() => search.focus());
    expect(screen.getByRole("listbox", { name: "Search suggestions" })).toBeInTheDocument();
    fireEvent.keyDown(search, { key: "Escape" });
    expect(screen.queryByRole("listbox", { name: "Search suggestions" })).not.toBeInTheDocument();
    expect(search).toHaveFocus();
  });

  it("returns focus to the Portfolio trigger when its dock closes", async () => {
    await renderShell();
    const portfolio = within(primaryNav()).getByRole("button", { name: "Portfolio" });
    portfolio.focus();
    fireEvent.click(portfolio);
    const close = await screen.findByRole("button", { name: /Close Portfolio/ });
    close.focus();
    fireEvent.click(close);
    expect(portfolio).toHaveFocus();
  });

  it("restores a primary maximized dock on Escape and opens the next panel beside the Screener", async () => {
    await renderShell();
    fireEvent.click(within(primaryNav()).getByRole("button", { name: "Portfolio" }));
    const restore = await screen.findByRole("button", { name: "Restore Portfolio" });
    restore.focus();
    fireEvent.keyDown(restore, { key: "Escape" });
    expect(screen.getByRole("button", { name: "Maximize Portfolio" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Maximize Portfolio" }));
    fireEvent.click(within(primaryNav()).getByRole("button", { name: "Research" }));
    expect(await screen.findByRole("button", { name: "Maximize Research" })).toBeInTheDocument();
  });

  it("focuses the narrow dock sheet and provides Back to Screener", async () => {
    vi.mocked(window.matchMedia).mockImplementation((media) => ({
      matches: media === "(max-width: 1024px)", media, onchange: null,
      addListener: vi.fn(), removeListener: vi.fn(), addEventListener: vi.fn(), removeEventListener: vi.fn(), dispatchEvent: vi.fn(),
    }));
    await renderShell();
    const portfolio = within(primaryNav()).getByRole("button", { name: "Portfolio" });
    portfolio.focus();
    fireEvent.click(portfolio);
    const sheet = await screen.findByRole("dialog", { name: "Portfolio panel" });
    expect(sheet).toContainElement(document.activeElement as HTMLElement);
    fireEvent.click(within(sheet).getByRole("button", { name: "Back to Screener" }));
    expect(portfolio).toHaveFocus();
    expect(screen.queryByRole("dialog", { name: "Portfolio panel" })).not.toBeInTheDocument();
  });

  it("keeps an explicit Workspace symbol even when an earlier selection is saved", async () => {
    publishInstrument("NVDA");
    await renderShell("/workspace/ZZZNOTREAL");
    expect(window.location.pathname).toBe("/workspace/ZZZNOTREAL");
  });

  it("opens Research beside the Screener and exposes the integrated Lab workbench in the same dock", async () => {
    await renderShell();
    const probe = screen.getByLabelText("Screener probe");

    fireEvent.click(within(primaryNav()).getByRole("button", { name: "Research" }));

    expect(await screen.findByLabelText("Research panel")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Research panel content" })).toBeInTheDocument();
    const sections = screen.getByRole("navigation", { name: "Research and Lab sections" });
    expect(within(sections).getByRole("link", { name: "Overview" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(sections).getByRole("link", { name: "Workbench" })).toBeInTheDocument();
    expect(within(sections).getByRole("link", { name: "Chart Lab" })).toBeInTheDocument();

    fireEvent.click(within(sections).getByRole("link", { name: "Lab validation" }));

    expect(await screen.findByRole("heading", { name: "Lab workbench content" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/lab/validation");
    expect(screen.getByLabelText("Screener probe")).toBe(probe);
  });

  it("opens Settings and Diagnostics as header utilities, not pages", async () => {
    await renderShell();
    const probe = screen.getByLabelText("Screener probe");

    fireEvent.click(screen.getByRole("button", { name: "Settings" }));
    const settings = await screen.findByRole("dialog", { name: "Settings" });
    expect(within(settings).getByRole("heading", { name: "Operator settings content" })).toBeInTheDocument();
    expect(screen.getByLabelText("Screener probe")).toBe(probe);
    fireEvent.click(within(settings).getByRole("button", { name: "Close Settings" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Settings" })).not.toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: "Diagnostics" }));
    const diagnostics = await screen.findByRole("dialog", { name: "Diagnostics" });
    // The utility drawer is lazy-mounted, so its panel content resolves after the dialog appears.
    expect(await within(diagnostics).findByRole("heading", { name: "Provider health content" })).toBeInTheDocument();
    expect(screen.getByLabelText("Screener probe")).toBe(probe);
  });

  it("keeps a direct Command route when the backend opens a Paper session", async () => {
    pushContext(paperContext());
    window.history.replaceState({}, "", "/command");
    render(<App />);

    expect(await screen.findByRole("heading", { name: "Paper Command" })).toBeVisible();
    expect(window.location.pathname).toBe("/command");
  });

  it("preserves the shell, route, and Screener state when the UI mode changes", async () => {
    await renderShell();
    const shell = screen.getByTestId("platform-shell");
    const probe = screen.getByLabelText("Screener probe");
    fireEvent.change(probe, { target: { value: "NVDA" } });

    fireEvent.click(screen.getByRole("button", { name: "Paper" }));

    expect(shell).toHaveAttribute("data-ui-mode", "PAPER");
    expect(shell).toHaveAttribute("data-shell-epoch", "1");
    expect(window.location.pathname).toBe("/screener");
    expect(screen.getByTestId("platform-shell")).toBe(shell);
    expect(screen.getByLabelText("Screener probe")).toBe(probe);
    expect(screen.getByLabelText("Screener probe")).toHaveValue("NVDA");
    expect(await screen.findByTestId("paper-command-probe")).toBeInTheDocument();
    expect(screen.getByTestId("paper-command-probe").closest(".imp-paper-command-surface")).toHaveClass("is-hidden");
    fireEvent.click(within(primaryNav()).getByRole("button", { name: "Command" }));
    expect(window.location.pathname).toBe("/command");
    expect(await screen.findByRole("heading", { name: "Paper Command" })).toBeInTheDocument();
    fireEvent.click(within(primaryNav()).getByRole("button", { name: "Screener" }));
    expect(screen.getByLabelText("Screener probe")).toBe(probe);
    expect(screen.getByLabelText("Screener probe")).toHaveValue("NVDA");
  });

  it("follows the backend session in the mode chip instead of a stale Demo selection", async () => {
    localStorage.setItem("imp.platform.ui.mode.v1", "DEMO");
    await renderShell();
    const group = screen.getByRole("group", { name: "UI operating mode" });
    await waitFor(() => expect(within(group).getByRole("button", { name: "Live" })).toHaveAttribute("aria-pressed", "true"));
    expect(screen.getByTestId("platform-shell")).toHaveAttribute("data-ui-mode", "LIVE");
    expect(localStorage.getItem("imp.platform.ui.mode.v1")).toBe("LIVE");
    // A deliberate switch still holds while the backend session is unchanged.
    fireEvent.click(within(group).getByRole("button", { name: "Demo" }));
    expect(screen.getByTestId("platform-shell")).toHaveAttribute("data-ui-mode", "DEMO");
  });

  it("reads a paper-authorized backend session as the Paper view", async () => {
    const paperContext = {
      ...(contextMocks.data as { as_of_context: Record<string, unknown> }),
      as_of_context: {
        mode: "PAPER",
        data_mode: "LIVE_OBSERVATIONAL",
        execution_mode: "INTERNAL_SIMULATION",
        execution_authority: "PAPER_ONLY",
        as_of_time: "2026-10-10T13:00:00Z",
        timezone: "America/New_York",
      },
    };
    contextMocks.data = paperContext;
    screenerMocks.context = paperContext;
    await renderShell();
    const group = screen.getByRole("group", { name: "UI operating mode" });
    await waitFor(() => expect(within(group).getByRole("button", { name: "Paper" })).toHaveAttribute("aria-pressed", "true"));
    expect(screen.getByTestId("platform-shell")).toHaveAttribute("data-ui-mode", "PAPER");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("adopts each backend session change once and holds a deliberate switch in between", async () => {
    localStorage.setItem("imp.platform.ui.mode.v1", "DEMO");
    await renderShell();
    const group = () => screen.getByRole("group", { name: "UI operating mode" });
    const shell = () => screen.getByTestId("platform-shell");
    await waitFor(() => expect(within(group()).getByRole("button", { name: "Live" })).toHaveAttribute("aria-pressed", "true"));

    // A switch away from the reported session holds while that session is unchanged.
    fireEvent.click(within(group()).getByRole("button", { name: "Demo" }));
    expect(shell()).toHaveAttribute("data-ui-mode", "DEMO");

    // The session moving to paper authority adopts once, over the deliberate Demo.
    pushContext(paperContext());
    await waitFor(() => expect(shell()).toHaveAttribute("data-ui-mode", "PAPER"));
    expect(within(group()).getByRole("button", { name: "Paper" })).toHaveAttribute("aria-pressed", "true");
    expect(localStorage.getItem("imp.platform.ui.mode.v1")).toBe("PAPER");

    // A switch after the adoption holds again...
    fireEvent.click(within(group()).getByRole("button", { name: "Demo" }));
    expect(shell()).toHaveAttribute("data-ui-mode", "DEMO");

    // ...including across a refreshed snapshot of the same session, which is not a change.
    pushContext(paperContext());
    expect(shell()).toHaveAttribute("data-ui-mode", "DEMO");

    // The next session change adopts once more.
    pushContext(liveContext());
    await waitFor(() => expect(shell()).toHaveAttribute("data-ui-mode", "LIVE"));
    expect(localStorage.getItem("imp.platform.ui.mode.v1")).toBe("LIVE");
  });

  it("keeps the Screener mounted and scoped in a replay session", async () => {
    const replayContext = {
      as_of_context: {
        mode: "REPLAY",
        data_mode: "FIXTURE_REPLAY",
        execution_mode: "NONE",
        execution_authority: "BLOCKED",
        as_of_time: "2026-08-30T12:00:00Z",
        timezone: "America/New_York",
      },
      capability_states: [],
      quality_summary: { state: "GOOD" },
      scope_symbols: ["BIYA"],
    };
    contextMocks.data = replayContext;
    screenerMocks.context = replayContext;

    await renderShell();

    expect(await screen.findByText(/Replay session · Screener boundary/)).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Main Screener" })).toBeInTheDocument();
    expect(screen.queryByText(/Screener unavailable/i)).not.toBeInTheDocument();
    expect(screen.getByLabelText("Screener probe")).toBeInTheDocument();
  });

  it("opens the legacy /lab URL inside the consolidated Research dock", async () => {
    await renderShell("/lab");

    expect(await screen.findByLabelText("Research · Lab panel")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Research · Lab" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Lab workbench content" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Research and Lab sections" })).toBeInTheDocument();
    expect(screen.getByLabelText("Screener probe")).toBeInTheDocument();
  });

  it("redirects legacy /signals and unknown paths to the permanent Screener", async () => {
    await renderShell("/signals");
    await waitFor(() => expect(window.location.pathname).toBe("/screener"));
    expect(screen.getByRole("heading", { name: "Main Screener" })).toBeInTheDocument();
  });

  it("shows a dismissible notice after an unknown path", async () => {
    await renderShell("/this_path_does_not_exist");
    expect(window.location.pathname).toBe("/screener");
    expect(await screen.findByText(/Page not found/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByText(/Page not found/)).not.toBeInTheDocument();
  });

  it("restores the last Research subsection from primary navigation", async () => {
    await renderShell("/research/validation");
    await screen.findByLabelText("Research panel");
    fireEvent.click(within(primaryNav()).getByRole("button", { name: "Screener" }));
    fireEvent.click(within(primaryNav()).getByRole("button", { name: "Research" }));
    expect(window.location.pathname).toBe("/research/validation");
  });

  it("closes a docked capability without touching the Screener", async () => {
    await renderShell();
    const probe = screen.getByLabelText("Screener probe");
    fireEvent.click(within(primaryNav()).getByRole("button", { name: "Portfolio" }));
    await screen.findByLabelText("Portfolio panel");

    fireEvent.click(screen.getByRole("button", { name: "Close Portfolio" }));

    expect(screen.queryByLabelText("Portfolio panel")).not.toBeInTheDocument();
    expect(window.location.pathname).toBe("/screener");
    expect(screen.getByLabelText("Screener probe")).toBe(probe);
  });

  it("detaches a capability into a separate window and keeps the dock when popups are blocked", async () => {
    await renderShell();
    fireEvent.click(within(primaryNav()).getByRole("button", { name: "Research" }));
    await screen.findByLabelText("Research panel");

    const focus = vi.fn();
    const close = vi.fn();
    const open = vi.spyOn(window, "open").mockReturnValue({ close, focus } as unknown as Window);
    fireEvent.click(screen.getByRole("button", { name: "Detach Research into a separate window" }));

    expect(open).toHaveBeenCalledTimes(1);
    const url = String(open.mock.calls[0][0]);
    expect(url).toContain("impWindow=research");
    expect(window.location.pathname).toBe("/screener");
    expect(screen.queryByLabelText("Research panel")).not.toBeInTheDocument();

    const stub = screen.getByLabelText("Detached windows");
    expect(stub).toHaveTextContent("Research is open in another window");
    fireEvent.click(within(stub).getByRole("button", { name: "Focus" }));
    expect(focus).toHaveBeenCalledOnce();
    fireEvent.click(within(stub).getByRole("button", { name: "Reattach" }));
    expect(close).toHaveBeenCalledOnce();
    expect(screen.queryByLabelText("Detached windows")).not.toBeInTheDocument();

    fireEvent.click(within(primaryNav()).getByRole("button", { name: "Research" }));
    await screen.findByLabelText("Research panel");
    open.mockReturnValue(null);
    fireEvent.click(screen.getByRole("button", { name: "Detach Research into a separate window" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/browser blocked/i);
    expect(screen.getByLabelText("Research panel")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry detach" })).toBeInTheDocument();

    open.mockReturnValue({ close: vi.fn() } as unknown as Window);
    fireEvent.click(screen.getByRole("button", { name: "Retry detach" }));
    await waitFor(() => expect(window.location.pathname).toBe("/screener"));
    expect(open).toHaveBeenCalledTimes(3);
    expect(String(open.mock.calls.at(-1)?.[0])).toContain("impWindow=research");
    expect(screen.queryByLabelText("Research panel")).not.toBeInTheDocument();
  });

  it("offers restoration for saved detached windows", async () => {
    localStorage.setItem(
      "imp.platform.shell.windows.v2",
      JSON.stringify([
        {
          id: "win-1",
          kind: "portfolio",
          path: "/portfolio",
          instrument: "BIYA",
          pinned: false,
          label: "Portfolio",
        },
      ]),
    );
    const open = vi.spyOn(window, "open").mockReturnValue({ close: vi.fn() } as unknown as Window);
    await renderShell();

    const notice = screen.getByText(/1 detached IMP window was open/i).closest("[role='status']");
    expect(notice).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Restore window" }));

    expect(open).toHaveBeenCalledTimes(1);
    expect(String(open.mock.calls[0][0])).toContain("impWindowPath=%2Fportfolio");
  });

  it("counts only blocked windows after a partial restoration", async () => {
    localStorage.setItem(
      "imp.platform.shell.windows.v2",
      JSON.stringify([
        { id: "win-a", kind: "portfolio", path: "/portfolio", instrument: null, pinned: false, label: "Portfolio" },
        { id: "win-b", kind: "research", path: "/research", instrument: null, pinned: false, label: "Research" },
      ]),
    );
    const open = vi.spyOn(window, "open")
      .mockReturnValueOnce({ close: vi.fn() } as unknown as Window)
      .mockReturnValueOnce(null);
    await renderShell();
    expect(screen.getByText(/2 detached IMP windows were open/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Restore windows" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/blocked 1 detached window/i);
    expect(screen.getByText(/1 detached IMP window was open/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Restore window" })).toBeInTheDocument();
    expect(open).toHaveBeenCalledTimes(2);
  });

  it("creates an assistant conversation on the first sent message, never on open (QA-022)", async () => {
    apiMocks.createAssistantConversation.mockReset().mockResolvedValue({ conversation_id: "conv-new" });
    apiMocks.submitAssistantPrompt.mockReset().mockResolvedValue({ conversation_id: "conv-new" });
    await renderShell();
    const fetchMock = vi.mocked(globalThis.fetch);

    const toggle = screen.getByRole("button", { name: "Assistant" });
    fireEvent.click(toggle);
    const input = await screen.findByLabelText("Ask about visible context");
    await waitFor(() => expect(input).toHaveFocus());
    expect(apiMocks.createAssistantConversation).not.toHaveBeenCalled();
    expect(
      fetchMock.mock.calls.filter(([, init]) => String((init as RequestInit | undefined)?.method ?? "GET") !== "GET"),
    ).toEqual([]);

    // Closing returns focus to the control that opened it (QA-013).
    fireEvent.keyDown(input, { key: "Escape" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Assistant" })).toHaveFocus());
    expect(apiMocks.createAssistantConversation).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Assistant" }));
    const reopened = await screen.findByLabelText("Ask about visible context");
    fireEvent.change(reopened, { target: { value: "What changed?" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(apiMocks.submitAssistantPrompt).toHaveBeenCalledWith("conv-new", "What changed?", undefined));
    expect(apiMocks.createAssistantConversation).toHaveBeenCalledTimes(1);
  });

  it("shows the restored-session notice only in the Paper view, in plain language, dismissible (QA-025)", async () => {
    sessionStorage.clear();
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({
        ok: true,
        json: async () => ({ crash_recovery: "OPEN_SESSION_DETECTED", restore: "RESTORED_AWAITING_FRESH_DATA" }),
      })),
    );
    await renderShell();
    // Demo and Live never show it.
    await waitFor(() => expect(globalThis.fetch).toHaveBeenCalled());
    expect(screen.queryByTestId("paper-restore-notice")).not.toBeInTheDocument();

    fireEvent.click(within(screen.getByRole("group", { name: "UI operating mode" })).getByRole("button", { name: "Paper" }));
    const notice = await screen.findByTestId("paper-restore-notice");
    expect(notice).toHaveTextContent(
      "A previous Paper session was restored; positions update when fresh data arrives.",
    );
    expect(notice).not.toHaveTextContent(/RESTORED_AWAITING_FRESH_DATA|Moomoo/);

    fireEvent.click(within(notice).getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByTestId("paper-restore-notice")).not.toBeInTheDocument();
    expect(sessionStorage.getItem("imp.shell.restoreNotice.dismissed.v1")).toBe("1");
  });

  it("provides one skip link into the persistent Screener workspace", async () => {
    await renderShell();
    expect(screen.getByRole("link", { name: "Skip to main content" })).toHaveAttribute(
      "href",
      "#imp-main-content",
    );
    expect(screen.getByTestId("main-screener-surface")).toBeInTheDocument();
  });
});
