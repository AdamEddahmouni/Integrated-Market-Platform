/**
 * Fixture API for the Screener browser gate. It answers the endpoints the page needs with a fixed LIVE-looking payload so
 * the gate exercises the real built bundle without a backend. The production API is never contacted.
 */
import { createServer } from "node:http";

const now = () => new Date().toISOString();
const field = (value, state = "SNAPSHOT") => ({ value, source: "FINVIZ_ELITE", state, as_of: now(), basis: "SNAPSHOT" });
const listed = [["AAPL", "Apple Inc"], ["MSFT", "Microsoft Corp"], ["NVDA", "NVIDIA Corp"], ["AMZN", "Amazon.com Inc"],
  ["GOOGL", "Alphabet Inc Class A"], ["META", "Meta Platforms Inc"], ["TSLA", "Tesla Inc"], ["AMD", "Advanced Micro Devices"],
  ["AVGO", "Broadcom Inc"], ["NFLX", "Netflix Inc"], ["COST", "Costco Wholesale Corp"], ["ADBE", "Adobe Inc"]];
const rows = listed.map(([symbol, company], index) => ({
  instrument: { instrument_id: symbol, venue_id: "US_EQUITY", asset_class: "EQUITY", instrument_kind: "TRADABLE_SECURITY" },
  symbol, company, sector: "Technology", industry: "Software", country: "US", decision_inputs: [],
  fields: { price: field(100 + index * 7.3), change_pct: field(index % 2 ? -1.2 : 2.4), volume: field(1_000_000 + index * 100_000),
    rel_volume: field(1 + index / 10), market_cap: field(1e9 * (index + 1)), rsi_14: field(40 + (index % 30)) },
}));
const columns = ["symbol", "price", "change_pct", "volume", "rel_volume", "market_cap", "rsi_14", "bid", "ask", "spread_pct"];
const fields = Object.fromEntries(columns.map((key) => [key,
  { execution: ["bid", "ask", "spread_pct"].includes(key) ? "LIVE_WINDOW" : "SNAPSHOT", sortable: !["bid", "ask", "spread_pct"].includes(key), filterable: true }]));
const config = { schema_version: 2, persistence_available: true,
  universes: [{ id: "US_EQUITIES", label: "US Equities", asset_class: "EQUITY", instrument_kind: "TRADABLE_SECURITY", source: "FINVIZ_ELITE",
    session_model: "US_EQUITY", default_sort: "volume", default_columns: columns,
    views: { Overview: columns, Performance: ["symbol", "price", "change_pct", "rel_volume"], Custom: ["symbol", "price"] },
    view_order: ["Overview", "Performance", "Custom"], quote_capability: "US_EQUITY_L1", bars_capability: "US_EQUITY_CURRENT_KLINE",
    panels: ["order_flow", "cvd", "level2", "charts", "futures", "ai_screener"], fields }],
  query: { default_limit: 50, max_limit: 200 },
  catalog: [{ field: "price", label: "Price", category: "Price & Movement", type: "number", unit: "USD", operators: ["gt", "lt", "between"],
    universes: ["US_EQUITIES"], availability: "SNAPSHOT" }],
  presets: [], saved: [], last: null, preview_layout: { version: 1, open: true, width: 400 } };
const screener = () => ({ schema_version: "screener/1.0.0", universe: "US_EQUITIES", generated_at: now(), market_session: "REGULAR",
  universe_as_of: now(), screener_as_of: now(), result_count: rows.length, unfiltered_count: rows.length, offset: 0, limit: 50,
  returned: rows.length, has_more: false, result_set_id: "gate-set", source_error: null,
  provider_health: [{ provider: "FINVIZ_ELITE", state: "HEALTHY", reason: null }], rows });
const activeRun = { schema_version: "screener-ai-screener-run/2.0.0", run_id: "run-1", account_id: "acct",
  progress: { batches_completed: 2, batches_planned: 5, rows_assessed: 8 }, stop_requested: false, state: "RUNNING", joined: true,
  scope: { universe: "US_EQUITIES", search: "", sort: "volume", descending: true, filters: [] },
  stage: "ASSESSING_ROWS", stage_order: ["PLANNING", "ASSESSING_ROWS"], stages: [], started_at: now(), finished_at: null,
  elapsed_ms: 42_000, engine: { provider_id: "anthropic", model_id: "claude-sonnet", runtime: "PAID" },
  timeout_seconds: 900, typical_latency_ms: null, typical_latency_samples: 0, intake_count: 12, sufficient_count: 12,
  packet_bytes: 4096, summary: null, result: null, error: null };
const runs = { schema_version: "screener-ai-screener-runs/2.0.0", interrupted: [], state: "RUNNING",
  ai: { state: "READY", reason: null, provider_id: "anthropic", model_id: "claude-sonnet", runtime: "PAID" },
  budget: { day: "2026-11-11", tokens: 4096, max_tokens: 200_000, requests: 2, max_requests: 50, headroom: 195_904, requests_left: 48,
    run_size: 4096, run_size_basis: "plan", runs_left: 12, resets_at: new Date(Date.now() + 3_600_000).toISOString(), held_tokens: 4096, held_requests: 1 },
  active: activeRun, latest: null };

const reply = (res, status, body) => { res.writeHead(status, { "Content-Type": "application/json", "Cache-Control": "no-store" }); res.end(JSON.stringify(body)); };
const body = (req) => new Promise((resolve) => { let raw = ""; req.on("data", (chunk) => { raw += chunk; }); req.on("end", () => { try { resolve(raw ? JSON.parse(raw) : {}); } catch { resolve({}); } }); });

export function createStubServer() {
  return createServer(async (req, res) => {
    const url = new URL(req.url, "http://127.0.0.1");
    if (url.pathname === "/context") return reply(res, 200, { as_of_context: { mode: "LIVE", data_mode: "LIVE_OBSERVATIONAL", execution_mode: "NONE",
      execution_authority: "BLOCKED", as_of_time: now(), timezone: "America/New_York", controlled_replay: false, not_live_market_data: false },
      capability_states: [], quality_summary: { state: "OK" }, scope_symbols: [] });
    if (url.pathname === "/state/startup") return reply(res, 200, {});
    if (url.pathname === "/screener/ai-screener/runs/active") return reply(res, 200, runs);
    if (url.pathname === "/screener/reevaluation/status") return reply(res, 404, { detail: "not stubbed" });
    if (url.pathname === "/screener/config" && req.method === "GET") return reply(res, 200, config);
    if (url.pathname === "/screener/config") {
      const sent = await body(req);
      if (sent.action === "preview_layout") return reply(res, 200, { result: { version: 1, open: sent.layout?.open ?? true, width: sent.layout?.width ?? 400 } });
      if (sent.action === "panel_layout") return reply(res, 200, { result: sent.layout });
      if (sent.action === "last") return reply(res, 200, { result: { id: "gate-last", version: 1, name: "Last Used", universe: "US_EQUITIES", filters: [], view: "Overview",
        sort: { field: "volume", descending: true }, columns: { visible: columns, order: columns, widths: {}, pinned: ["symbol"] } }, saved: [] });
      return reply(res, 200, { result: false, saved: [], views: [] });
    }
    if (url.pathname === "/screener/window" && req.method === "POST") {
      const sent = await body(req); const quotes = {};
      for (const symbol of sent.symbols ?? []) {
        const index = rows.findIndex((row) => row.symbol === symbol); if (index < 0) continue;
        quotes[symbol] = { state: "LIVE", session_state: "REGULAR", decision_inputs: [], fields: { price: field(100 + index * 7.3, "LIVE"),
          bid: field(99 + index * 7.3, "LIVE"), ask: field(101 + index * 7.3, "LIVE"), spread_pct: field(0.02, "LIVE") } };
      }
      return reply(res, 200, { schema_version: "screener/1.0.0", generated_at: now(), market_session: "REGULAR", active: Object.keys(quotes).length, cap: 32, quotes });
    }
    if (url.pathname === "/screener/window/release") return reply(res, 200, { released: true });
    if (url.pathname === "/screener") return reply(res, 200, screener());
    return reply(res, 404, { detail: `not stubbed: ${url.pathname}` });
  });
}
