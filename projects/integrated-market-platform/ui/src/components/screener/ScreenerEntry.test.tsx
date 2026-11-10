import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { queryKeys } from "../../api/hooks";
import { ScreenerEntry } from "./ScreenerEntry";

vi.mock("@tanstack/react-virtual", () => ({
  useVirtualizer: ({ count }: { count: number }) => ({
    getVirtualItems: () => Array.from({ length: count }, (_, index) => ({ index, start: index * 34 })),
    getTotalSize: () => count * 34,
    scrollToIndex: vi.fn(),
  }),
}));

const currentContext = {
  as_of_context: { mode: "LIVE", data_mode: "LIVE_OBSERVATIONAL", execution_mode: "NONE",
    execution_authority: "BLOCKED", as_of_time: "2026-10-10T13:00:00Z", timezone: "America/New_York" },
  capability_states: [], quality_summary: { state: "GOOD" },
};
const replayContext = { ...currentContext,
  as_of_context: { ...currentContext.as_of_context, mode: "REPLAY", data_mode: "FIXTURE_REPLAY" },
};
const config = { schema_version: 2, persistence_available: false, catalog: [], presets: [], saved: [], last: null,
  universes: [{ id: "US_EQUITIES", label: "US Equities", asset_class: "EQUITY", instrument_kind: "TRADABLE_SECURITY",
    source: "FINVIZ_ELITE", session_model: "US_EQUITY", default_sort: "volume", default_columns: ["symbol", "price"],
    views: { Overview: ["symbol", "price"], Custom: ["symbol", "price"] }, quote_capability: "US_EQUITY_L1",
    bars_capability: "US_EQUITY_CURRENT_KLINE", panels: [] }],
};
const currentRows = { schema_version: "screener/1.0.0", universe: "US_EQUITIES", generated_at: "2026-10-10T13:00:00Z",
  universe_as_of: "2026-10-10T13:00:00Z", screener_as_of: "2026-10-10T13:00:00Z", market_session: "REGULAR",
  result_count: 1, source_error: null, provider_health: [{ provider: "FINVIZ_ELITE", state: "HEALTHY", reason: null }],
  rows: [{ instrument: { instrument_id: "AAPL", venue_id: "US_EQUITY", asset_class: "EQUITY" },
    symbol: "AAPL", company: "Apple Inc", sector: null, industry: null, decision_inputs: [],
    fields: { price: { value: 12, source: "FINVIZ_ELITE", state: "SNAPSHOT", as_of: "2026-10-10T13:00:00Z" } } }],
};
const windowResponse = { schema_version: "screener/1.0.0", generated_at: "2026-10-10T13:00:00Z",
  market_session: "REGULAR", quotes: {}, active: 0, cap: 32 };
const historyResponse = {
  schema_version: "screener-history/1.0.0", mode: "HISTORICAL_REPLAY", universe: "US_EQUITIES",
  replay_session_id: "session-bi-ya", as_of: "2026-07-21T21:01:09Z", event_index: 2837, event_count: 2838,
  visible_event_count: 2838, row_count: 1,
  source: { id: "ADMITTED-SHORTSQ-BIYA-BARS-001", provider: "yahoo-chart", kind: "ADMITTED_REPLAY_BARS" },
  rows: [{
    instrument: { instrument_id: "BIYA", venue_id: "NCM", asset_class: "EQUITY", instrument_kind: "TRADABLE_SECURITY" },
    symbol: "BIYA", company: null, last: 3.01, change_pct: -1.2, volume: 370151, market_session: "AFTER_HOURS",
    session_date: "2026-07-21", as_of: "2026-07-21T21:01:09Z",
    source: { id: "ADMITTED-SHORTSQ-BIYA-BARS-001", provider: "yahoo-chart", kind: "ADMITTED_REPLAY_BARS" },
    row_basis: "RECORDED_1M_BAR", change_basis: "PRIOR_SESSION_CLOSE", volume_basis: "CURRENT_SESSION_CUMULATIVE",
    provenance: { event_id: "bar-1", source_record_id: "biya-1" },
  }],
  unavailable_reason: null, execution_authority: "BLOCKED", not_current_market: true,
};

let context: unknown;
let contextError: boolean;
let pendingContext: Promise<unknown> | null;
let requests: string[];
let client: QueryClient;
let recordedHistory: typeof historyResponse;
let historyError: boolean;
const marketReads = () => requests.filter((path) => path.startsWith("/screener")
  && !path.startsWith("/screener/history") && !path.endsWith("/release"));
const historyReads = () => requests.filter((path) => path.startsWith("/screener/history"));

function LocationProbe() {
  const { pathname, search } = useLocation();
  return <span aria-label="Current URL">{pathname}{search}</span>;
}

function mount(path = "/screener") {
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}>
    <ScreenerEntry />
    <LocationProbe />
  </MemoryRouter></QueryClientProvider>);
}

beforeEach(() => {
  context = currentContext;
  contextError = false;
  pendingContext = null;
  requests = [];
  recordedHistory = historyResponse;
  historyError = false;
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const path = String(input);
    requests.push(path);
    const url = new URL(path, "http://imp.local");
    let payload: unknown;
    if (path === "/context") {
      if (contextError) throw new Error("Context unavailable");
      payload = pendingContext ? await pendingContext : context;
    } else if (path === "/screener/config") payload = config;
    else if (url.pathname === "/screener/history") {
      if (historyError) throw new Error("History unavailable");
      payload = { ...recordedHistory, universe: url.searchParams.get("universe") ?? "US_EQUITIES" };
    } else if (path.startsWith("/screener?")) payload = currentRows;
    else if (path === "/screener/window") payload = windowResponse;
    else if (path.endsWith("/release")) payload = { released: true };
    else throw new Error(`Unexpected request: ${path}`);
    return { ok: true, json: async () => payload };
  }));
});
afterEach(() => {
  client.clear();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("Main Screener session boundary", () => {
  it("keeps the Screener shell mounted without a market request while context is loading", async () => {
    pendingContext = new Promise(() => undefined);
    mount();
    await waitFor(() => expect(requests).toContain("/context"));
    expect(screen.getByRole("heading", { name: "Screener" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(/Verifying authoritative session/);
    expect(screen.queryByText("AAPL")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Export" })).not.toBeInTheDocument();
    expect(marketReads()).toEqual([]);
  });

  it.each(["FIXTURE_REPLAY", "HISTORICAL_CAPTURE", undefined])(
    "withholds current markets and keeps the Screener shell when data mode is %s",
    async (dataMode) => {
      context = { ...replayContext, as_of_context: { ...replayContext.as_of_context, data_mode: dataMode } };
      mount();
      await screen.findByText(/Replay session · Screener boundary/);
      expect(screen.getByRole("heading", { name: "Screener" })).toBeInTheDocument();
      expect(await screen.findByText("BIYA", { selector: ".screener-replay-symbol" })).toBeInTheDocument();
      expect(screen.getByText("$3.01")).toBeInTheDocument();
      expect(screen.getByText("-1.20%")).toBeInTheDocument();
      expect(screen.getByText("Jul 21, 2026")).toBeInTheDocument();
      expect(screen.getByRole("columnheader", { name: "Session volume (cumulative)" })).toBeInTheDocument();
      expect(screen.getByTitle("Name not in recording")).toHaveTextContent("—");
      expect(screen.getByRole("button", { name: "Exit" })).toBeInTheDocument();
      expect(screen.queryByText("AAPL")).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Export" })).not.toBeInTheDocument();
      expect(historyReads()).toHaveLength(1);
      expect(marketReads()).toEqual([]);
    },
  );

  it("shows the recorded-empty reason without borrowing current-market rows", async () => {
    context = replayContext;
    recordedHistory = { ...historyResponse, row_count: 0, rows: [], source: null, unavailable_reason: "NO_BARS_AT_REPLAY_CURSOR" };
    mount();
    await screen.findByText("No recorded Screener rows at this cursor");
    expect(screen.getByText(/No admitted bars are visible at this replay cursor/)).toBeInTheDocument();
    expect(screen.queryByText("AAPL")).not.toBeInTheDocument();
    expect(marketReads()).toEqual([]);
  });

  it("withholds rows when the historical projection fails, then retries it", async () => {
    context = replayContext;
    historyError = true;
    mount();
    await screen.findByText("Historical projection unavailable", {}, { timeout: 3_000 });
    expect(screen.queryByText("BIYA")).not.toBeInTheDocument();
    expect(screen.queryByText("AAPL")).not.toBeInTheDocument();
    expect(marketReads()).toEqual([]);
    historyError = false;
    fireEvent.click(screen.getByRole("button", { name: "Retry historical rows" }));
    await screen.findByText("BIYA", { selector: ".screener-replay-symbol" });
    expect(screen.queryByText("AAPL")).not.toBeInTheDocument();
  });

  it("keeps universe selection and search usable in replay without issuing a market query", async () => {
    context = replayContext;
    mount();
    await screen.findByText(/Replay session · Screener boundary/);
    const universe = screen.getByRole("combobox", { name: "Screener universe" });
    fireEvent.change(universe, { target: { value: "FUTURES" } });
    expect(universe).toHaveValue("FUTURES");
    expect(screen.getByLabelText("Current URL")).toHaveTextContent("universe=FUTURES");
    const search = screen.getByRole("textbox", { name: "Search instruments" });
    fireEvent.change(search, { target: { value: "NVDA" } });
    expect(search).toHaveValue("NVDA");
    expect(screen.getByText("NVDA", { selector: ".screener-replay-scope strong" })).toBeInTheDocument();
    await waitFor(() => expect(historyReads().at(-1)).toContain("search=NVDA"));
    expect(historyReads().at(-1)).toContain("universe=FUTURES");
    expect(marketReads()).toEqual([]);
  });

  it("filters replay rows from the URL and opens the selected recording with Enter", async () => {
    context = replayContext;
    mount("/screener?q=BIYA&universe=US_EQUITIES");
    expect(screen.getByRole("textbox", { name: "Search instruments" })).toHaveValue("BIYA");
    const row = await screen.findByRole("row", { name: /BIYA/ });
    expect(row).toHaveAttribute("tabindex", "0");
    fireEvent.click(row);
    expect(row).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("link", { name: "Open Workspace" })).toHaveAttribute("href", expect.stringContaining("/workspace/BIYA"));
    fireEvent.keyDown(row, { key: "Enter" });
    expect(screen.getByLabelText("Current URL")).toHaveTextContent("/workspace/BIYA?q=BIYA&universe=US_EQUITIES");
    expect(historyReads()).toContain("/screener/history?universe=US_EQUITIES&search=BIYA");
    expect(marketReads()).toEqual([]);
  });

  it("fails closed on context failure, explains the boundary, then retries verification before exposing rows", async () => {
    contextError = true;
    mount();
    await screen.findByText("Session check unavailable");
    expect(screen.getByRole("heading", { name: "Screener" })).toBeInTheDocument();
    expect(marketReads()).toEqual([]);
    contextError = false;
    fireEvent.click(screen.getByRole("button", { name: "Retry session check" }));
    await screen.findByText("AAPL");
    expect(screen.getByRole("button", { name: "Export" })).toBeEnabled();
    expect(marketReads().some((path) => path.startsWith("/screener?"))).toBe(true);
  });

  it("revalidates a fresh cached Live context before exposing cached current rows or export", async () => {
    client.setQueryData(queryKeys.context, currentContext);
    client.setQueryDefaults(queryKeys.context, { staleTime: Infinity });
    client.setQueryData(["main-screener-config"], config);
    client.setQueryData(["main-screener", "US_EQUITIES", "", "volume", true, []], {
      pages: [currentRows], pageParams: [{ offset: 0, resultSet: null }],
    });
    let resolveContext: (value: unknown) => void = () => undefined;
    pendingContext = new Promise((resolve) => { resolveContext = resolve; });
    mount();
    await waitFor(() => expect(requests).toContain("/context"));
    expect(screen.getByRole("status")).toHaveTextContent(/Verifying authoritative session/);
    expect(screen.queryByText("AAPL")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Export" })).not.toBeInTheDocument();
    expect(marketReads()).toEqual([]);
    await act(async () => { resolveContext(replayContext); });
    await screen.findByText(/Replay session · Screener boundary/);
    expect(marketReads()).toEqual([]);
  });

  it("removes current rows immediately when authoritative context changes to replay and stops market polling", async () => {
    mount();
    await screen.findByText("AAPL");
    expect(screen.getByRole("button", { name: "Export" })).toBeEnabled();
    const readsBeforeReplay = marketReads().length;
    context = replayContext;
    await act(async () => { client.setQueryData(queryKeys.context, replayContext); });
    await screen.findByText(/Replay session · Screener boundary/);
    expect(screen.queryByText("AAPL")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Export" })).not.toBeInTheDocument();
    expect(client.getQueryCache().findAll({ queryKey: ["main-screener"] })).not.toHaveLength(0);
    vi.useFakeTimers();
    await act(async () => { await vi.advanceTimersByTimeAsync(125_000); });
    expect(marketReads()).toHaveLength(readsBeforeReplay);
  });

  it("keeps a verified grid mounted across an equivalent context refresh", async () => {
    mount();
    await screen.findByText("AAPL");
    const refreshed = {
      ...currentContext,
      as_of_context: { ...currentContext.as_of_context },
    };
    await act(async () => { client.setQueryData(queryKeys.context, refreshed); });
    expect(screen.getByText("AAPL")).toBeInTheDocument();
    expect(screen.queryByText("Verifying authoritative session")).not.toBeInTheDocument();
  });

  it("removes cached current rows when context revalidation fails", async () => {
    mount();
    await screen.findByText("AAPL");
    contextError = true;
    await act(async () => { await client.invalidateQueries({ queryKey: queryKeys.context }); });
    await screen.findByText("Session check unavailable");
    expect(screen.getByRole("heading", { name: "Screener" })).toBeInTheDocument();
    expect(screen.queryByText("AAPL")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Export" })).not.toBeInTheDocument();
  });
});
