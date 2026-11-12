import type { ReactElement } from "react";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ScreenerRow } from "../../../api/screener";
import FuturesContextPanel from "./FuturesContextPanel";
import { SpecialistContext, type SpecialistSelection } from "./shared";

const mocks = vi.hoisted(() => ({ futures: vi.fn() }));
vi.mock("../../../api/screenerPanels", () => ({ fetchFuturesContext: mocks.futures }));

const api = {
  isVisible: true,
  onDidVisibilityChange: () => ({ dispose: () => undefined }),
};

// Dockview supplies containerApi and params; this panel reads only api, so the test narrows the props.
const Panel = FuturesContextPanel as unknown as (props: { api: typeof api }) => ReactElement;

const FIELD = { value: null, source: "MOOMOO_OPEND", state: "UNAVAILABLE", as_of: null };

function row(symbol: string, assetClass = "FUTURE"): ScreenerRow {
  return {
    instrument: { instrument_id: `XA01:${symbol}`, venue_id: "US_CME", asset_class: assetClass },
    symbol,
    company: "E-mini S&P 500 DEC6",
    sector: assetClass === "FUTURE" ? null : "Technology",
    industry: null,
    fields: { price: FIELD },
  } as unknown as ScreenerRow;
}

const noop = () => undefined;

function selection(overrides: Partial<SpecialistSelection>): SpecialistSelection {
  const selected = overrides.row ?? null;
  return {
    row: selected,
    universe: "FUTURES",
    supportedPanels: new Set(["futures"]),
    settledId: selected?.instrument.instrument_id ?? null,
    quote: undefined,
    filters: [],
    screenerScope: { universe: "FUTURES", search: "", sort: "volume", descending: true, filters: [] },
    openInstrument: noop,
    demand: null,
    actions: { close: noop, move: noop, resize: noop },
    ...overrides,
  } as SpecialistSelection;
}

function renderPanel(overrides: Partial<SpecialistSelection>) {
  // The panel asks for one retry explicitly, so the zero delay must come from the client defaults.
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, retryDelay: 0 } } });
  return render(
    <QueryClientProvider client={client}>
      <SpecialistContext.Provider value={selection(overrides)}>
        <Panel api={api} />
      </SpecialistContext.Provider>
    </QueryClientProvider>,
  );
}

const contract = (symbol: string) => ({
  state: "CURRENT",
  reason: null,
  contract_id: symbol,
  last_trade_date: "2026-12-18",
});

function specItem(symbol: string, relationship: string, name: string, reason: string) {
  return {
    root: "ES",
    name,
    relationship_type: relationship,
    relationship_reason: reason,
    contract: contract(symbol),
    quote: null,
    availability: "UNAVAILABLE",
    unavailable_reason: "FUTURES_QUOTES_NOT_ENTITLED",
  };
}

function futuresPayload(symbol = "ESZ26", id = `XA01:${symbol}`) {
  return {
    schema_version: "screener-futures-context/1.0.0",
    generated_at: new Date().toISOString(),
    instrument: { instrument_id: id, symbol, company: "E-mini S&P 500 DEC6", sector: null, industry: null },
    futures: {
      mapping_version: "FUTURES_CONTRACT_SPEC_V1",
      causal_note: "The OpenD contract catalog publishes one lead contract per root, so this panel reports the selected contract's verified terms rather than a relationship map. Futures quotes are not entitled in this build.",
      items: [
        specItem(symbol, "CONTRACT_SPEC", "E-mini S&P 500 DEC6", "Root ES on US_CME; contract month 202612; last trade 2026-12-18 (37 days to expiry)."),
        specItem(symbol, "POINT_VALUE", "Point value", "Tick 0.25 × multiplier 50 = $12.50 per tick, $50.00 per point."),
      ],
    },
  };
}

/** The equity relationship map: the same endpoint's FUTURES_CONTEXT_MAP_V1 branch. */
function equityPayload(symbol = "AAPL", id = `XA01:${symbol}`, priced = false) {
  return {
    schema_version: "screener-futures-context/1.0.0",
    generated_at: new Date().toISOString(),
    instrument: { instrument_id: id, symbol, company: "Apple Inc", sector: "Technology", industry: "Consumer Electronics" },
    futures: {
      mapping_version: "FUTURES_CONTEXT_MAP_V1",
      causal_note: "Related futures are chosen from the sector and size classification; no price is inferred.",
      items: [{
        root: "NQ",
        name: "E-mini Nasdaq 100",
        relationship_type: "SECTOR",
        relationship_reason: "Technology carries the highest weight in the Nasdaq 100.",
        contract: { state: "CURRENT", reason: null, contract_id: "NQZ26", last_trade_date: "2026-12-18" },
        quote: priced ? {
          price: 6012.25, price_basis: "LAST", change_pct: 0.5312, provider: "MOOMOO_OPEND",
          as_of: new Date().toISOString(), age_ms: 2000, state: "LIVE",
        } : null,
        availability: priced ? "AVAILABLE" : "UNAVAILABLE",
        unavailable_reason: priced ? null : "NO_CURRENT_FEED",
      }],
    },
  };
}

describe("Futures Context panel", () => {
  beforeEach(() => {
    mocks.futures.mockReset();
  });

  it("renders a futures selection's contract terms and says the quote is unentitled", async () => {
    mocks.futures.mockResolvedValue(futuresPayload());
    renderPanel({ row: row("ESZ26"), universe: "FUTURES" });

    expect(await screen.findByText("Verified contract specification for ESZ26.")).toBeInTheDocument();
    expect(mocks.futures).toHaveBeenCalledWith("XA01:ESZ26", expect.anything(), "FUTURES");
    expect(screen.getByRole("region", { name: "Futures Context for ESZ26" })).toBeInTheDocument();
    expect(screen.getByText("contract terms")).toBeInTheDocument();
    expect(screen.getByText(/Root ES on US_CME; contract month 202612/)).toBeInTheDocument();
    expect(screen.getByText(/Tick 0\.25 × multiplier 50 = \$12\.50 per tick, \$50\.00 per point/)).toBeInTheDocument();
    // Neither row may present a price: the entitlement refusal is stated, not left blank.
    expect(screen.getAllByText("Price unavailable — futures quotes not entitled")).toHaveLength(2);
    expect(screen.queryByText(/Related because/)).not.toBeInTheDocument();
    expect(screen.queryByText("6,012.25")).not.toBeInTheDocument();
  });

  it("keeps the equity relationship map and its priced relationship unchanged", async () => {
    mocks.futures.mockResolvedValue(equityPayload());
    renderPanel({ row: row("AAPL", "EQUITY"), universe: "US_EQUITIES" });

    expect(await screen.findByText(/Related because AAPL is classified Technology/)).toBeInTheDocument();
    // The equity relationship map keeps its original two-argument call; the universe is only explicit for futures.
    expect(mocks.futures).toHaveBeenCalledWith("XA01:AAPL", expect.anything());
    expect(screen.getByText("0/1 priced")).toBeInTheDocument();
    // The reason is appended inside the state span, so the match covers the whole sentence.
    expect(screen.getByText(/Price unavailable — No current provider feed/)).toBeInTheDocument();
    expect(screen.queryByText(/Verified contract specification/)).not.toBeInTheDocument();
  });

  it("shows a priced relationship quote with its provider and clock", async () => {
    mocks.futures.mockResolvedValue(equityPayload("AAPL", undefined, true));
    renderPanel({ row: row("AAPL", "EQUITY"), universe: "US_EQUITIES" });

    expect(await screen.findByText("6,012.25")).toBeInTheDocument();
    expect(screen.getByText("1/1 priced")).toBeInTheDocument();
    expect(screen.getByText(/Live · MOOMOO_OPEND/)).toBeInTheDocument();
    expect(screen.queryByText(/Price unavailable/)).not.toBeInTheDocument();
  });

  it("does not collide keys when several relationships share a type", async () => {
    // Two sector relationships is the ordinary case for a broad index member; keying on the type alone crashed React.
    const payload = equityPayload();
    payload.futures.items.push({
      root: "RTY",
      name: "E-mini Russell 2000",
      relationship_type: "SECTOR",
      relationship_reason: "Small caps react to the same rate path as Technology.",
      contract: { state: "CURRENT", reason: null, contract_id: "RTYZ26", last_trade_date: "2026-12-18" },
      quote: null,
      availability: "UNAVAILABLE",
      unavailable_reason: "NO_CURRENT_FEED",
    });
    mocks.futures.mockResolvedValue(payload);
    const errors: string[] = [];
    const error = vi.spyOn(console, "error").mockImplementation((...args: unknown[]) => {
      errors.push(args.map(String).join(" "));
    });
    try {
      renderPanel({ row: row("AAPL", "EQUITY"), universe: "US_EQUITIES" });
      expect(await screen.findByText(/Small caps react to the same rate path/)).toBeInTheDocument();
      expect(screen.getByText("0/2 priced")).toBeInTheDocument();
      expect(errors.filter(message => /same key|unique "key"/i.test(message))).toEqual([]);
    } finally {
      error.mockRestore();
    }
  });

  it("renders several sector-linked underlyings, each with the sector reason it carries", async () => {
    const underlying = (root: string, contractId: string, reason: string) => ({
      root,
      name: `${root} contract`,
      relationship_type: "UNDERLYING",
      relationship_reason: reason,
      contract: { state: "CURRENT", reason: null, contract_id: contractId, last_trade_date: "2026-11-20" },
      quote: null,
      availability: "UNAVAILABLE",
      unavailable_reason: "NO_CURRENT_FEED",
    });
    const payload = equityPayload("XOM");
    mocks.futures.mockResolvedValue({
      ...payload,
      futures: {
        mapping_version: "FUTURES_CONTEXT_MAP_V1",
        causal_note: "Context only.",
        items: [underlying("CL", "CLX26", "Energy sector: crude-oil underlying context."),
                underlying("NG", "NGX26", "Energy sector: natural-gas underlying context.")],
      },
    });
    renderPanel({ row: row("XOM", "EQUITY"), universe: "US_EQUITIES" });

    expect(await screen.findByText("Energy sector: crude-oil underlying context.")).toBeInTheDocument();
    expect(screen.getByText("Energy sector: natural-gas underlying context.")).toBeInTheDocument();
    expect(screen.getAllByText("Underlying")).toHaveLength(2);
    expect(screen.getByText("0/2 priced")).toBeInTheDocument();
  });

  it("states an empty relationship list instead of inventing rows", async () => {
    const payload = equityPayload();
    mocks.futures.mockResolvedValue({ ...payload, futures: { ...payload.futures, items: [] } });
    renderPanel({ row: row("AAPL", "EQUITY"), universe: "US_EQUITIES" });

    expect(await screen.findByText(/Related because AAPL is classified Technology/)).toBeInTheDocument();
    expect(screen.getByText("0/0 priced")).toBeInTheDocument();
    expect(screen.queryAllByRole("listitem")).toHaveLength(0);
  });

  it("states a failed request and offers a retry", async () => {
    mocks.futures.mockRejectedValue(new Error("boom"));
    renderPanel({ row: row("ESZ26"), universe: "FUTURES" });

    expect(await screen.findByText("Futures context request failed.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });
});
