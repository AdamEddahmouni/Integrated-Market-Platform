import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ScreenerReplaySurface } from "./ScreenerReplaySurface";
import type { ScreenerHistoryRow } from "../../api/screenerHistory";

const mocks = vi.hoisted(() => ({ history: vi.fn(), download: vi.fn() }));

vi.mock("../../api/screenerHistory", () => ({ fetchScreenerHistory: mocks.history }));
vi.mock("./screenerCsv", async (importOriginal) => ({
  ...await importOriginal<typeof import("./screenerCsv")>(),
  downloadCsv: mocks.download,
}));

const row = (symbol: string, last: number, change: number, provider: string, volume: number): ScreenerHistoryRow => ({
  instrument: { instrument_id: symbol, venue_id: "US_EQUITY", asset_class: "EQUITY", instrument_kind: "TRADABLE_SECURITY" },
  symbol,
  company: symbol === "AAPL" ? null : `${symbol} Inc`,
  last,
  change_pct: change,
  volume,
  market_session: "REGULAR",
  session_date: "2026-07-21",
  as_of: "2026-07-21T21:01:09Z",
  source: { id: `${provider}-id`, provider, kind: "ADMITTED_REPLAY_BARS" },
  row_basis: "RECORDED_1M_BAR",
  change_basis: "PRIOR_SESSION_CLOSE",
  volume_basis: "CURRENT_SESSION_CUMULATIVE",
  provenance: { event_id: `event-${symbol}`, source_record_id: `record-${symbol}` },
} as ScreenerHistoryRow);

const rows = [row("AAPL", 12, -1.2, "FINVIZ_ELITE", 1_000), row("NVDA", 240.27, 2.4, "MOOMOO_OPEND", 5_000), row("BIYA", 3.01, -2, "FINVIZ_ELITE", 900)];
const projection = {
  schema_version: "screener-history/1.0.0", mode: "HISTORICAL_REPLAY", universe: "US_EQUITIES",
  replay_session_id: "session-1", as_of: "2026-07-21T21:01:09Z", event_index: 1, event_count: 2,
  visible_event_count: 1, row_count: rows.length, source: { id: "bars", provider: "REPLAY", kind: "ADMITTED_REPLAY_BARS" },
  rows, unavailable_reason: null, execution_authority: "BLOCKED", not_current_market: true,
};
const gate = { state: "replay" as const, title: "Replay session · Screener boundary", detail: "Recorded rows only.",
  dataMode: "FIXTURE_REPLAY", asOf: "2026-07-21T21:01:09Z", scope: ["BIYA"] };

function CurrentUrl() {
  return <span aria-label="Current URL">{useLocation().pathname}</span>;
}

function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>
    <MemoryRouter initialEntries={["/screener"]}>
      <ScreenerReplaySurface gate={gate} />
      <CurrentUrl />
    </MemoryRouter>
  </QueryClientProvider>);
}

const dataRows = () => screen.getAllByRole("row").slice(1);

describe("Screener replay parity", () => {
  beforeEach(() => {
    mocks.history.mockReset();
    mocks.download.mockReset();
    mocks.history.mockResolvedValue(projection);
  });

  it("sorts recorded rows from a header and keeps missing values last", async () => {
    mount();
    await screen.findByText("NVDA", { selector: ".screener-replay-symbol" });
    fireEvent.click(screen.getByRole("button", { name: /^Last/ }));
    expect(within(dataRows()[0]).getByText("NVDA", { selector: ".screener-replay-symbol" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: /^Last/ })).toHaveAttribute("aria-sort", "descending");
    fireEvent.click(screen.getByRole("button", { name: /^Last/ }));
    expect(within(dataRows()[0]).getByText("BIYA", { selector: ".screener-replay-symbol" })).toBeInTheDocument();
  });

  it("filters recorded rows by source without another request", async () => {
    mount();
    await screen.findByText("NVDA", { selector: ".screener-replay-symbol" });
    fireEvent.change(screen.getByRole("combobox", { name: "Recorded source" }), { target: { value: "MOOMOO_OPEND" } });
    expect(dataRows()).toHaveLength(1);
    expect(screen.getByText("NVDA", { selector: ".screener-replay-symbol" })).toBeInTheDocument();
    expect(screen.getByText("1 shown of 3 loaded")).toBeInTheDocument();
    expect(mocks.history).toHaveBeenCalledTimes(1);
  });

  it("chooses which recorded columns are shown", async () => {
    mount();
    await screen.findByText("NVDA", { selector: ".screener-replay-symbol" });
    fireEvent.click(screen.getByRole("button", { name: "Columns" }));
    fireEvent.click(within(screen.getByRole("dialog", { name: "Recorded columns" })).getByLabelText("Name"));
    expect(screen.queryByRole("columnheader", { name: /^Name/ })).not.toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: /^Symbol/ })).toBeInTheDocument();
  });

  it("exports the shown recording columns in their displayed order", async () => {
    mount();
    await screen.findByText("NVDA", { selector: ".screener-replay-symbol" });
    fireEvent.click(screen.getByRole("button", { name: "Export recording" }));
    const [name, text] = mocks.download.mock.calls[0];
    expect(name).toContain("screener-replay-us-equities");
    expect(text.split("\r\n")[0]).toBe("Symbol,Name,Session / as of,Last,Change,Session volume (cumulative),Source");
    expect(text.split("\r\n")[1]).toContain("AAPL");
  });

  it("shows the recorded detail, including the basis and provenance of the selected row", async () => {
    mount();
    await screen.findByText("NVDA", { selector: ".screener-replay-symbol" });
    const nvda = dataRows().find((item) => within(item).queryByText("NVDA", { selector: ".screener-replay-symbol" }))!;
    fireEvent.click(within(nvda).getByText("NVDA", { selector: ".screener-replay-symbol" }));
    const detail = screen.getByRole("complementary", { name: "Recorded row detail" });
    expect(detail).toHaveTextContent("RECORDED_1M_BAR");
    expect(detail).toHaveTextContent("PRIOR_SESSION_CLOSE");
    expect(detail).toHaveTextContent("event-NVDA");
    expect(detail).toHaveTextContent("record-NVDA");
    expect(screen.getByText("Saved screens, specialist panels, current-quote preview")).toBeInTheDocument();
  });

  it("uses the live grid's row keys on the recording", async () => {
    mount();
    await screen.findByText("NVDA", { selector: ".screener-replay-symbol" });
    const grid = screen.getByRole("grid", { name: "Recorded screener rows" });
    fireEvent.keyDown(grid, { key: "ArrowDown" });
    expect(dataRows()[0]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(grid, { key: "End" });
    expect(dataRows()[2]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(grid, { key: "n" });
    expect(dataRows()[2]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(grid, { key: "Escape" });
    expect(dataRows().every((item) => item.getAttribute("aria-selected") === "false")).toBe(true);
  });
});
