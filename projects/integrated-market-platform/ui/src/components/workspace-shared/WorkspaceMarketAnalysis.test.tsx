import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  chart: undefined as unknown,
  cvd: undefined as unknown,
  flow: undefined as unknown,
  depth: undefined as unknown,
}));

vi.mock("../../api/hooks", () => ({
  useContextQuery: () => ({ data: { controlled_projection: true, as_of_context: { data_mode: "LIVE_OBSERVATIONAL" } } }),
}));
vi.mock("../../api/screenerPanelHooks", () => ({
  useScreenerChartQuery: () => ({ data: mocks.chart, isError: false, isLoading: false }),
  useScreenerCvdQuery: () => ({ data: mocks.cvd, isError: false, isLoading: false }),
  useScreenerOrderFlowQuery: () => ({ data: mocks.flow, isError: false, isLoading: false }),
  useScreenerDepthQuery: () => ({ data: mocks.depth, isError: false, isLoading: false }),
}));
vi.mock("../screener/panels/FlowHistory", () => ({ default: () => <div data-testid="flow-history" /> }));
vi.mock("../screener/panels/ExpandedChart", () => ({ default: ({ label }: { label: string }) => <div role="img" aria-label={label} /> }));

import { WorkspaceMarketAnalysis } from "./WorkspaceMarketAnalysis";

const base = { decision_inputs: [], provider: "CONTROLLED_FIXTURE", state: "CURRENT", reason: null };
const window = { basis: "LAST_N_CAPTURED", anchor_at: null, start: "2026-11-26T20:00:00Z", end: "2026-11-26T21:00:00Z", max_records: 500, truncated: false };

describe("WorkspaceMarketAnalysis", () => {
  it("presents controlled chart, CVD, classified tape and six-level depth without live claims", async () => {
    mocks.chart = {
      ...base,
      instrument: { instrument_id: "AAPL", symbol: "AAPL", company: "Apple Inc." },
      bars: { provider: "CONTROLLED_FIXTURE", source_id: "CONTROLLED_BARS", state: "CURRENT", reason: null,
        provider_reason: null, received_at: "2026-11-26T21:00:00Z", latest_complete_bar_end: "2026-11-26T21:00:00Z",
        bar_count: 2, forming: null, bars: [
          { time: 1, start: "2026-11-26T20:00:00Z", end: "2026-11-26T20:05:00Z", open: 100, high: 102, low: 99, close: 101, volume: 1000, session: "CONTROLLED_FIXTURE" },
          { time: 2, start: "2026-11-26T20:05:00Z", end: "2026-11-26T20:10:00Z", open: 101, high: 103, low: 100, close: 102, volume: 1200, session: "CONTROLLED_FIXTURE" },
        ] },
      levels: { zones: [], min_strength: 20, price: { value: 102 } },
    };
    mocks.cvd = { ...base, instrument_id: "AAPL", window, summary: { cvd: 25, recent_delta: 5, recent_delta_seconds: 60,
      trade_count: 2, classified_volume: 200, unknown_volume: 0, classified_volume_pct: 100,
      aggressor_states: { NATIVE: 1, INFERRED: 1, UNKNOWN: 0 }, methods: ["EXCHANGE_NATIVE"] } };
    mocks.flow = { ...base, instrument_id: "AAPL", window, summary: { trade_count: 2, total_volume: 200,
      buy_volume: 150, sell_volume: 50, unknown_volume: 0, net_signed_volume: 100, classified_volume_pct: 100,
      native_count: 1, inferred_count: 1, unknown_count: 0, methods: { EXCHANGE_NATIVE: 1, LEE_READY: 1 },
      trades_per_minute: 2, large_print_threshold: null }, tape: [
      { trade_id: "2", event_time: "2026-11-26T20:59:00Z", received_time: null, price: 102, size: 50,
        aggressor: { state: "INFERRED", side: "SELL", method: "LEE_READY" }, condition: null, large: false },
      { trade_id: "1", event_time: "2026-11-26T20:58:00Z", received_time: null, price: 101, size: 150,
        aggressor: { state: "UNKNOWN", side: null, method: "UNCLASSIFIED" }, condition: null, large: false },
    ] };
    mocks.depth = { ...base, instrument_id: "AAPL",
      bids: Array.from({ length: 6 }, (_, index) => ({ price: 100 - index, size: 100 + index, cumulative_size: 100 + index })),
      asks: Array.from({ length: 6 }, (_, index) => ({ price: 102 + index, size: 110 + index, cumulative_size: 110 + index })),
      best_bid: 100, best_ask: 102, spread: 2, mid: 101, spread_bps: 20,
      imbalance: [{ levels: 5, bid_levels: 5, ask_levels: 5, bid_size: 510, ask_size: 550, bid_share: 0.48, signed: -0.04, complete: true }],
      completeness: { basis: "MBP", bid_levels: 6, ask_levels: 6, venue_scope: "CONTROLLED_FIXTURE", update_semantics: "SNAPSHOT" },
      freshness: { status: "FRESH", age_ms: 10, ttl_ms: 5000, policy: "test" },
      latest_event_at: "2026-11-26T20:59:00Z", latest_received_at: "2026-11-26T20:59:00Z", quality_flags: [] };

    render(<WorkspaceMarketAnalysis instrumentId="AAPL" enabled />);
    await screen.findByRole("img", { name: /AAPL 5m Extended candlestick/ });
    expect(screen.getByRole("heading", { name: "AAPL market structure" })).toBeInTheDocument();
    expect(screen.getByText(/Controlled synthetic observations/)).toBeInTheDocument();
    expect(screen.queryByText(/Live observational/)).not.toBeInTheDocument();
    expect(screen.getAllByText("$102.00").length).toBeGreaterThan(0);
    expect(screen.getByText(/120 completed bars|2 completed bars/)).toBeInTheDocument();
    expect(screen.getByTestId("flow-history")).toBeInTheDocument();
    const tape = screen.getByRole("table", { name: /Recent trades for AAPL/ });
    expect(within(tape).getByText("Unknown")).toBeInTheDocument();
    const ladder = screen.getByRole("table", { name: /AAPL displayed depth/ });
    expect(within(ladder).getAllByRole("row", { name: /^Ask|^Best ask/ })).toHaveLength(6);
    expect(within(ladder).getAllByRole("row", { name: /^Bid|^Best bid/ })).toHaveLength(6);
    expect(screen.getByText(/Displayed-liquidity imbalance/)).toBeInTheDocument();
  });
});
