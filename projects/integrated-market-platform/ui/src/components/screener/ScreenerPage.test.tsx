import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { StrictMode } from "react";
import { ScreenerPage, fieldFor } from "./ScreenerPage";
import { RAIL_TAB_KEY } from "./RightRail";

const mocks = vi.hoisted(() => ({
  fetch: vi.fn(), window: vi.fn(), release: vi.fn(), config: vi.fn(), save: vi.fn(), remove: vi.fn(), last: vi.fn(),
  viewSave: vi.fn(), viewDelete: vi.fn(),
  aiRuns: vi.fn(), aiLoop: vi.fn(),
  measure: vi.fn(), download: vi.fn(),
}));
vi.mock("../../api/screenerAi", async (importOriginal) => ({ ...await importOriginal<typeof import("../../api/screenerAi")>(), fetchAiScreenerRuns: mocks.aiRuns,
  fetchAiScreenerPreview: () => Promise.reject(new Error("AI preview not under test")) }));
vi.mock("../../api/screenerReevaluation", async (importOriginal) => ({ ...await importOriginal<typeof import("../../api/screenerReevaluation")>(), reevaluationStatus: mocks.aiLoop }));
vi.mock("../../api/screener", async (importOriginal) => ({
  ...await importOriginal<typeof import("../../api/screener")>(),
  fetchScreener: mocks.fetch,
  fetchScreenerConfig: mocks.config,
  saveScreenerScreen: mocks.save,
  deleteScreenerScreen: mocks.remove,
  saveScreenerView: mocks.viewSave,
  deleteScreenerView: mocks.viewDelete,
  persistLastScreenerConfig: mocks.last,
  persistScreenerPreviewLayout: () => Promise.resolve(),
  updateScreenerWindow: mocks.window,
  releaseScreenerWindow: mocks.release,
  releaseScreenerWindowOnUnload: mocks.release,
}));
// The AI tab's own content is covered by AiScreenerWorkspace.test.tsx; here only where it lives and when it shows.
vi.mock("./screenerCsv", async (importOriginal) => ({ ...await importOriginal<typeof import("./screenerCsv")>(), downloadCsv: mocks.download }));
vi.mock("./ai/AiScreenerWorkspace", () => ({
  default: ({ visible }: { visible: boolean }) => <section aria-label="AI Screener workspace" data-visible={String(visible)} />,
}));
vi.mock("@tanstack/react-virtual", () => ({
  useVirtualizer: ({ count }: { count: number }) => ({
    getVirtualItems: () => Array.from({ length: count }, (_, index) => ({ index, start: index * 34 })),
    getTotalSize: () => count * 34,
    scrollToIndex: vi.fn(),
    measureElement: (node: HTMLElement | null) => mocks.measure(node),
  }),
}));

const field = (value: number | null) => ({ value, source: "FINVIZ_ELITE", state: value === null ? "UNAVAILABLE" : "SNAPSHOT", as_of: "2026-09-25T13:00:00Z" });
const makeRow = (symbol: string, company: string, change: number) => ({
  instrument: { instrument_id: symbol, venue_id: "US_EQUITY", asset_class: "EQUITY" },
  symbol, company, sector: null, industry: null,
  fields: { price: field(12), change_pct: field(change), volume: field(1000),
    rel_volume: field(2), float_shares: field(null), market_cap: field(1000000),
    short_float_pct: field(null), rsi_14: field(60) },
});
const rows = [makeRow("AAPL", "Apple Inc", 2), makeRow("MSFT", "Microsoft Corp", -3)];
const payload = {
  schema_version: "screener/1.0.0", universe: "US_EQUITIES",
  generated_at: "2026-09-25T13:00:00Z", universe_as_of: "2026-09-25T13:00:00Z",
  screener_as_of: "2026-09-25T13:00:00Z", market_session: "REGULAR",
  result_count: 2, source_error: null,
  provider_health: [{ provider: "FINVIZ_ELITE", state: "HEALTHY", reason: null }], rows,
};

// Server-published field capabilities (S6): only CATALOG/SNAPSHOT fields sort the universe.
const caps = (sortable: string[], windowOnly: string[] = []) => Object.fromEntries([
  ...sortable.map((field) => [field, { execution: "SNAPSHOT", sortable: true, filterable: true }]),
  ...windowOnly.map((field) => [field, { execution: "LIVE_WINDOW", sortable: false, filterable: false }]),
]);
const equityViews = {
  Overview: ["symbol", "price", "change_pct", "volume", "rel_volume", "float_shares", "market_cap", "short_float_pct", "bid", "ask", "spread_pct", "rsi_14"],
  Performance: ["symbol", "price", "change_pct", "perf_week", "volume", "rel_volume", "rsi_14", "market_cap"],
  Technical: ["symbol", "price", "change_pct", "rsi_14", "perf_week", "volume", "rel_volume"],
  Volume: ["symbol", "price", "volume", "avg_volume", "rel_volume", "float_shares", "change_pct"],
  "Short Squeeze": ["symbol", "price", "change_pct", "rel_volume", "volume", "float_shares", "short_float_pct", "short_ratio", "bid", "ask", "spread_pct"],
  Fundamentals: ["symbol", "company", "sector", "industry", "market_cap", "eps_ttm", "pe", "fwd_pe", "earnings_date", "recommendation"],
  Custom: ["symbol", "price", "change_pct", "volume"],
};
const equitySpec = { id: "US_EQUITIES", label: "US Equities", asset_class: "EQUITY", instrument_kind: "TRADABLE_SECURITY",
  source: "FINVIZ_ELITE", session_model: "US_EQUITY", default_sort: "volume", default_columns: equityViews.Overview,
  views: equityViews, view_order: Object.keys(equityViews), view_aliases: { Short: "Short Squeeze" }, quote_capability: "US_EQUITY_L1",
  bars_capability: "US_EQUITY_CURRENT_KLINE", panels: ["order_flow", "cvd", "level2", "charts", "futures"],
  fields: caps(["symbol", "company", "price", "change_pct", "volume", "avg_volume", "rel_volume", "float_shares", "market_cap",
    "short_float_pct", "short_ratio", "rsi_14", "eps_ttm", "pe", "fwd_pe", "perf_week"], ["bid", "ask", "spread_pct"]) };
const called = (query: Record<string, unknown>, options: Record<string, unknown> = {}) =>
  [expect.objectContaining(query), expect.objectContaining({ offset: 0 }), expect.objectContaining(options)];

const s5Field = (field: string, label: string, universes: string[], type: "text" | "number" = "text") => ({
  field, label, category: "Contract", type, unit: type === "text" ? "text" : "days",
  operators: type === "text" ? ["eq", "contains"] : ["eq", "lt", "gt"], universes, availability: "CURRENT_METADATA",
});
const s5Config = (saved: unknown[] = []) => ({ schema_version: 2, persistence_available: true,
  catalog: [s5Field("symbol", "Symbol", ["US_EQUITIES", "FUTURES", "US_ETFS"]),
    s5Field("root", "Root", ["FUTURES"]), s5Field("dte", "Days to Expiry", ["FUTURES"], "number"),
    s5Field("exchange", "Exchange", ["FUTURES", "US_ETFS"])],
  universes: [
    { id: "US_EQUITIES", label: "US Equities", asset_class: "EQUITY", instrument_kind: "TRADABLE_SECURITY",
      source: "FINVIZ_ELITE", session_model: "US_EQUITY", default_sort: "volume",
      default_columns: ["symbol", "price", "volume"],
      views: { Overview: ["symbol", "price", "volume"], Technical: ["symbol", "price"], Custom: ["symbol", "price"] },
      quote_capability: "US_EQUITY_L1", bars_capability: "US_EQUITY_CURRENT_KLINE",
      panels: ["order_flow", "cvd", "level2", "charts", "futures"], fields: caps(["symbol", "price", "volume"]) },
    { id: "FUTURES", label: "Futures", asset_class: "FUTURE", instrument_kind: "FUTURE_CONTRACT",
      source: "MOOMOO_OPEND_CONTRACT_CATALOG", session_model: "PROVIDER_STATE", default_sort: "root",
      default_columns: ["symbol", "root", "expiry", "dte"],
      // Server JSON sorts keys; view_order carries the registry order.
      views: { Contract: ["symbol", "root", "expiry", "dte"], Custom: ["symbol", "root"],
        Overview: ["symbol", "root", "expiry", "dte"], Performance: ["symbol", "root"] },
      view_order: ["Overview", "Contract", "Performance", "Custom"],
      quote_capability: "US_FUTURES_QUOTE", bars_capability: "FUTURES_CURRENT_KLINE_UNVERIFIED", panels: [],
      fields: caps(["symbol", "root", "expiry", "dte"]) },
    { id: "US_ETFS", label: "ETFs", asset_class: "ETF_FUND", instrument_kind: "TRADABLE_SECURITY",
      source: "MOOMOO_OPEND_ETF_CATALOG", session_model: "US_EQUITY", default_sort: "symbol",
      default_columns: ["symbol", "company", "exchange"],
      views: { Overview: ["symbol", "company", "exchange"], Performance: ["symbol", "company"],
        Custom: ["symbol", "company"] },
      quote_capability: "US_EQUITY_L1", bars_capability: "US_EQUITY_CURRENT_KLINE",
      panels: ["order_flow", "cvd", "level2", "charts"], fields: caps(["symbol", "company", "exchange"]) },
  ], presets: [], saved, last: null });
const s5Rows = {
  FUTURES: [{ instrument: { instrument_id: "XA01-FUTURE-ESZ26", venue_id: "CME", asset_class: "FUTURE", instrument_kind: "FUTURE_CONTRACT" },
    symbol: "ESZ26", company: "E-mini S&P 500", root: "ES", exchange: "CME", expiry: "2026-12-18", lead: true,
    sector: null, industry: null, fields: { dte: { value: 82, source: "MOOMOO_OPEND", state: "CURRENT_METADATA", as_of: "2026-09-27T12:00:00Z" } } }],
  US_ETFS: [{ instrument: { instrument_id: "XA01-ETF-SPY", venue_id: "NYSE", asset_class: "ETF_FUND", instrument_kind: "TRADABLE_SECURITY" },
    symbol: "SPY", company: "SPDR S&P 500 ETF", exchange: "NYSE", sector: null, industry: null,
    fields: { price: { value: null, source: "MOOMOO_OPEND", state: "UNAVAILABLE", as_of: null } } }],
};

function mockS5(saved: unknown[] = []) {
  mocks.config.mockResolvedValue(s5Config(saved));
  mocks.fetch.mockImplementation(async ({ universe }: { universe: string }) => {
    const selected = universe === "FUTURES" ? s5Rows.FUTURES : universe === "US_ETFS" ? s5Rows.US_ETFS : rows;
    return { ...payload, universe: universe ?? "US_EQUITIES", market_session: universe === "FUTURES" ? "PROVIDER_SPECIFIC" : "REGULAR",
      rows: selected, result_count: selected.length, unfiltered_count: selected.length };
  });
}

function mount(path = "/screener") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}>
    <HistoryBack />
    <Routes><Route path="/screener" element={<ScreenerPage />} /><Route path="/workspace/:symbol" element={<div>Instrument workspace</div>} /></Routes>
  </MemoryRouter></QueryClientProvider>);
}

const rowOf = (symbol: string) => screen.getByText(symbol, { selector: ".screener-symbol strong" }).closest("[role=row]")!;

function HistoryBack() {
  const navigate = useNavigate();
  return <button type="button" onClick={() => navigate(-1)}>Browser back</button>;
}

describe("ScreenerPage", () => {
  beforeEach(() => {
    window.localStorage.removeItem(RAIL_TAB_KEY);
    mocks.config.mockReset().mockResolvedValue({ schema_version: 1, persistence_available: true, universes: [equitySpec],
      catalog: [
        { field: "price", label: "Price", category: "Price & Movement", type: "number", unit: "USD", operators: ["gt", "between"], universes: ["US_EQUITIES"], availability: "SNAPSHOT" },
        { field: "rel_volume", label: "Relative Volume", category: "Volume & Liquidity", type: "number", unit: "ratio", operators: ["gt"], universes: ["US_EQUITIES"], availability: "SNAPSHOT" },
      ], presets: [{ id: "UNUSUAL_VOLUME_DISCOVERY", name: "Unusual Volume", version: "1.0.0", status: "SUPPORTED", reason: null,
        filters: [{ id: "u", field: "rel_volume", operator: "gt", value: 2 }] }], saved: [] });
    mocks.save.mockReset().mockImplementation(async (value) => ({ result: { ...value, id: "user-1", version: 1 }, saved: [{ ...value, id: "user-1", version: 1 }] }));
    mocks.remove.mockReset().mockResolvedValue({ result: true, saved: [] });
    mocks.viewSave.mockReset().mockImplementation(async (value: { id?: string }) => {
      const saved = { ...value, id: value.id ?? "user-view-1", version: 1 };
      return { result: saved, views: [saved] };
    });
    mocks.viewDelete.mockReset().mockResolvedValue({ result: true, views: [] });
    mocks.last.mockReset().mockResolvedValue({ result: {}, saved: [] });
    mocks.fetch.mockReset().mockImplementation(async ({ search }: { search: string }) => ({
      ...payload,
      rows: rows.filter((row) => `${row.symbol} ${row.company}`.toLowerCase().includes(search.toLowerCase())),
      result_count: rows.filter((row) => `${row.symbol} ${row.company}`.toLowerCase().includes(search.toLowerCase())).length,
      market_session: "REGULAR",
    }));
    mocks.window.mockReset().mockResolvedValue({ quotes: {}, active: 0, cap: 32 });
    mocks.release.mockReset().mockResolvedValue({ released: true });
    mocks.measure.mockReset();
    mocks.download.mockReset();
    mocks.aiRuns.mockReset().mockRejectedValue(new Error("AI status not under test"));
    mocks.aiLoop.mockReset().mockRejectedValue(new Error("AI status not under test"));
    vi.stubGlobal("crypto", { randomUUID: () => "abc-123" });
  });

  it("explains a failed config read and retries with every fallback universe available", async () => {
    const config = await mocks.config();
    mocks.config.mockRejectedValue(new Error("config unavailable"));
    mount();
    // The config query retries once (retry: 1, ~1 s default backoff) before it reports the failure,
    // so the button needs that delay plus two renders; 2.5 s was too tight on a loaded CI runner.
    expect(await screen.findByRole("button", { name: "Retry Screener settings" }, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Bonds" })).toBeInTheDocument();
    expect(screen.getByText(/Unknown source/)).toBeInTheDocument();
    mocks.config.mockResolvedValue(config);
    fireEvent.click(screen.getByRole("button", { name: "Retry Screener settings" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Retry Screener settings" })).not.toBeInTheDocument());
  });

  it("keeps the AI status strip under the header, fed by the current scope, and opens the AI Screener from it", async () => {
    mocks.aiRuns.mockResolvedValue({ schema_version: "screener-ai-screener-runs/1.2.0", state: "IDLE", budget: null, active: null, latest: null,
      ai: { state: "AVAILABLE", reason: null, provider_id: "local", model_id: "small", runtime: "LOCAL_MODEL" } });
    mocks.aiLoop.mockResolvedValue({ schema_version: "reevaluation-status/1.0.0", worker_state: "NOT_CONFIGURED", worker_label: "Not configured",
      engine: { state: "AVAILABLE", reason: null, provider_id: "local", model_id: "small", runtime: "LOCAL_MODEL", budget: null }, durability: "DURABLE", paper_execution: "MANUAL_ONLY" });
    mocks.config.mockResolvedValue({ schema_version: 1, persistence_available: true, universes: [{ ...equitySpec, panels: [...equitySpec.panels, "ai_screener"] }], catalog: [], presets: [], saved: [] });
    mount();
    await screen.findByText("AAPL");
    const strip = await screen.findByRole("region", { name: "AI status" });
    await waitFor(() => expect(strip).toHaveTextContent("Idle · no pass since the server started · automatic passes not configured"));
    expect(strip).toHaveTextContent("Local model · no API cost");
    // Always visible: directly under the header, outside the dock, with no panel open.
    expect(document.querySelector(".screener-topline")?.nextElementSibling).toBe(strip);
    expect(screen.queryByRole("region", { name: "Specialist panels" })).toBeNull();
    expect(within(strip).getByRole("button", { name: "Run now" })).toBeEnabled();
    fireEvent.click(within(strip).getByRole("button", { name: "Open" }));
    // Open shows the AI tab of the right rail and moves focus there; the dock stays as it was.
    await waitFor(() => expect(screen.getByRole("tab", { name: "AI" })).toHaveAttribute("aria-selected", "true"));
    await waitFor(() => expect(screen.getByRole("tabpanel", { name: "AI" })).toHaveFocus());
    expect(screen.getByRole("region", { name: "AI Screener workspace" })).toHaveAttribute("data-visible", "true");
    expect(screen.queryByRole("region", { name: "Specialist panels" })).toBeNull();
    // A second Open never closes it.
    fireEvent.click(within(strip).getByRole("button", { name: "Open" }));
    expect(screen.getByRole("tab", { name: "AI" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getAllByRole("region", { name: "AI Screener workspace" })).toHaveLength(1);
  });

  describe("right rail AI tab", () => {
    const aiConfig = () => mocks.config.mockResolvedValue({ schema_version: 1, persistence_available: true,
      universes: [{ ...equitySpec, panels: [...equitySpec.panels, "ai_screener"] }], catalog: [], presets: [], saved: [] });
    beforeEach(() => {
      window.localStorage.removeItem(RAIL_TAB_KEY);
      mocks.aiRuns.mockResolvedValue({ schema_version: "screener-ai-screener-runs/1.2.0", state: "IDLE", budget: null, active: null, latest: null,
        ai: { state: "AVAILABLE", reason: null, provider_id: "local", model_id: "small", runtime: "LOCAL_MODEL" } });
      mocks.aiLoop.mockResolvedValue({ schema_version: "reevaluation-status/1.0.0", worker_state: "NOT_CONFIGURED", worker_label: "Not configured",
        engine: { state: "AVAILABLE", reason: null, provider_id: "local", model_id: "small", runtime: "LOCAL_MODEL", budget: null }, durability: "DURABLE", paper_execution: "MANUAL_ONLY" });
    });

    it("sits beside Quick Preview, needs no selected row, and switches by click and arrow keys", async () => {
      aiConfig();
      mount();
      await screen.findByText("AAPL");
      const tabs = await screen.findByRole("tablist", { name: "Right rail" });
      const preview = within(tabs).getByRole("tab", { name: "Preview" });
      const ai = within(tabs).getByRole("tab", { name: "AI" });
      expect(preview).toHaveAttribute("aria-selected", "true");
      // Loaded on first visit only.
      expect(screen.queryByRole("region", { name: "AI Screener workspace" })).toBeNull();
      fireEvent.click(ai);
      expect(ai).toHaveAttribute("aria-selected", "true");
      expect(await screen.findByRole("region", { name: "AI Screener workspace" })).toHaveAttribute("data-visible", "true");
      expect(screen.getByRole("tabpanel", { name: "AI" })).toBeVisible();
      expect(window.localStorage.getItem(RAIL_TAB_KEY)).toBe("ai");
      fireEvent.keyDown(ai, { key: "ArrowLeft" });
      expect(preview).toHaveAttribute("aria-selected", "true");
      expect(preview).toHaveFocus();
      // Hidden, not unmounted: a run's progress and an open decision survive the switch, and polling stops.
      expect(screen.getByRole("region", { name: "AI Screener workspace", hidden: true })).toHaveAttribute("data-visible", "false");
      fireEvent.keyDown(preview, { key: "End" });
      expect(ai).toHaveAttribute("aria-selected", "true");
      expect(screen.getAllByRole("region", { name: "AI Screener workspace" })).toHaveLength(1);
    });

    it("restores the last tab, and still switches when storage is blocked", async () => {
      aiConfig();
      window.localStorage.setItem(RAIL_TAB_KEY, "ai");
      const first = mount();
      await screen.findByText("AAPL");
      expect(await screen.findByRole("tab", { name: "AI" })).toHaveAttribute("aria-selected", "true");
      first.unmount();
      const read = vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("blocked"); });
      const write = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("blocked"); });
      try {
        mount();
        await screen.findByText("AAPL");
        const ai = await screen.findByRole("tab", { name: "AI" });
        expect(screen.getByRole("tab", { name: "Preview" })).toHaveAttribute("aria-selected", "true");
        fireEvent.click(ai);
        expect(ai).toHaveAttribute("aria-selected", "true");
      } finally { read.mockRestore(); write.mockRestore(); }
    });

    it("has no tabs for a universe without the AI Screener", async () => {
      mount();
      await screen.findByText("AAPL");
      expect(await screen.findByRole("complementary", { name: "Quick preview" })).toBeInTheDocument();
      expect(screen.queryByRole("tablist", { name: "Right rail" })).toBeNull();
    });

    it("closes from its own bar and with Escape on the AI tab", async () => {
      aiConfig();
      mount();
      await screen.findByText("AAPL");
      fireEvent.click(await screen.findByRole("tab", { name: "AI" }));
      const panel = screen.getByRole("tabpanel", { name: "AI" });
      fireEvent.keyDown(panel, { key: "Escape" });
      expect(screen.queryByRole("tablist", { name: "Right rail" })).toBeNull();
      expect(screen.getByRole("grid")).toHaveFocus();
      fireEvent.click(screen.getByRole("button", { name: "Preview" }));
      fireEvent.click(await screen.findByRole("button", { name: "Close right rail" }));
      expect(screen.queryByRole("tablist", { name: "Right rail" })).toBeNull();
    });
  });

  it("marks the rows of the latest pass for this query: the rank it selected and the rows it was shown", async () => {
    const run = (search: string) => ({ schema_version: "screener-ai-screener-run/1.0.0", run_id: "track-1", account_id: "paper", state: "COMPLETED", joined: false,
      scope: { universe: "US_EQUITIES", search, sort: "volume", descending: true, filters: [], view: "Overview", screen: "", result_set: null }, stage: null, stage_order: [], stages: [],
      started_at: "2026-10-07T13:58:00Z", finished_at: "2026-10-07T13:58:12Z", elapsed_ms: 12_000, engine: { provider_id: "local", model_id: "small", runtime: "LOCAL_MODEL" },
      timeout_seconds: 300, typical_latency_ms: null, typical_latency_samples: 0, intake_count: 2, sufficient_count: 1, packet_bytes: 1, result: null, error: null,
      summary: { state: "CURRENT", reason: null, candidate_run_id: "run-1", selected: [{ instrument_id: "MSFT", rank: 1 }], intake: ["AAPL", "MSFT"], reasons: [],
        provider_id: "local", model_id: "small", runtime: "LOCAL_MODEL", valid_until: "2099-01-01T00:00:00Z", limitations: [] } });
    const status = (search: string) => ({ schema_version: "screener-ai-screener-runs/1.2.0", state: "IDLE", budget: null, active: null, latest: run(search),
      ai: { state: "AVAILABLE", reason: null, provider_id: "local", model_id: "small", runtime: "LOCAL_MODEL" } });
    mocks.config.mockResolvedValue({ schema_version: 1, persistence_available: true, universes: [{ ...equitySpec, panels: [...equitySpec.panels, "ai_screener"] }], catalog: [], presets: [], saved: [] });
    mocks.aiRuns.mockResolvedValue(status(""));
    const view = mount();
    // Cells re-render as quotes and marks arrive, so each look reads the table afresh.
    await waitFor(() => expect(screen.getByText("AI 1").closest('[role="row"]')).toHaveTextContent("MSFT"));
    expect(screen.getByText("AI", { selector: ".ai-row-seen" }).closest('[role="row"]')).toHaveTextContent("AAPL");
    expect(screen.getByText("AI 1")).toHaveAttribute("title", expect.stringContaining("A candidate for review, not an instruction to trade."));
    view.unmount();
    // A pass that answered a different Screener query marks nothing here.
    mocks.aiRuns.mockResolvedValue(status("other"));
    mount();
    await screen.findByText("AAPL");
    await waitFor(() => expect(mocks.aiRuns.mock.calls.length).toBeGreaterThan(1));
    await screen.findByText(/Idle · last pass/);
    expect(screen.queryByText("AI 1")).toBeNull();
    expect(document.querySelector(".ai-row-seen")).toBeNull();
  });

  it("shows no AI strip for a universe that does not offer the AI Screener", async () => {
    mount();
    await screen.findByText("AAPL");
    await waitFor(() => expect(screen.queryByRole("region", { name: "AI status" })).toBeNull());
  });

  it("renders real rows, unavailable values, direction, and canonical navigation", async () => {
    mount();
    await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
    expect(screen.getByText("MSFT")).toBeInTheDocument();
    expect(screen.getByText("+2.00%")).toHaveClass("screener-positive");
    expect(screen.getByText("-3.00%")).toHaveClass("screener-negative");
    expect(screen.getAllByText("—").length).toBeGreaterThan(0);
    const priceHeader = () => screen.getByRole("columnheader", { name: /Price/ });
    fireEvent.click(within(priceHeader()).getByRole("button", { name: /^Price/ }));
    await waitFor(() => expect(mocks.fetch).toHaveBeenCalledWith(...called({ search: "", sort: "price", descending: true })));
    fireEvent.click(within(priceHeader()).getByRole("button", { name: /^Price/ }));
    await waitFor(() => expect(mocks.fetch).toHaveBeenCalledWith(...called({ search: "", sort: "price", descending: false })));
    const grid = screen.getByRole("grid");
    fireEvent.keyDown(grid, { key: "ArrowDown" });
    fireEvent.keyDown(grid, { key: "Enter" });
    expect(screen.getByText("Instrument workspace")).toBeInTheDocument();
  });

  it("searches symbol and company and shows an empty result", async () => {
    mount();
    await screen.findByText("AAPL");
    const input = screen.getByRole("textbox", { name: "Search instruments" });
    fireEvent.keyDown(window, { key: "/" });
    expect(input).not.toHaveFocus();
    input.focus();
    fireEvent.change(input, { target: { value: "Microsoft" } });
    await waitFor(() => expect(mocks.fetch).toHaveBeenCalledWith(...called({ search: "Microsoft", sort: "volume", descending: true })));
    fireEvent.change(input, { target: { value: "NO_MATCH" } });
    expect(await screen.findByText("No instruments match this search.")).toBeInTheDocument();
  });

  it("does not display stale bid or ask and starts arrow navigation at the first row", async () => {
    mocks.window.mockResolvedValue({
      quotes: {
        AAPL: {
          state: "STALE", age_ms: 10_000,
          fields: {
            bid: { value: 11.9, source: "MOOMOO", state: "STALE", as_of_ns: 1 },
            ask: { value: 12.1, source: "MOOMOO", state: "STALE", as_of_ns: 1 },
          },
        },
      },
      active: 1, cap: 32,
    });
    mount();
    await screen.findByText("AAPL");
    await waitFor(() => expect(mocks.window).toHaveBeenCalled());
    const grid = screen.getByRole("grid");
    fireEvent.keyDown(grid, { key: "ArrowDown" });
    expect(screen.getByRole("row", { name: /AAPL/ })).toHaveAttribute("aria-selected", "true");
    expect(screen.queryByText("11.90")).not.toBeInTheDocument();
    expect(screen.queryByText("12.10")).not.toBeInTheDocument();
    // The row says its quote is stale; rows without a quote carry no dot.
    expect(await screen.findByRole("img", { name: "Stale quote" })).toHaveAttribute("title", "Stale quote · 10s old");
    expect(screen.getAllByRole("img", { name: /quote/ })).toHaveLength(1);
  });

  it("releases subscriptions after an in-flight window request on unmount", async () => {
    let resolveWindow!: (value: { quotes: Record<string, never>; active: number; cap: number }) => void;
    mocks.window.mockImplementationOnce(() => new Promise((resolve) => { resolveWindow = resolve; }));
    const view = mount();
    await screen.findByText("AAPL");
    await waitFor(() => expect(mocks.window).toHaveBeenCalled());
    view.unmount();
    expect(mocks.release).not.toHaveBeenCalled();
    resolveWindow({ quotes: {}, active: 0, cap: 32 });
    await waitFor(() => expect(mocks.release).toHaveBeenCalledWith("abc123"));
  });

  it("fits the Overview columns beside the default preview at 1600px, so the grid needs no sideways scroll", async () => {
    mount();
    await screen.findByText("AAPL", { selector: ".screener-symbol strong" });
    const width = Number.parseFloat((document.querySelector(".screener-virtual") as HTMLElement).style.width);
    // 1600 wide, less the 400px default rail, its splitter and a thin vertical scrollbar.
    expect(width).toBeLessThanOrEqual(1600 - 400 - 5 - 12);
    // The symbol column stays pinned, so narrower windows scroll with the symbol in view.
    expect(screen.getAllByRole("gridcell")[0]).toHaveStyle({ position: "sticky" });
  });

  it("labels source failure without fixture fallback", async () => {
    mocks.fetch.mockResolvedValueOnce({ ...payload, rows: [], result_count: 0, source_error: "NOT_CONFIGURED" });
    mount();
    expect(await screen.findByRole("alert")).toHaveTextContent("Screener source unavailable");
    expect(screen.getByRole("alert")).toHaveTextContent("Finviz access is not configured");
    // Sprint 3 item 42: a configuration error is fixed in Setup, never by retrying.
    expect(screen.queryByRole("button", { name: "Retry source" })).toBeNull();
    expect(within(screen.getByRole("alert")).getByRole("button", { name: /Enter Finviz token/ })).toBeInTheDocument();
  });

  it("shows a Finviz access denial as unavailable rather than an empty universe", async () => {
    mocks.fetch.mockResolvedValueOnce({
      ...payload, rows: [], result_count: 0, unfiltered_count: 0, result_set_id: null, source_error: "HTTP_401",
      provider_health: [{ provider: "FINVIZ_ELITE", state: "UNAVAILABLE", reason: "HTTP_401" }],
    });
    mount();
    expect(await screen.findByRole("alert")).toHaveTextContent("Screener source unavailable");
    expect(screen.getByRole("alert")).toHaveTextContent("Finviz denied the stored access token");
    expect(screen.queryByText(/No instruments match/)).toBeNull();
    expect(screen.queryByRole("button", { name: "Retry source" })).toBeNull();
    expect(within(screen.getByRole("alert")).getByRole("button", { name: /Enter Finviz token/ })).toBeInTheDocument();
  });

  it("lists built-in screens that cannot run in their own group, each with its reason inline", async () => {
    const reason = "Needs the pre-market gap and a catalyst flag, which the universe snapshot does not carry.";
    mocks.config.mockResolvedValue({ ...(await mocks.config()), presets: [
      { id: "UNUSUAL_VOLUME_DISCOVERY", name: "Unusual Volume", version: "1.0.0", status: "SUPPORTED", reason: null, filters: [{ id: "u", field: "rel_volume", operator: "gt", value: 2 }] },
      { id: "GAP_CATALYST_DISCOVERY", name: "Gap / Catalyst", version: "1.0.0", status: "UNSUPPORTED", reason, filters: [] }] });
    mount();
    await screen.findByText("AAPL");
    fireEvent.click(screen.getByRole("button", { name: /Unsaved Screen/ }));
    const dialog = screen.getByRole("dialog", { name: "Saved screens" });
    expect(within(dialog).getByRole("heading", { name: "Not available yet" })).toBeInTheDocument();
    const gap = within(dialog).getByRole("button", { name: "Gap / Catalyst" });
    expect(gap).toBeDisabled();
    expect(gap).toHaveAccessibleDescription(reason);
    expect(within(dialog).getByText(reason)).toBeVisible();
    expect(dialog).not.toHaveTextContent("· unavailable");
    expect(within(dialog).getByRole("button", { name: "Unusual Volume" })).toBeEnabled();
  });

  it("opens a new Price filter at At least, never Equals", async () => {
    mocks.config.mockResolvedValue({ ...(await mocks.config()), catalog: [{ field: "price", label: "Price", category: "Price & Movement", type: "number",
      unit: "USD", operators: ["eq", "gt", "gte", "lt", "lte", "between"], universes: ["US_EQUITIES"], availability: "SNAPSHOT" }] });
    mount();
    await screen.findByText("AAPL");
    fireEvent.click(screen.getByRole("button", { name: /Add Filter/ }));
    fireEvent.click(within(screen.getByRole("dialog", { name: "Add filter" })).getByRole("button", { name: "Price" }));
    const operator = screen.getByRole("combobox", { name: "Filter operator" }) as HTMLSelectElement;
    expect(operator.value).toBe("gte");
    expect(operator.selectedOptions[0]).toHaveTextContent("At least");
  });

  it("names the session once, the same way in the header, toolbar and footer", async () => {
    mount();
    await screen.findByText("AAPL");
    expect(document.querySelector(".screener-market-badge")).toHaveTextContent(/^Regular session$/);
    const sessions = Array.from(document.querySelectorAll("span[title]")).filter((item) => /^Session /.test(item.textContent ?? ""));
    expect(sessions.map((item) => item.textContent)).toEqual(["Session Regular session", "Session Regular session"]);
    expect(document.body.textContent).not.toMatch(/\bREGULAR\b/);
  });

  it("Futures: the session comes from the visible contracts only, Mixed explains itself, and the lead contract is a Front badge", async () => {
    mockS5();
    mocks.window.mockResolvedValue({ market_session: "MIXED", active: 0, cap: 32, quotes: {
      "XA01-FUTURE-ESZ26": { state: "UNAVAILABLE", reason: "PROVIDER_UNAVAILABLE", fields: {}, session_state: "TRADING" },
      "XA01-FUTURE-NQZ26": { state: "UNAVAILABLE", reason: "PROVIDER_UNAVAILABLE", fields: {}, session_state: "CLOSED" } } });
    mount("/screener?universe=FUTURES");
    await screen.findByText("ESZ26");
    const badge = document.querySelector(".screener-market-badge")!;
    await waitFor(() => expect(badge).toHaveTextContent(/^Mixed sessions$/));
    expect(badge.getAttribute("title")).toContain("Visible contracts: 1 trading · 1 market closed.");
    // The page's universe-wide PROVIDER_SPECIFIC never shows once the window has answered.
    expect(document.body.textContent).not.toMatch(/Per contract|PROVIDER_SPECIFIC|PROVIDER SPECIFIC/);
    const sessions = Array.from(document.querySelectorAll("span[title]")).filter((item) => /^Session /.test(item.textContent ?? ""));
    expect(sessions.map((item) => item.textContent)).toEqual(["Session Mixed sessions", "Session Mixed sessions"]);
    expect(within(rowOf("ESZ26") as HTMLElement).getByText("Front", { selector: ".screener-front-badge" })).toHaveAttribute("title", "Front (lead) contract for its root");
  });

  it("offers Retry for a transient source failure and refreshes on it", async () => {
    mocks.fetch.mockResolvedValueOnce({ ...payload, rows: [], result_count: 0, source_error: "PROVIDER_UNAVAILABLE" });
    mount();
    expect(await screen.findByRole("alert")).toHaveTextContent("could not be refreshed");
    fireEvent.click(screen.getByRole("button", { name: "Retry source" }));
    await waitFor(() => expect(mocks.fetch).toHaveBeenCalledWith(...called({ sort: "volume" }, { refresh: true })));
    await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument(), { timeout: 3_000 });
  });

  it("names an unverifiable ETF classification instead of showing an empty ETF universe", async () => {
    mockS5();
    mocks.fetch.mockImplementation(async ({ universe }: { universe: string }) => ({ ...payload, universe, rows: [],
      result_count: 0, unfiltered_count: 0, result_set_id: null, source_error: "CLASSIFICATION_UNAVAILABLE" }));
    mount("/screener?universe=US_ETFS");
    expect(await screen.findByRole("alert")).toHaveTextContent("ETF membership cannot be verified");
    expect(screen.queryByText("SPY")).not.toBeInTheDocument();
  });

  it("switches views without changing the result query or quote window", async () => {
    mount();
    await screen.findByText("AAPL");
    const calls = mocks.fetch.mock.calls.length;
    const windows = mocks.window.mock.calls.length;
    fireEvent.click(screen.getByRole("tab", { name: "Technical" }));
    expect(screen.getByRole("columnheader", { name: /RSI/ })).toBeInTheDocument();
    expect(mocks.fetch.mock.calls.length).toBe(calls);
    expect(mocks.window.mock.calls.length).toBe(windows);
  });

  it("adds edits and removes a typed filter", async () => {
    mount();
    await screen.findByText("AAPL");
    fireEvent.click(screen.getByRole("button", { name: /Add Filter/ }));
    fireEvent.click(within(screen.getByRole("dialog", { name: "Add filter" })).getByRole("button", { name: "Price" }));
    fireEvent.change(screen.getByLabelText("Filter value"), { target: { value: "10" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply Filter" }));
    await waitFor(() => expect(mocks.fetch).toHaveBeenCalledWith(...called({ sort: "volume", descending: true,
      filters: [expect.objectContaining({ field: "price", operator: "gt", value: 10 })] })));
    fireEvent.click(screen.getByRole("button", { name: /Edit Price/ }));
    fireEvent.change(screen.getByLabelText("Filter value"), { target: { value: "12" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply Filter" }));
    expect(screen.getByText(/Price > \$12/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Remove Price/ }));
    expect(screen.queryByText(/Price > \$12/)).not.toBeInTheDocument();
  });

  it("customizes visible order and pinned columns", async () => {
    mount();
    await screen.findByText("AAPL");
    fireEvent.click(screen.getByRole("button", { name: "Columns" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Price" }));
    expect(screen.queryByRole("columnheader", { name: /Price/ })).not.toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Custom" })).toHaveAttribute("aria-selected", "true");
    fireEvent.click(screen.getByRole("button", { name: "Move Volume up" }));
    fireEvent.click(screen.getByRole("button", { name: "Pin Volume" }));
    expect(screen.getByRole("button", { name: "Unpin Volume" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reset to view default" }));
    expect(screen.getByRole("columnheader", { name: /Price/ })).toBeInTheDocument();
  });

  it("moves focus into the Screens menu and closes popovers on Escape, a press outside, or a second press of the trigger", async () => {
    mount();
    await screen.findByText("AAPL");
    const trigger = screen.getByRole("button", { name: /Unsaved Screen/ });
    fireEvent.click(trigger);
    const menu = screen.getByRole("dialog", { name: "Saved screens" });
    // The list has a search box now, so typing narrows it without pressing Tab first.
    expect(within(menu).getByRole("textbox", { name: "Search screens" })).toHaveFocus();
    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Saved screens" })).toBeNull();
    expect(trigger).toHaveFocus();
    // Escape works with focus still on the trigger (the menu's own key handler never saw it before).
    fireEvent.click(trigger);
    trigger.focus();
    fireEvent.keyDown(trigger, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Saved screens" })).toBeNull();
    // A press on the open trigger toggles it closed instead of closing and reopening.
    fireEvent.click(trigger);
    fireEvent.pointerDown(trigger);
    fireEvent.click(trigger);
    expect(screen.queryByRole("dialog", { name: "Saved screens" })).toBeNull();
    // A press anywhere outside closes it, and focus stays where the user pressed.
    fireEvent.click(screen.getByRole("button", { name: "Columns" }));
    expect(screen.getByRole("dialog", { name: "Configure columns" })).toBeInTheDocument();
    fireEvent.pointerDown(screen.getByRole("grid"));
    expect(screen.queryByRole("dialog", { name: "Configure columns" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "+ Add Filter" }));
    fireEvent.pointerDown(screen.getByRole("dialog", { name: "Add filter" }));
    expect(screen.getByRole("dialog", { name: "Add filter" })).toBeInTheDocument();
    fireEvent.pointerDown(document.body);
    expect(screen.queryByRole("dialog", { name: "Add filter" })).toBeNull();
    // Picking a screen closes the menu and returns focus to its trigger.
    fireEvent.click(trigger);
    fireEvent.click(within(screen.getByRole("dialog", { name: "Saved screens" })).getByRole("button", { name: "Unusual Volume" }));
    expect(screen.queryByRole("dialog", { name: "Saved screens" })).toBeNull();
    expect(screen.getByRole("button", { name: /Unusual Volume ▾/ })).toHaveFocus();
  });

  it("closes an open popover on Escape without also clearing the grid selection", async () => {
    mount();
    await screen.findByText("AAPL");
    const grid = screen.getByRole("grid");
    fireEvent.keyDown(grid, { key: "ArrowDown" });
    expect(rowOf("AAPL")).toHaveAttribute("aria-selected", "true");
    fireEvent.click(screen.getByRole("button", { name: "Columns" }));
    grid.focus();
    fireEvent.keyDown(grid, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Configure columns" })).toBeNull();
    expect(rowOf("AAPL")).toHaveAttribute("aria-selected", "true");
  });

  it("names non-sortable headers by their column and gives the reason as their description", async () => {
    mount();
    await screen.findByText("AAPL");
    const bid = screen.getByRole("columnheader", { name: /^Bid/ });
    expect(bid).not.toHaveAttribute("title");
    expect(bid).toHaveAccessibleDescription("Current quotes for visible rows only; not sortable across the universe");
    expect(screen.getByRole("columnheader", { name: /^Price/ })).not.toHaveAccessibleDescription();
  });

  it("never leaves the Screener on a repeated click or double click of the selected row", async () => {
    mount();
    await screen.findByText("AAPL");
    const row = rowOf("AAPL")!;
    fireEvent.click(row);
    fireEvent.click(row);
    fireEvent.doubleClick(row);
    expect(screen.queryByText("Instrument workspace")).toBeNull();
    expect(row).toHaveAttribute("aria-selected", "true");
  });

  it("returns to the opened row after browser Back", async () => {
    mount();
    await screen.findByText("AAPL");
    const grid = screen.getByRole("grid");
    fireEvent.keyDown(grid, { key: "ArrowDown" });
    fireEvent.keyDown(grid, { key: "ArrowDown" });
    fireEvent.keyDown(grid, { key: "Enter" });
    expect(await screen.findByText("Instrument workspace")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Browser back" }));
    await screen.findByText("MSFT", { selector: ".screener-symbol strong" });
    await waitFor(() => expect(mocks.fetch).toHaveBeenCalled());
    await waitFor(() => expect(rowOf("MSFT")).toHaveAttribute("aria-selected", "true"));
    expect(rowOf("AAPL")).toHaveAttribute("aria-selected", "false");
  });

  it("shows a row's freshness as one short word and keeps the full detail in its name and tooltip", async () => {
    const evidence = { capability: "quote", source: "Finviz Elite", delivery_mode: "PUBLICATION_BASED", freshness_status: "UNKNOWN",
      decision_admissibility: "DEGRADED", eligible_for_current_decision: false, eligible_for_reference: true, basis: "SNAPSHOT_TIME",
      as_of: "2026-09-25T13:00:00Z", received_at: null, fetched_at: null, age_ms: null, stale_after_ms: null, policy: "quote/v1",
      policy_version: "v1", evaluated_at: "2026-09-25T13:00:01Z", valid_until: null, reason_codes: ["NO_PROVIDER_CLOCK"] };
    mocks.fetch.mockResolvedValue({ ...payload, rows: [{ ...rows[0], decision_inputs: [evidence] }], result_count: 1 });
    mount();
    await screen.findByText("AAPL");
    const badge = document.querySelector(".screener-row-freshness")!;
    // Sprint 3 item 27: words on the badge and in its name; the tooltip reads in words, then lists the raw codes.
    expect(badge).toHaveTextContent(/^freshness unknown$/);
    expect(badge).toHaveAttribute("aria-label", "published · freshness unknown");
    expect(badge).toHaveAttribute("title", expect.stringContaining("published · freshness unknown · Finviz Elite · snapshot time"));
    expect(badge).toHaveAttribute("title", expect.stringContaining("Codes: PUBLICATION_BASED, UNKNOWN, SNAPSHOT_TIME, DEGRADED, NO_PROVIDER_CLOCK"));
  });

  it("shows the slash shortcut beside the search placeholder", async () => {
    mount();
    await screen.findByText("AAPL");
    const search = screen.getByRole("textbox", { name: "Search instruments" });
    expect(search).toHaveAttribute("placeholder", "Search symbol or name");
    expect(search.closest("label")?.querySelector("kbd")).toHaveTextContent("/");
  });

  it("loads a built-in preset and saves edits as a personal screen", async () => {
    mount();
    await screen.findByText("AAPL");
    fireEvent.click(screen.getByRole("button", { name: /Unsaved Screen/ }));
    fireEvent.click(screen.getByRole("button", { name: "Unusual Volume" }));
    await waitFor(() => expect(mocks.fetch).toHaveBeenCalledWith(...called({ sort: "volume",
      filters: [expect.objectContaining({ field: "rel_volume", value: 2 })] })));
    expect(screen.getByRole("button", { name: /Unusual Volume ▾/ })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Edit Relative Volume/ }));
    fireEvent.change(screen.getByLabelText("Filter value"), { target: { value: "3" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply Filter" }));
    expect(screen.getByRole("button", { name: /Unusual Volume \*/ })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    fireEvent.change(screen.getByLabelText("Screen name"), { target: { value: "My Volume" } });
    fireEvent.click(screen.getByRole("dialog", { name: "Save screen" }).querySelector("button.screener-primary")!);
    await waitFor(() => expect(mocks.save).toHaveBeenCalledWith(expect.objectContaining({ name: "My Volume", filters: [expect.objectContaining({ value: 3 })] })));
    expect(screen.getByRole("button", { name: /My Volume/ })).toBeInTheDocument();
  });

  it("restores the unsaved screen when browser history leaves a preset", async () => {
    mount();
    await screen.findByText("AAPL");
    fireEvent.click(screen.getByRole("button", { name: /Unsaved Screen/ }));
    fireEvent.click(screen.getByRole("button", { name: "Unusual Volume" }));
    await screen.findByRole("button", { name: /Edit Relative Volume/ });
    fireEvent.click(screen.getByRole("button", { name: "Browser back" }));
    await waitFor(() => expect(screen.getByRole("button", { name: /Unsaved Screen/ })).toBeInTheDocument());
    expect(screen.queryByRole("button", { name: /Edit Relative Volume/ })).not.toBeInTheDocument();
  });

  it("restores explicit URL search and view", async () => {
    mount("/screener?q=Apple&view=Technical&sort=price&dir=asc");
    await screen.findByText("AAPL");
    expect(screen.getByRole("textbox", { name: "Search instruments" })).toHaveValue("Apple");
    expect(screen.getByRole("tab", { name: "Technical" })).toHaveAttribute("aria-selected", "true");
    expect(mocks.fetch).toHaveBeenCalledWith(...called({ search: "Apple", sort: "price", descending: false }));
  });

  it("opens the S8 view with registry columns and no selected-only filters", async () => {
    mount();
    await screen.findByText("AAPL");
    fireEvent.click(screen.getByRole("tab", { name: "Short Squeeze" }));
    expect(screen.getByRole("tab", { name: "Short Squeeze" })).toHaveAttribute("aria-selected", "true");
    fireEvent.click(screen.getByRole("button", { name: "Columns" }));
    expect(screen.getByRole("checkbox", { name: /Short Float/ })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: /Short Ratio/ })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: /Bid/ })).toBeChecked();
    expect(screen.queryByRole("checkbox", { name: /Borrow Fee/ })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Add Filter/ }));
    expect(screen.queryByRole("button", { name: /Borrow Fee/ })).toBeNull();
  });

  it("restores legacy Short links as Short Squeeze", async () => {
    mount("/screener?view=Short");
    await screen.findByText("AAPL");
    expect(screen.getByRole("tab", { name: "Short Squeeze" })).toHaveAttribute("aria-selected", "true");
    expect(screen.queryByRole("tab", { name: "Short" })).toBeNull();
    expect(screen.getByRole("columnheader", { name: /Short Ratio/ })).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: /Mkt Cap/ })).toBeNull();
  });

  it("lets a direct Short Squeeze link override Last Used columns", async () => {
    const last = { id: "last", version: 2, name: "Last Used", universe: "US_EQUITIES", filters: [], view: "Overview",
      sort: { field: "volume", descending: true }, columns: { visible: equityViews.Overview, order: equityViews.Overview,
        widths: {}, pinned: ["symbol"] } };
    mocks.config.mockResolvedValue({ schema_version: 2, persistence_available: true, universes: [equitySpec], catalog: [], presets: [], saved: [], last });
    mount("/screener?view=Short");
    await screen.findByText("AAPL");
    await waitFor(() => expect(screen.getByRole("columnheader", { name: /Short Ratio/ })).toBeInTheDocument());
    expect(screen.queryByRole("columnheader", { name: /Mkt Cap/ })).toBeNull();
  });

  it("restores legacy saved screens as Short Squeeze", async () => {
    const saved = { id: "legacy-short", version: 2, name: "My old short screen", universe: "US_EQUITIES", filters: [], view: "Short",
      sort: { field: "volume", descending: true }, columns: { visible: equityViews["Short Squeeze"], order: equityViews["Short Squeeze"], widths: {}, pinned: ["symbol"] } };
    mocks.config.mockResolvedValue({ schema_version: 2, persistence_available: true, universes: [equitySpec], catalog: [], presets: [], saved: [saved], last: null });
    mount("/screener?screen=legacy-short");
    await screen.findByText("AAPL");
    await waitFor(() => expect(screen.getByRole("tab", { name: "Short Squeeze" })).toHaveAttribute("aria-selected", "true"));
  });

  it("ignores an unsupported sort in a direct link", async () => {
    mount("/screener?sort=sector");
    await screen.findByText("AAPL");
    expect(mocks.fetch).toHaveBeenCalledWith(...called({ search: "", sort: "volume", descending: true }));
  });

  it("resizes a column by one keyboard step under StrictMode", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<StrictMode><QueryClientProvider client={client}><MemoryRouter initialEntries={["/screener"]}>
      <Routes><Route path="/screener" element={<ScreenerPage />} /></Routes>
    </MemoryRouter></QueryClientProvider></StrictMode>);
    await screen.findByText("AAPL");
    const handle = screen.getByRole("separator", { name: "Resize RVOL" });
    const before = Number(handle.getAttribute("aria-valuenow"));
    fireEvent.keyDown(handle, { key: "ArrowRight" });
    expect(Number(screen.getByRole("separator", { name: "Resize RVOL" }).getAttribute("aria-valuenow"))).toBe(before + 10);
  });

  it("restores Futures from a URL and reconciles views, filters, rows, and quote subscriptions", async () => {
    mockS5();
    mount("/screener?universe=FUTURES");
    await waitFor(() => expect(screen.getByText("ESZ26")).toBeInTheDocument());
    expect(screen.getByRole("grid", { name: "Futures screener" })).toBeInTheDocument();
    expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual(["Overview", "Contract", "Performance", "Custom", "News"]);
    expect(screen.queryByRole("tab", { name: "Fundamentals" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Add Filter/ }));
    expect(within(screen.getByRole("dialog", { name: "Add filter" })).getByRole("button", { name: "Root" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Price" })).not.toBeInTheDocument();
    fireEvent.change(screen.getByRole("combobox", { name: "Screener universe" }), { target: { value: "US_ETFS" } });
    await waitFor(() => expect(screen.getByText("SPY")).toBeInTheDocument());
    expect(screen.getByRole("grid", { name: "ETFs screener" })).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Contract" })).not.toBeInTheDocument();
    await waitFor(() => expect(mocks.release).toHaveBeenCalledWith("abc123"));
    fireEvent.click(screen.getByRole("button", { name: "Browser back" }));
    await waitFor(() => expect(screen.getByText("ESZ26")).toBeInTheDocument());
  });

  it("names Futures entitlement only when the provider refused on entitlement", async () => {
    mockS5();
    mocks.window.mockResolvedValue({ market_session: "CLOSED", active: 0, cap: 32, quotes: {
      "XA01-FUTURE-ESZ26": { state: "UNAVAILABLE", reason: "PROVIDER_UNAVAILABLE", fields: {}, session_state: "CLOSED" } } });
    const { unmount } = mount("/screener?universe=FUTURES");
    await screen.findByText("ESZ26");
    await waitFor(() => expect(screen.getByText("Quotes unavailable")).toBeInTheDocument());
    expect(screen.queryByText(/entitlement required/)).not.toBeInTheDocument();
    unmount();
    mocks.window.mockResolvedValue({ market_session: "CLOSED", active: 0, cap: 32, quotes: {
      "XA01-FUTURE-ESZ26": { state: "UNAVAILABLE", reason: "MOOMOO_QUOTE_NOT_ENTITLED", fields: {}, session_state: "CLOSED" } } });
    mount("/screener?universe=FUTURES");
    await waitFor(() => expect(screen.getByText("Quotes unavailable · entitlement required")).toBeInTheDocument());
  });

  it("loads a saved Futures screen into its own universe", async () => {
    const saved = { id: "user-futures", version: 2, name: "Quarterly contracts", universe: "FUTURES",
      filters: [{ id: "dte", field: "dte", operator: "lt", value: 90 }], view: "Contract",
      sort: { field: "root", descending: false },
      columns: { visible: ["symbol", "root", "expiry", "dte"], order: ["symbol", "root", "expiry", "dte"],
        widths: {}, pinned: ["symbol"] } };
    mockS5([saved]);
    mount();
    await screen.findByText("AAPL");
    fireEvent.click(screen.getByRole("button", { name: /Unsaved Screen/ }));
    expect(screen.getByRole("button", { name: "Quarterly contracts · Futures" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Quarterly contracts · Futures" }));
    await waitFor(() => expect(screen.getByText("ESZ26")).toBeInTheDocument());
    expect(screen.getByRole("combobox", { name: "Screener universe" })).toHaveValue("FUTURES");
    await waitFor(() => expect(screen.getByRole("tab", { name: "Contract" })).toHaveAttribute("aria-selected", "true"));
    expect(screen.getByRole("button", { name: /Edit Days to Expiry/ })).toBeInTheDocument();
    expect(mocks.fetch).toHaveBeenCalledWith(...called({ universe: "FUTURES", sort: "root", descending: false,
      filters: [expect.objectContaining({ field: "dte", value: 90 })] }));
  });  it("asks before deleting a saved screen, and deletes only after the confirmation", async () => {
    const saved = { id: "user-9", version: 2, name: "My volume", universe: "US_EQUITIES", filters: [], view: "Overview",
      sort: { field: "volume", descending: true },
      columns: { visible: equityViews.Overview, order: equityViews.Overview, widths: {}, pinned: ["symbol"] } };
    mocks.config.mockResolvedValue({ ...(await mocks.config()), saved: [saved] });
    mount("/screener?screen=user-9");
    await screen.findByText("AAPL");
    fireEvent.click(screen.getByRole("button", { name: /My volume/ }));
    const menu = screen.getByRole("dialog", { name: "Saved screens" });
    fireEvent.click(within(menu).getByRole("button", { name: "Delete" }));
    expect(within(menu).getByRole("group", { name: "Delete My volume" })).toBeInTheDocument();
    fireEvent.click(within(menu).getByRole("button", { name: "Keep screen" }));
    expect(mocks.remove).not.toHaveBeenCalled();
    expect(within(menu).queryByRole("group", { name: "Delete My volume" })).toBeNull();
    fireEvent.click(within(menu).getByRole("button", { name: "Delete" }));
    fireEvent.click(within(menu).getByRole("button", { name: "Delete screen" }));
    await waitFor(() => expect(mocks.remove).toHaveBeenCalledTimes(1));
    expect(mocks.remove).toHaveBeenCalledWith("user-9");
  });

  it("traps focus in the Save dialog, and a press on the backdrop cancels", async () => {
    mount();
    await screen.findByText("AAPL");
    const trigger = screen.getByRole("button", { name: "Save" });
    trigger.focus();
    fireEvent.click(trigger);
    const dialog = screen.getByRole("dialog", { name: "Save screen" });
    const name = within(dialog).getByLabelText("Screen name");
    await waitFor(() => expect(name).toHaveFocus());
    within(dialog).getByRole("button", { name: "Save" }).focus();
    fireEvent.keyDown(dialog, { key: "Tab" });
    expect(name).toHaveFocus();
    fireEvent.pointerDown(document.querySelector(".screener-modal-backdrop")!);
    expect(screen.queryByRole("dialog", { name: "Save screen" })).toBeNull();
    expect(trigger).toHaveFocus();
  });

  it("names the server's reason when a screen save is rejected", async () => {
    mocks.save.mockRejectedValue(Object.assign(new Error("SCREEN_NOT_FOUND"), { name: "ApiRequestError", code: "SCREENER_CONFIG_INVALID" }));
    mount();
    await screen.findByText("AAPL");
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    fireEvent.change(screen.getByLabelText("Screen name"), { target: { value: "Gone" } });
    fireEvent.click(within(screen.getByRole("dialog", { name: "Save screen" })).getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("That screen no longer exists");
  });

  it("explains an invalid filter range instead of silently ignoring Apply", async () => {
    mocks.config.mockResolvedValue({ ...(await mocks.config()), catalog: [{ field: "price", label: "Price", category: "Price & Movement", type: "number",
      unit: "USD", operators: ["between"], universes: ["US_EQUITIES"], availability: "SNAPSHOT" }] });
    mount();
    await screen.findByText("AAPL");
    fireEvent.click(screen.getByRole("button", { name: /Add Filter/ }));
    fireEvent.click(within(screen.getByRole("dialog", { name: "Add filter" })).getByRole("button", { name: "Price" }));
    fireEvent.change(screen.getByLabelText("Filter value"), { target: { value: "10" } });
    fireEvent.change(screen.getByLabelText("Filter maximum"), { target: { value: "5" } });
    expect(screen.getByRole("alert")).toHaveTextContent("The maximum must be at least the minimum.");
    const calls = mocks.fetch.mock.calls.length;
    fireEvent.click(screen.getByRole("button", { name: "Apply Filter" }));
    expect(screen.getByRole("dialog", { name: "Edit filter" })).toBeInTheDocument();
    expect(mocks.fetch.mock.calls.length).toBe(calls);
  });

  it("keeps the sort control and the resize handle as separate controls on a header", async () => {
    mount();
    await screen.findByText("AAPL");
    const header = screen.getByRole("columnheader", { name: /Price/ });
    const sort = within(header).getByRole("button", { name: "Price" });
    // Filtering is a third, sibling control on the same header.
    expect(within(header).getByRole("button", { name: "Filter by Price" })).toBeInTheDocument();
    const handle = within(header).getByRole("separator", { name: "Resize Price" });
    expect(sort).not.toContainElement(handle);
    fireEvent.click(sort);
    await waitFor(() => expect(mocks.fetch).toHaveBeenCalledWith(...called({ search: "", sort: "price", descending: true })));
  });

  it("searches saved screens and built-ins, and says when nothing matches", async () => {
    const us = { id: "user-9", version: 2, name: "My volume", universe: "US_EQUITIES", filters: [], view: "Overview",
      sort: { field: "volume", descending: true },
      columns: { visible: ["symbol", "price", "volume"], order: ["symbol", "price", "volume"], widths: {}, pinned: ["symbol"] } };
    const futures = { ...us, id: "user-10", name: "Quarterly contracts", universe: "FUTURES", view: "Contract",
      sort: { field: "root", descending: false },
      columns: { visible: ["symbol", "root", "expiry", "dte"], order: ["symbol", "root", "expiry", "dte"], widths: {}, pinned: ["symbol"] } };
    mocks.config.mockResolvedValue({ ...(await mocks.config()), saved: [us, futures] });
    mount();
    await screen.findByText("AAPL");
    fireEvent.click(screen.getByRole("button", { name: /Unsaved Screen/ }));
    const menu = screen.getByRole("dialog", { name: "Saved screens" });
    const search = within(menu).getByRole("textbox", { name: "Search screens" });
    expect(search).toHaveFocus();
    fireEvent.change(search, { target: { value: "quarter" } });
    expect(within(menu).getByRole("button", { name: "Quarterly contracts · FUTURES" })).toBeInTheDocument();
    expect(within(menu).queryByRole("button", { name: "My volume · US Equities" })).toBeNull();
    // Built-ins narrow too, so a search never claims a screen exists that is filtered out.
    expect(within(menu).queryByRole("button", { name: "Unusual Volume" })).toBeNull();
    fireEvent.change(search, { target: { value: "nothing matches" } });
    expect(within(menu).getByText("No screens match this search")).toBeInTheDocument();
  });

  it("duplicates a saved screen from its stored definition, not the edited grid", async () => {
    const saved = { id: "user-9", version: 2, name: "My volume", universe: "US_EQUITIES", filters: [], view: "Overview",
      sort: { field: "volume", descending: true },
      columns: { visible: ["symbol", "price", "volume"], order: ["symbol", "price", "volume"], widths: {}, pinned: ["symbol"] } };
    mocks.config.mockResolvedValue({ ...(await mocks.config()), saved: [saved] });
    mount("/screener?screen=user-9");
    await screen.findByText("AAPL");
    // Edit the grid without saving: the copy must still be the screen as it was stored.
    fireEvent.click(screen.getByRole("button", { name: "Columns" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Volume" }));
    fireEvent.click(screen.getByRole("button", { name: "Columns" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Configure columns" })).toBeNull());
    fireEvent.click(screen.getByRole("button", { name: /My volume/ }));
    fireEvent.click(within(screen.getByRole("dialog", { name: "Saved screens" })).getByRole("button", { name: "Duplicate" }));
    await waitFor(() => expect(mocks.save).toHaveBeenCalledWith(expect.objectContaining({
      name: "My volume copy", universe: "US_EQUITIES", view: "Overview", columns: saved.columns,
    })));
  });

  it("saves the current columns as a named view, then renames and deletes it", async () => {
    mount();
    await screen.findByText("AAPL");
    fireEvent.click(screen.getByRole("button", { name: "Columns" }));
    const columns = screen.getByRole("dialog", { name: "Configure columns" });
    fireEvent.change(within(columns).getByRole("textbox", { name: "View name" }), { target: { value: "Liquid" } });
    fireEvent.click(within(columns).getByRole("button", { name: "Save view" }));
    await waitFor(() => expect(mocks.viewSave).toHaveBeenCalledWith(expect.objectContaining({
      name: "Liquid", universe: "US_EQUITIES", columns: expect.arrayContaining(["symbol", "price"]),
    })));
    // Creating a view must not send an id: a generated one is what makes it a new view.
    expect(mocks.viewSave.mock.calls[0][0]).not.toHaveProperty("id");
    // The saved view is offered beside the registry's own views.
    expect(await screen.findByRole("tab", { name: "Liquid" })).toBeInTheDocument();
    fireEvent.click(within(columns).getByRole("button", { name: "Rename view Liquid" }));
    const name = within(columns).getByRole("textbox", { name: "View name" });
    expect(name).toHaveValue("Liquid");
    fireEvent.change(name, { target: { value: "Liquid movers" } });
    fireEvent.click(within(columns).getByRole("button", { name: "Save new name" }));
    await waitFor(() => expect(mocks.viewSave).toHaveBeenLastCalledWith(expect.objectContaining({ id: "user-view-1", name: "Liquid movers" })));
    expect(await screen.findByRole("tab", { name: "Liquid movers" })).toBeInTheDocument();
    fireEvent.click(within(columns).getByRole("button", { name: "Delete view Liquid movers" }));
    await waitFor(() => expect(mocks.viewDelete).toHaveBeenCalledWith("user-view-1"));
    await waitFor(() => expect(screen.queryByRole("tab", { name: "Liquid movers" })).toBeNull());
  });

  it("offers a way out of an empty result and lists the rules that produced it", async () => {
    mount();
    await screen.findByText("AAPL");
    fireEvent.click(screen.getByRole("button", { name: /Add Filter/ }));
    fireEvent.click(within(screen.getByRole("dialog", { name: "Add filter" })).getByRole("button", { name: "Price" }));
    fireEvent.change(screen.getByLabelText("Filter value"), { target: { value: "10" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply Filter" }));
    expect(screen.getByRole("button", { name: /Add Filter \(1\)/ })).toBeInTheDocument();
    fireEvent.change(screen.getByRole("textbox", { name: "Search instruments" }), { target: { value: "NO_MATCH" } });
    expect(await screen.findByText("No instruments match these filters and this search.")).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Active filters" })).toHaveTextContent("Price");
    fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(await screen.findByText("No instruments match this search.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Clear search" }));
    await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
  });

  it("disables, duplicates and counts filter rules without changing their text", async () => {
    mocks.fetch.mockImplementation(async (query: { filters: { field: string; value: number }[] }) => {
      const minimum = query.filters.find((rule) => rule.field === "price")?.value;
      const shown = minimum === undefined ? rows : rows.filter((row) => (row.fields.price.value ?? 0) >= minimum);
      return { ...payload, rows: shown, result_count: shown.length, unfiltered_count: rows.length };
    });
    mount();
    await screen.findByText("AAPL");
    fireEvent.click(screen.getByRole("button", { name: /Add Filter/ }));
    fireEvent.click(within(screen.getByRole("dialog", { name: "Add filter" })).getByRole("button", { name: "Price" }));
    fireEvent.change(screen.getByLabelText("Filter value"), { target: { value: "12.5" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply Filter" }));
    await waitFor(() => expect(screen.queryByText("AAPL")).toBeNull());
    expect(screen.getByRole("button", { name: /Add Filter \(1\)/ })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Disable Price" }));
    // The disabled rule leaves the query, so the unfiltered result comes back from the cache.
    await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
    // It stays in the list, so it can be enabled again.
    fireEvent.click(screen.getByRole("button", { name: "Enable Price" }));
    await waitFor(() => expect(screen.queryByText("AAPL")).toBeNull());
    const applied = () => (mocks.fetch.mock.calls.at(-1)![0] as { filters: unknown[] }).filters.length;
    fireEvent.click(screen.getByRole("button", { name: "Duplicate Price" }));
    await waitFor(() => expect(applied()).toBe(2));
    expect(screen.getByRole("button", { name: /Add Filter \(2\)/ })).toBeInTheDocument();
  });

  it("says a kept search survived a universe switch and offers to clear it", async () => {
    mockS5();
    mount("/screener?q=AAPL");
    await screen.findByText("AAPL");
    fireEvent.change(screen.getByRole("combobox", { name: "Screener universe" }), { target: { value: "US_ETFS" } });
    const notice = (await screen.findByText(/was kept\./)).closest(".screener-filter-notice")!;
    expect(notice).toHaveTextContent("Your search \u201cAAPL\u201d was kept.");
    fireEvent.click(within(notice as HTMLElement).getByRole("button", { name: "Clear search" }));
    await waitFor(() => expect(screen.getByRole("textbox", { name: "Search instruments" })).toHaveValue(""));
  });

  it("exposes column indices, the active row and the settled result count", async () => {
    mockS5();
    mount();
    const grid = await screen.findByRole("grid");
    await screen.findByText("AAPL");
    expect(grid).toHaveAttribute("aria-colcount");
    expect(Number(grid.getAttribute("aria-colcount"))).toBeGreaterThan(0);
    const first = rowOf("AAPL");
    expect(first.querySelector("[role=gridcell]")).toHaveAttribute("aria-colindex", "1");
    fireEvent.keyDown(grid, { key: "ArrowDown" });
    expect(grid).toHaveAttribute("aria-activedescendant", "screener-row-AAPL");
    await waitFor(() => expect(screen.getAllByText("2 results")
      .some((node) => node.getAttribute("role") === "status")).toBe(true));
  });

  it("moves by page and boundary, and jumps to a typed symbol prefix", async () => {
    mockS5();
    mount();
    const grid = await screen.findByRole("grid");
    await screen.findByText("AAPL");
    fireEvent.keyDown(grid, { key: "End" });
    expect(rowOf("MSFT")).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(grid, { key: "Home" });
    expect(rowOf("AAPL")).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(grid, { key: "PageDown" });
    expect(rowOf("MSFT")).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(grid, { key: "m" });
    expect(rowOf("MSFT")).toHaveAttribute("aria-selected", "true");
  });

  it("gathers rows with Shift and exports only the gathered rows", async () => {
    mockS5();
    mount();
    await screen.findByText("AAPL");
    fireEvent.click(rowOf("AAPL"));
    fireEvent.click(rowOf("MSFT"), { shiftKey: true });
    await waitFor(() => expect(screen.getByText("2 selected")).toBeInTheDocument());
    expect(screen.getByRole("button", { name: /Export/ })).toHaveAttribute("title", "Export 2 selected rows as CSV");
    expect(rowOf("AAPL")).toHaveAttribute("aria-selected", "true");
    expect(rowOf("MSFT")).toHaveAttribute("aria-selected", "true");
  });

  it("keeps a comfortable density across reloads and applies it to the rows", async () => {
    mockS5();
    mount();
    await screen.findByText("AAPL");
    fireEvent.change(screen.getByRole("combobox", { name: "Row density" }), { target: { value: "comfortable" } });
    await waitFor(() => expect(rowOf("AAPL").style.height).toBe("44px"));
    expect(window.localStorage.getItem("imp.screener.density")).toBe("comfortable");
    // Leave the stored preference as it was found, so later mounts keep the compact row height.
    fireEvent.change(screen.getByRole("combobox", { name: "Row density" }), { target: { value: "compact" } });
    expect(window.localStorage.getItem("imp.screener.density")).toBe("compact");
  });

  it("raises rows to the touch height on a coarse pointer, whatever density is stored", async () => {
    vi.stubGlobal("matchMedia", vi.fn(() => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })));
    try {
      mockS5();
      mount();
      await screen.findByText("AAPL");
      await waitFor(() => expect(rowOf("AAPL").style.height).toBe("44px"));
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("opens the command palette with Alt+K and runs the filtered command", async () => {
    mockS5(); mount(); await screen.findByText("AAPL");
    fireEvent.keyDown(window, { key: "k", altKey: true });
    expect(await screen.findByRole("dialog", { name: "Screener commands" })).toBeInTheDocument();
    const search = screen.getByRole("combobox", { name: "Search commands" });
    fireEvent.change(search, { target: { value: "column" } });
    expect(screen.getByRole("option", { name: /Open columns/ })).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(search, { key: "Enter" });
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Screener commands" })).not.toBeInTheDocument());
    expect(screen.getByRole("dialog", { name: "Configure columns" })).toBeInTheDocument();
  });

  it("moves through the palette with the arrow keys and restores focus on Escape", async () => {
    mockS5(); mount(); await screen.findByText("AAPL");
    const grid = screen.getByRole("grid", { name: /US equity screener/ });
    grid.focus();
    fireEvent.keyDown(window, { key: "k", altKey: true });
    const search = screen.getByRole("combobox", { name: "Search commands" });
    // Scope to the dialog: the toolbar's selects also expose listbox options.
    const dialog = screen.getByRole("dialog", { name: "Screener commands" });
    const options = [...dialog.querySelectorAll<HTMLElement>('[role="option"]')];
    expect(options[0]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(search, { key: "ArrowDown" });
    expect(options[1]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(search, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Screener commands" })).not.toBeInTheDocument());
    await waitFor(() => expect(document.activeElement).toBe(grid));
  });

  it("puts focus on the Open Panels row from Alt+O and from the palette", async () => {
    mockS5();
    mount();
    await screen.findByText("AAPL");
    fireEvent.keyDown(window, { key: "o", altKey: true });
    await waitFor(() => expect(document.activeElement?.closest(".screener-launcher")).not.toBeNull());
    fireEvent.keyDown(window, { key: "k", altKey: true });
    const search = screen.getByRole("combobox", { name: "Search commands" });
    fireEvent.change(search, { target: { value: "panels" } });
    fireEvent.keyDown(search, { key: "Enter" });
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Screener commands" })).not.toBeInTheDocument());
    await waitFor(() => expect(document.activeElement?.closest(".screener-launcher")).not.toBeNull());
  });

  it("shows a selected row's provenance as text, without a hover", async () => {
    mockS5();
    mount();
    await screen.findByText("AAPL");
    fireEvent.click(rowOf("AAPL"));
    fireEvent.click(screen.getByRole("button", { name: "Row detail" }));
    const dialog = screen.getByRole("dialog", { name: "Row detail for AAPL" });
    expect(dialog).toHaveTextContent("source FINVIZ_ELITE");
    expect(dialog).toHaveTextContent("state SNAPSHOT");
  });

  it("lists the shortcuts on ?, and toggles the preview from the keyboard", async () => {
    mockS5();
    mount();
    await screen.findByText("AAPL");
    fireEvent.keyDown(document.body, { key: "?" });
    const help = screen.getByRole("dialog", { name: "Screener shortcuts" });
    expect(help).toHaveTextContent("Alt+F");
    expect(help).toHaveTextContent("Alt+K");
    expect(help).toHaveTextContent("Alt+O");
    expect(help).toHaveTextContent("Panels");
    expect(help).toHaveTextContent("Row detail");
    fireEvent.keyDown(help, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Screener shortcuts" })).not.toBeInTheDocument());
    const preview = screen.getByRole("button", { name: "Preview" });
    const before = preview.getAttribute("aria-pressed");
    fireEvent.keyDown(document.body, { key: "p", altKey: true });
    expect(preview.getAttribute("aria-pressed")).not.toBe(before);
  });

  it("paints skeleton rows while the first page loads", async () => {
    mockS5();
    mocks.fetch.mockImplementation(() => new Promise(() => undefined));
    mount();
    const loading = await screen.findByText(/Loading current US Equities universe/);
    expect(loading).toHaveAttribute("role", "status");
    expect(screen.getByRole("grid", { name: "US equity screener" })).toHaveAttribute("aria-busy", "false");
    expect(document.querySelectorAll(".screener-skeleton-row").length).toBeGreaterThan(0);
  });

  it("backs off and says so when the quote window keeps failing", async () => {
    mockS5();
    mocks.window.mockRejectedValue(new Error("quotes down"));
    mount();
    const banner = await screen.findByText(/Quotes unavailable for the visible rows/);
    expect(banner).toHaveTextContent("retrying in 3s");
  });

  it("measures each rendered row, so a taller row cannot overlap the next", async () => {
    mockS5();
    mount();
    await screen.findByText("AAPL");
    const measured = mocks.measure.mock.calls.map(([node]) => node as HTMLElement | null)
      .filter((node) => node?.getAttribute("role") === "row");
    expect(measured.length).toBeGreaterThanOrEqual(2);
  });

  it("shows an unknown source code with its raw diagnostics, copyable", async () => {
    mockS5();
    mocks.fetch.mockResolvedValue({ ...payload, rows: [], result_count: 0, source_error: "PROVIDER_WEIRD_42" });
    mount();
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("PROVIDER_WEIRD_42");
    expect(alert).toHaveTextContent("does not explain this code");
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    fireEvent.click(screen.getByText("Technical detail"));
    fireEvent.click(screen.getByRole("button", { name: "Copy details" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(expect.stringContaining("Code: PROVIDER_WEIRD_42")));
  });

  it("exports the loaded rows and the visible columns as CSV", async () => {
    mockS5();
    mount();
    await screen.findByText("AAPL");
    fireEvent.click(screen.getByRole("button", { name: "Export" }));
    expect(mocks.download).toHaveBeenCalledTimes(1);
    const [name, body] = mocks.download.mock.calls[0] as [string, string];
    expect(name).toMatch(/^screener-.*loaded-2.*\.csv$/);
    expect(body.split("\n")[0]).toContain("Symbol");
    expect(body).toContain("AAPL");
  });

  it("names the server's reason when a screen delete is rejected", async () => {
    const saved = { id: "user-9", version: 2, name: "My volume", universe: "US_EQUITIES", filters: [], view: "Overview",
      sort: { field: "volume", descending: true },
      columns: { visible: ["symbol", "price", "volume"], order: ["symbol", "price", "volume"], widths: {}, pinned: ["symbol"] } };
    mockS5([saved]);
    mocks.remove.mockRejectedValue(Object.assign(new Error("BUILTIN_SCREEN_IMMUTABLE"), { code: "SCREENER_CONFIG_INVALID" }));
    mount("/screener?screen=user-9");
    await screen.findByText("AAPL");
    fireEvent.click(screen.getByRole("button", { name: /My volume/ }));
    const menu = screen.getByRole("dialog", { name: "Saved screens" });
    fireEvent.click(within(menu).getByRole("button", { name: "Delete" }));
    fireEvent.click(within(menu).getByRole("button", { name: "Delete screen" }));
    expect(await screen.findByText(/Built-in screens cannot be deleted/)).toBeInTheDocument();
  });

  it("names the server's reason when a screen rename is rejected", async () => {
    const saved = { id: "user-9", version: 2, name: "My volume", universe: "US_EQUITIES", filters: [], view: "Overview",
      sort: { field: "volume", descending: true },
      columns: { visible: ["symbol", "price", "volume"], order: ["symbol", "price", "volume"], widths: {}, pinned: ["symbol"] } };
    mockS5([saved]);
    mocks.save.mockRejectedValue(Object.assign(new Error("SCREEN_NOT_FOUND"), { code: "SCREENER_CONFIG_INVALID" }));
    mount("/screener?screen=user-9");
    await screen.findByText("AAPL");
    fireEvent.click(screen.getByRole("button", { name: /My volume/ }));
    fireEvent.click(within(screen.getByRole("dialog", { name: "Saved screens" })).getByRole("button", { name: "Rename" }));
    const dialog = screen.getByRole("dialog", { name: "Save screen" });
    fireEvent.change(within(dialog).getByLabelText("Screen name"), { target: { value: "Renamed" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/Unable to rename this screen/)).toBeInTheDocument();
  });

  it("shows the rail as a drawer at the narrow breakpoint, and closes it from the backdrop, Escape and the close button", async () => {
    vi.stubGlobal("matchMedia", vi.fn(() => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })));
    try {
      mockS5();
      mount();
      await screen.findByText("AAPL");
      const drawer = () => document.querySelector(".screener-rail.overlay");

      fireEvent.click(rowOf("AAPL"));
      await waitFor(() => expect(drawer()).toBeTruthy());
      expect(document.querySelector(".screener-rail-backdrop")).toBeTruthy();

      // A press outside closes it, and focus returns to the grid rather than the page body.
      fireEvent.pointerDown(document.querySelector(".screener-rail-backdrop")!);
      await waitFor(() => expect(drawer()).toBeNull());
      expect(screen.getByRole("grid")).toHaveFocus();

      fireEvent.click(rowOf("AAPL"));
      await waitFor(() => expect(drawer()).toBeTruthy());
      fireEvent.keyDown(screen.getByRole("button", { name: "Close quick preview" }), { key: "Escape" });
      await waitFor(() => expect(drawer()).toBeNull());
      expect(screen.getByRole("grid")).toHaveFocus();

      fireEvent.click(rowOf("AAPL"));
      await waitFor(() => expect(drawer()).toBeTruthy());
      fireEvent.click(screen.getByRole("button", { name: "Close quick preview" }));
      await waitFor(() => expect(drawer()).toBeNull());
      expect(screen.getByRole("grid")).toHaveFocus();
    } finally {
      vi.unstubAllGlobals();
    }
  });
});

describe("Canonical current-price continuity", () => {
  it("keeps a stale provider price over timeless Finviz while preserving reference fields", () => {
    const row = makeRow("NVDA", "Nvidia", 1);
    const live = { value: 240.27, source: "MOOMOO_OPEND", state: "STALE", provider_as_of: "2026-10-06T18:05:23Z" };
    const quote = { state: "STALE", fields: { price: live } };
    expect(fieldFor(row, "price", quote)).toEqual(live);
    expect(fieldFor(row, "market_cap", quote)).toEqual(row.fields.market_cap);
  });
});
