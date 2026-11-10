/**
 * Loopback-only, test-only transport for Lane A browser evidence.
 * It is not an IMP backend, not market data, and not a trading service.
 * Run on a non-production port and pair with Vite's IMP_E2E_API_PORT.
 */
import http from "node:http";

const PORT = Number(process.env.IMP_MOCK_PORT ?? 8799);
const NOW = "2026-11-10T15:30:00Z";
const AS_OF = {
  mode: "LIVE",
  data_mode: "BROKER_DELAYED",
  execution_mode: "NONE",
  execution_authority: "BLOCKED",
  data_provider: "MOCK_TRANSPORT",
  execution_provider: "NONE",
  as_of_time: NOW,
  timezone: "America/New_York",
  not_live_market_data: false,
};
const context = {
  as_of_context: AS_OF,
  capability_states: [],
  quality_summary: { state: "GOOD", detail: "Loopback test transport" },
  scope_symbols: ["AAPL", "MSFT", "NVDA", "AMZN", "META", "SPY", "QQQ"],
  active_instrument: "AAPL",
  controlled_replay: false,
  not_live_market_data: false,
};

const field = (value, source = "MOCK_TRANSPORT") => ({
  value,
  source,
  state: value === null ? "UNAVAILABLE" : "SNAPSHOT",
  as_of: NOW,
});
const definitions = {
  symbol: ["Symbol", "text"],
  company: ["Company", "text"],
  price: ["Price", "number"],
  change_pct: ["Chg %", "number"],
  volume: ["Volume", "number"],
  rel_volume: ["RVOL", "number"],
  float_shares: ["Float", "number"],
  market_cap: ["Mkt Cap", "number"],
  short_float_pct: ["Short Float", "number"],
  bid: ["Bid", "number"],
  ask: ["Ask", "number"],
  spread_pct: ["Spread %", "number"],
  rsi_14: ["RSI (14)", "number"],
  sector: ["Sector", "text"],
  industry: ["Industry", "text"],
};
const overview = ["symbol", "price", "change_pct", "volume", "rel_volume", "float_shares", "market_cap", "short_float_pct", "bid", "ask", "spread_pct", "rsi_14"];
const caps = (fields) => Object.fromEntries(Object.entries(definitions).map(([key, [, type]]) => [
  key,
  { execution: key === "bid" || key === "ask" || key === "spread_pct" ? "LIVE_WINDOW" : "SNAPSHOT",
    sortable: type === "number" && key !== "bid" && key !== "ask" && key !== "spread_pct",
    filterable: type === "number", label: definitions[key][0], unit: type === "text" ? "text" : "number" },
]));

const universes = [
  { id: "US_EQUITIES", label: "US Equities", asset_class: "EQUITY", instrument_kind: "TRADABLE_SECURITY",
    source: "MOCK_TRANSPORT", session_model: "US_EQUITY", default_sort: "volume", default_columns: overview,
    views: { Overview: overview, Performance: ["symbol", "price", "change_pct", "volume", "rel_volume", "rsi_14"], Custom: ["symbol", "price", "change_pct", "volume"] },
    quote_capability: "US_EQUITY_L1", bars_capability: "US_EQUITY_CURRENT_KLINE",
    panels: ["order_flow", "cvd", "level2", "charts"], fields: caps() },
  { id: "FUTURES", label: "Futures", asset_class: "FUTURE", instrument_kind: "FUTURE_CONTRACT",
    source: "MOCK_TRANSPORT", session_model: "PROVIDER_STATE", default_sort: "symbol", default_columns: ["symbol", "company", "price", "change_pct", "volume"],
    views: { Overview: ["symbol", "company", "price", "change_pct", "volume"], Custom: ["symbol", "price"] },
    quote_capability: "US_FUTURES_QUOTE", bars_capability: "FUTURES_CURRENT_KLINE_UNVERIFIED", panels: [], fields: caps() },
  { id: "US_ETFS", label: "ETFs", asset_class: "ETF_FUND", instrument_kind: "TRADABLE_SECURITY",
    source: "MOCK_TRANSPORT", session_model: "US_EQUITY", default_sort: "volume", default_columns: ["symbol", "company", "price", "change_pct", "volume"],
    views: { Overview: ["symbol", "company", "price", "change_pct", "volume"], Custom: ["symbol", "price"] },
    quote_capability: "US_EQUITY_L1", bars_capability: "US_EQUITY_CURRENT_KLINE", panels: ["order_flow", "cvd", "charts"], fields: caps() },
  { id: "BONDS", label: "Bonds", asset_class: "BOND", instrument_kind: "FIXED_INCOME", default_sort: "symbol",
    source: "MOCK_TRANSPORT", session_model: "US_FIXED_INCOME", default_columns: ["symbol", "company", "price", "change_pct"],
    views: { Overview: ["symbol", "company", "price", "change_pct"], Custom: ["symbol", "price"] },
    quote_capability: "US_FIXED_INCOME_QUOTE", bars_capability: "US_FIXED_INCOME_BARS", panels: [], fields: caps() },
  { id: "CRYPTO", label: "Crypto", asset_class: "CRYPTO", instrument_kind: "SPOT_PAIR", default_sort: "volume",
    source: "MOCK_TRANSPORT", session_model: "CRYPTO_24_7", default_columns: ["symbol", "company", "price", "change_pct", "volume"],
    views: { Overview: ["symbol", "company", "price", "change_pct", "volume"], Custom: ["symbol", "price"] },
    quote_capability: "CRYPTO_QUOTE", bars_capability: "CRYPTO_BARS", panels: [], fields: caps() },
];
const config = {
  schema_version: 2, persistence_available: true,
  universes,
  catalog: [
    { field: "price", label: "Price", category: "Market", type: "number", unit: "USD", operators: ["gt", "lt"], universes: universes.map((u) => u.id), availability: "SNAPSHOT" },
    { field: "change_pct", label: "Change %", category: "Market", type: "number", unit: "%", operators: ["gt", "lt"], universes: universes.map((u) => u.id), availability: "SNAPSHOT" },
    { field: "volume", label: "Volume", category: "Market", type: "number", unit: "shares", operators: ["gt", "lt"], universes: universes.map((u) => u.id), availability: "SNAPSHOT" },
  ],
  presets: [], saved: [], last: null,
  panel_layout: { version: 1, open_panels: [], active_panel: null, dock_height: 260, dockview_layout: null },
};
const equitySeed = [
  ["AAPL", "Apple Inc", 228.42, 1.34, 42_100_000, 1.28, 15_200_000_000, 3_420_000_000_000, 1.1, 228.4, 228.44, 0.02, 58.4, "Technology", "Consumer Electronics"],
  ["MSFT", "Microsoft Corp", 421.87, 0.92, 19_800_000, 1.11, 7_430_000_000, 3_130_000_000_000, 0.8, 421.8, 421.94, 0.03, 61.2, "Technology", "Software"],
  ["NVDA", "NVIDIA Corp", 138.26, 2.71, 308_400_000, 1.86, 24_400_000_000, 3_390_000_000_000, 1.3, 138.24, 138.28, 0.03, 66.8, "Technology", "Semiconductors"],
  ["AMZN", "Amazon.com Inc", 203.15, -0.44, 36_700_000, 0.94, 10_500_000_000, 2_140_000_000_000, 1.0, 203.12, 203.18, 0.03, 52.1, "Consumer Cyclical", "Internet Retail"],
  ["META", "Meta Platforms", 582.73, 1.12, 12_600_000, 1.02, 2_540_000_000, 1_480_000_000_000, 1.2, 582.6, 582.86, 0.04, 55.7, "Communication", "Internet Content"],
  ["GOOGL", "Alphabet Inc", 178.91, 0.38, 24_900_000, 0.88, 11_100_000_000, 2_190_000_000_000, 1.0, 178.88, 178.94, 0.03, 54.9, "Communication", "Internet Content"],
  ["TSLA", "Tesla Inc", 341.68, -1.82, 89_300_000, 1.34, 3_210_000_000, 1_090_000_000_000, 2.9, 341.6, 341.76, 0.05, 47.3, "Consumer Cyclical", "Auto Manufacturers"],
  ["AMD", "Advanced Micro Devices", 146.22, 3.04, 61_500_000, 1.72, 1_620_000_000, 236_000_000_000, 2.2, 146.2, 146.24, 0.03, 63.5, "Technology", "Semiconductors"],
  ["JPM", "JPMorgan Chase", 248.19, 0.57, 10_800_000, 0.81, 2_870_000_000, 704_000_000_000, 0.9, 248.14, 248.24, 0.04, 59.8, "Financial", "Banks"],
  ["XOM", "Exxon Mobil", 119.74, -0.31, 15_600_000, 0.92, 4_360_000_000, 528_000_000_000, 1.1, 119.7, 119.78, 0.07, 44.2, "Energy", "Oil & Gas"],
  ["LLY", "Eli Lilly", 827.51, 1.94, 3_800_000, 1.18, 900_000_000, 786_000_000_000, 1.4, 827.2, 827.8, 0.07, 62.9, "Healthcare", "Drug Manufacturers"],
  ["SPY", "SPDR S&P 500 ETF", 601.42, 0.62, 54_200_000, 0.96, 900_000_000, 630_000_000_000, null, 601.4, 601.44, 0.01, 57.7, "ETF", "Large Blend"],
  ["AVGO", "Broadcom Inc", 184.62, 1.48, 28_600_000, 1.21, 4_680_000_000, 861_000_000_000, 1.0, 184.6, 184.64, 0.02, 60.1, "Technology", "Semiconductors"],
  ["BRK.B", "Berkshire Hathaway", 482.19, 0.24, 3_900_000, 0.77, 2_170_000_000, 1_040_000_000_000, 0.7, 482.1, 482.28, 0.04, 56.8, "Financial", "Conglomerates"],
  ["JNJ", "Johnson & Johnson", 154.82, -0.18, 7_100_000, 0.83, 2_410_000_000, 373_000_000_000, 0.9, 154.78, 154.86, 0.05, 45.6, "Healthcare", "Drug Manufacturers"],
  ["V", "Visa Inc", 318.47, 0.66, 5_800_000, 0.79, 1_570_000_000, 614_000_000_000, 0.8, 318.42, 318.52, 0.03, 58.7, "Financial", "Credit Services"],
  ["WMT", "Walmart Inc", 91.36, 0.41, 18_200_000, 0.91, 7_320_000_000, 735_000_000_000, 1.2, 91.34, 91.38, 0.04, 62.4, "Consumer Defensive", "Discount Stores"],
  ["PG", "Procter & Gamble", 171.25, -0.27, 6_300_000, 0.74, 2_350_000_000, 403_000_000_000, 0.8, 171.2, 171.3, 0.06, 43.9, "Consumer Defensive", "Household Products"],
  ["MA", "Mastercard Inc", 552.84, 0.73, 2_400_000, 0.81, 913_000_000, 505_000_000_000, 0.7, 552.7, 552.98, 0.05, 59.2, "Financial", "Credit Services"],
  ["HD", "Home Depot", 427.16, 0.35, 3_200_000, 0.86, 994_000_000, 424_000_000_000, 1.1, 427.1, 427.22, 0.03, 54.2, "Consumer Cyclical", "Home Improvement"],
  ["COST", "Costco Wholesale", 986.42, 0.88, 1_700_000, 0.92, 443_000_000, 437_000_000_000, 0.9, 986.2, 986.64, 0.04, 61.7, "Consumer Defensive", "Discount Stores"],
  ["ORCL", "Oracle Corp", 194.73, 1.92, 9_800_000, 1.17, 2_790_000_000, 541_000_000_000, 1.0, 194.7, 194.76, 0.03, 63.8, "Technology", "Software"],
  ["NFLX", "Netflix Inc", 823.51, 1.21, 2_900_000, 0.97, 430_000_000, 349_000_000_000, 1.4, 823.2, 823.82, 0.08, 66.1, "Communication", "Entertainment"],
  ["BAC", "Bank of America", 48.72, 0.52, 31_400_000, 0.93, 7_120_000_000, 376_000_000_000, 1.1, 48.7, 48.74, 0.08, 57.1, "Financial", "Banks"],
  ["KO", "Coca-Cola Co", 71.46, -0.12, 12_800_000, 0.78, 3_850_000_000, 308_000_000_000, 0.8, 71.44, 71.48, 0.06, 49.4, "Consumer Defensive", "Beverages"],
  ["PEP", "PepsiCo Inc", 174.38, -0.34, 5_900_000, 0.82, 1_370_000_000, 239_000_000_000, 0.9, 174.32, 174.44, 0.07, 41.8, "Consumer Defensive", "Beverages"],
  ["QCOM", "Qualcomm Inc", 182.64, 2.15, 8_700_000, 1.24, 1_090_000_000, 199_000_000_000, 1.8, 182.6, 182.68, 0.04, 64.7, "Technology", "Semiconductors"],
  ["CRM", "Salesforce Inc", 364.21, 0.79, 4_100_000, 0.95, 956_000_000, 348_000_000_000, 1.0, 364.1, 364.32, 0.06, 60.9, "Technology", "Software"],
];
const rowFor = ([symbol, company, price, change, volume, rvol, floatShares, marketCap, shortFloat, bid, ask, spread, rsi, sector, industry]) => ({
  instrument: { instrument_id: symbol, venue_id: "MOCK", asset_class: "EQUITY", instrument_kind: "TRADABLE_SECURITY" },
  symbol, company, sector, industry, decision_inputs: [],
  fields: { price: field(price), change_pct: field(change), volume: field(volume), rel_volume: field(rvol),
    float_shares: field(floatShares), market_cap: field(marketCap), short_float_pct: field(shortFloat),
    bid: field(bid), ask: field(ask), spread_pct: field(spread), rsi_14: field(rsi) },
});
const rowsByUniverse = {
  US_EQUITIES: equitySeed.map(rowFor),
  US_ETFS: [
    rowFor(["SPY", "SPDR S&P 500 ETF", 601.42, 0.62, 54_200_000, 0.96, 900_000_000, 630_000_000_000, null, 601.4, 601.44, 0.01, 57.7, "ETF", "Large Blend"]),
    rowFor(["QQQ", "Invesco QQQ Trust", 518.66, 0.94, 31_600_000, 1.04, 600_000_000, 329_000_000_000, null, 518.62, 518.7, 0.02, 60.4, "ETF", "Large Growth"]),
    rowFor(["IWM", "iShares Russell 2000", 233.18, -0.22, 22_400_000, 0.87, 350_000_000, 67_000_000_000, null, 233.15, 233.21, 0.03, 49.8, "ETF", "Small Blend"]),
  ],
  FUTURES: [
    { ...rowFor(["ESZ26", "E-mini S&P 500 Dec 26", 6044.25, 0.54, 1_120_000, 1.02, null, null, null, 6044.0, 6044.5, 0.01, 58.2, "Futures", "Equity Index"]), root: "ES", expiry: "2026-12-18", exchange: "CME" },
    { ...rowFor(["NQZ26", "E-mini Nasdaq 100 Dec 26", 21684.5, 0.88, 612_000, 1.08, null, null, null, 21684, 21685, 0.01, 61.3, "Futures", "Equity Index"]), root: "NQ", expiry: "2026-12-18", exchange: "CME" },
  ],
  BONDS: [
    { ...rowFor(["91282CNT7", "US Treasury 4.25% 2034", 99.42, 0.11, 2_400_000, 0.92, null, null, null, 99.4, 99.44, 0.04, null, "Fixed Income", "Treasury"]), cusip: "91282CNT7", maturity: "2034-11-15", security_type: "TREASURY" },
    { ...rowFor(["912810TV5", "US Treasury 4.75% 2053", 101.26, -0.08, 1_900_000, 0.88, null, null, null, 101.2, 101.32, 0.12, null, "Fixed Income", "Treasury"]), cusip: "912810TV5", maturity: "2053-11-15", security_type: "TREASURY" },
  ],
  CRYPTO: [
    { ...rowFor(["BTC-USD", "Bitcoin / US Dollar", 106_842.5, 1.76, 39_200, 1.12, null, null, null, 106_838, 106_847, 0.01, 64.1, "Crypto", "Spot Pair"]), base_asset: "BTC", quote_asset: "USD", venue: "MOCK" },
    { ...rowFor(["ETH-USD", "Ethereum / US Dollar", 4_186.22, 2.42, 521_000, 1.22, null, null, null, 4185.9, 4186.6, 0.02, 66.5, "Crypto", "Spot Pair"]), base_asset: "ETH", quote_asset: "USD", venue: "MOCK" },
  ],
};
const portfolio = {
  as_of_context: { ...AS_OF, mode: "PAPER", data_mode: "FIXTURE_REPLAY", execution_mode: "INTERNAL_SIMULATION", execution_authority: "PAPER_ONLY" },
  authority_boundary: "PAPER_ONLY",
  account: { paper_account_id: "paper-test", session_id: "session-test", currency: "USD", cash_display: "62,480.00",
    cash_minor: 6_248_000, buying_power_minor: 12_496_000, initial_cash_minor: 100_000_00,
    realized_pnl_display: "1,284.40", realized_pnl_minor: 128_440, data_mode: "FIXTURE_REPLAY", data_provider: "MOCK_TRANSPORT",
    execution_mode: "INTERNAL_SIMULATION", execution_authority: "PAPER_ONLY", execution_provider: "MOCK_TRANSPORT" },
  positions: [
    { instrument_id: "AAPL", symbol: "AAPL", quantity: 120, side: "LONG", mark_display: "228.42", mark_source: "MOCK_TRANSPORT",
      mark_quality: "DELAYED", mark_minor: 22_842, average_fill_display: "214.18", unrealized_pnl_display: "1,708.80", unrealized_pnl_minor: 170_880, market_value_minor: 2_741_040 },
    { instrument_id: "NVDA", symbol: "NVDA", quantity: 260, side: "LONG", mark_display: "138.26", mark_source: "MOCK_TRANSPORT",
      mark_quality: "DELAYED", mark_minor: 13_826, average_fill_display: "129.44", unrealized_pnl_display: "2,293.20", unrealized_pnl_minor: 229_320, market_value_minor: 3_594_760 },
  ],
  orders: [], fills: [],
  risk: { kill_switch_active: false, open_order_count: 0, reconciliation_status: "INTERNAL_AUTHORITATIVE",
    limits: { max_open_orders: 5, max_order_shares: 100, max_position_shares: 500 } },
  data_health: { state: "PASS", detail: "Loopback mock fixture", simulation_model: "MOCK" },
  reconciliation_status: "INTERNAL_AUTHORITATIVE",
  exposure: { gross_shares: 380, net_shares: 380 },
  pnl: { realized_display: "1,284.40", unrealized_display: "4,002.00", total_display: "5,286.40" },
  session: { session_id: "session-test", paper_account_id: "paper-test", execution_mode: "INTERNAL_SIMULATION", execution_authority: "PAPER_ONLY", starting_cash_minor: 10_000_000 },
};
const researchAnalytics = {
  as_of_context: AS_OF, authority_boundary: "READ_ONLY_RESEARCH_VISUALIZATION", disclaimer: "Loopback mock transport. Research only.",
  epistemic_class: "RESEARCH_PROJECTION",
  panels: Object.fromEntries(["attention_tiers", "squeeze_outcomes", "squeeze_historical_cohort", "strategy_outcomes", "risk_decisions"].map((key) => [key, {
    available: false, reason: "No admitted result in the loopback mock transport", provenance: { source: "MOCK_TRANSPORT", as_of: NOW }, series: [],
  }])),
};
const researchModels = {
  authority_boundary: "READ_ONLY_RESEARCH_VISUALIZATION", disclaimer: "Loopback mock transport. Research only.",
  epistemic_class: "RESEARCH_PROJECTION", walk_forward_fold_count: 0, preregistration_status: "UNAVAILABLE",
  model_summary: {}, strategy_spec: {}, dataset_manifest: {}, preregistration: {},
  interpretation_summary: { abstention_count: 0, signal_count: 0, total_at_cutoff: 0 }, interpretations: [], as_of_context: AS_OF,
};
const researchSimulation = {
  authority_boundary: "READ_ONLY_RESEARCH_VISUALIZATION", mode_label: "CONTROLLED SIMULATION — MOCK TRANSPORT",
  disclaimer: "Loopback mock transport. No historical results.", epistemic_class: "RESEARCH_PROJECTION", risk_policy_id: null,
  ledger_summary: { cash_minor: null, position_shares: null, realized_pnl_minor: null, entry_count: 0 },
  risk_decisions: [], fills: [], orders: [], intents: [], attributions: [], reconciliation: {}, as_of_context: AS_OF,
};
const providerHealth = {
  available: true, data_mode: "BROKER_DELAYED", reason: "Loopback mock transport — not a provider",
  lifecycle: { connection_state: "CONNECTED", provider_role: "OBSERVATION", execution_use: "NONE", sdk_version: "mock", market_session: "CLOSED" },
  metrics: { quote_count: 0, stale_quote_count: 0 }, quota: { active_count: 0, max_quota: 0, remaining: 0 },
  scope_symbols: ["AAPL", "MSFT", "NVDA"], provider_summary: { provider: "MOCK_TRANSPORT", opend: "NOT_APPLICABLE", execution_eligibility: "NONE", quote_lag_ms_p50: null, quote_lag_ms_p95: null, trade_lag_ms_p50: null, trade_lag_ms_p95: null },
  channels: [],
};
const operatorConfig = {
  schema_version: "mock/1", secrets_included: false,
  providers: [
    { provider: "market_data", label: "Market data", fields: [{ key: "endpoint", label: "Endpoint", sensitive: false, configured: false, value: "not configured" }] },
    { provider: "assistant", label: "Assistant", fields: [{ key: "provider", label: "Provider", sensitive: false, configured: false, value: "grounded.evidence" }] },
  ],
};

function send(res, status, body) {
  const payload = JSON.stringify(body);
  res.writeHead(status, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" });
  res.end(payload);
}

const server = http.createServer((req, res) => {
  const url = new URL(req.url ?? "/", `http://127.0.0.1:${PORT}`);
  const path = url.pathname;
  if (req.method === "GET" && path === "/auth/status") return send(res, 200, { session_required: false, enforcement_mode: "LOOPBACK_TRUST" });
  if (req.method === "GET" && path === "/auth/session") return send(res, 200, { authenticated: true, enforcement_mode: "LOOPBACK_TRUST", role_enforcement_status: "MODEL_ONLY_NOT_ENFORCED", principal_id: "mock", role: "OPERATOR" });
  if (req.method === "GET" && path === "/context") return send(res, 200, context);
  if (req.method === "GET" && path === "/state/startup") return send(res, 200, { crash_recovery: null });
  if (req.method === "GET" && path === "/replay/session") return send(res, 404, { error: "No replay session", reason_code: "NOT_FOUND", error_category: "NOT_FOUND" });
  if (req.method === "GET" && path === "/attention") return send(res, 200, { items: [], feed_status: "EMPTY" });
  if (req.method === "GET" && path === "/provider/health") return send(res, 200, providerHealth);
  if (req.method === "GET" && path === "/operator/config") return send(res, 200, operatorConfig);
  if (req.method === "GET" && path === "/operator/diagnostics") return send(res, 200, { readiness: { state: "READY" }, lifecycle: { state: "RUNNING" }, generated_at: NOW });
  if (req.method === "GET" && path === "/operator/lifecycle/status") return send(res, 200, { state: "RUNNING" });
  if (req.method === "GET" && path === "/operator/readiness") return send(res, 200, { state: "READY" });
  if (req.method === "GET" && path === "/paper/portfolio") return send(res, 200, portfolio);
  if (req.method === "GET" && path === "/paper/order-history") return send(res, 200, { as_of_context: portfolio.as_of_context, orders: [], fills: [], next_cursor: null, total_count: 0, page_size: 25 });
  if (req.method === "GET" && path === "/research/analytics") return send(res, 200, researchAnalytics);
  if (req.method === "GET" && path === "/research/models") return send(res, 200, researchModels);
  if (req.method === "GET" && path === "/research/simulation") return send(res, 200, researchSimulation);
  if (req.method === "GET" && path === "/screener/config") return send(res, 200, config);
  if (req.method === "POST" && path === "/screener/config") return send(res, 200, { result: true, saved: [] });
  if (req.method === "GET" && path === "/screener/window") return send(res, 200, { schema_version: "screener/1.0.0", generated_at: NOW, market_session: "CLOSED", quotes: {}, active: 0, cap: 32 });
  if (req.method === "POST" && path === "/screener/window") return send(res, 200, { schema_version: "screener/1.0.0", generated_at: NOW, market_session: "CLOSED", quotes: {}, active: 0, cap: 32 });
  if (req.method === "POST" && path === "/screener/window/release") return send(res, 200, { released: true });
  if (req.method === "GET" && path === "/screener") {
    const universe = url.searchParams.get("universe") ?? "US_EQUITIES";
    const rows = rowsByUniverse[universe] ?? [];
    return send(res, 200, {
      schema_version: "screener/1.0.0", universe, generated_at: NOW, universe_as_of: NOW, screener_as_of: NOW,
      market_session: "CLOSED", result_count: rows.length, unfiltered_count: rows.length, offset: 0, limit: 200,
      returned: rows.length, has_more: false, evaluation: "CATALOG", snapshot: null,
      source_error: null, provider_health: [{ provider: "MOCK_TRANSPORT", state: "DEGRADED", reason: "Loopback test transport; not a market provider" }],
      rows,
    });
  }
  if (req.method === "GET" && path === "/symbols/search") return send(res, 200, { query: url.searchParams.get("q") ?? "", results: [] });
  if (req.method === "GET" && path === "/instruments/search") return send(res, 200, { query: url.searchParams.get("q") ?? "", results: [] });
  if (req.method === "GET" && path === "/assistant/status") return send(res, 200, { available: true, provider: "grounded.evidence", mode: "GROUNDED" });
  return send(res, 404, { error: `No mock route for ${req.method} ${path}`, reason_code: "NOT_FOUND", error_category: "NOT_FOUND" });
});
server.listen(PORT, "127.0.0.1", () => {
  console.log(`lane-a mock transport listening on http://127.0.0.1:${PORT}`);
});
