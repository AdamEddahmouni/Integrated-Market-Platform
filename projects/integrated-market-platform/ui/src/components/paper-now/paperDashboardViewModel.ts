import type { AttentionItem, PaperPortfolioResponse } from "../../api/client";

export type PaperRiskMetric = { id: string; label: string; value: string; detail?: string; available: boolean; percent?: number };
export type PaperException = { code: string; severity: 0 | 1 | 2; message: string; detail?: string };
export type LimitUtilization = { raw: number; limit: number; percent: number; available: boolean };

const HEALTHY = new Set(["PASS", "HEALTHY", "CURRENT", "AVAILABLE"]);
/**
 * Mark-quality vocabulary is NOT the data-health vocabulary. `FRESH`, `LIVE`,
 * `SNAPSHOT`, and `REPLAY` are healthy marks; only staleness or an unreadable
 * mark warrants operator attention. Reusing `HEALTHY` here raised a false
 * attention alarm on every correctly-marked position.
 */
const HEALTHY_MARK = new Set([
  "PASS",
  "HEALTHY",
  "CURRENT",
  "AVAILABLE",
  "FRESH",
  "LIVE",
  "SNAPSHOT",
  "REPLAY",
  "NOT_APPLICABLE",
]);
const RECONCILED = new Set(["PASS", "HEALTHY", "CLEAN", "RECONCILED", "INTERNAL_AUTHORITATIVE"]);
const HEALTHY_RISK_DECISION = new Set(["PASS", "ALLOW", "APPROVE", "RESIZE"]);
const PROBLEM_ORDER_STATE = /(BLOCKED|REJECTED|WAITING|FAILED)/;

function asRecord(value: unknown): Record<string, unknown> | undefined {
  return value && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : undefined;
}

function recordString(value: unknown, keys: string[]): string | undefined {
  const row = asRecord(value);
  if (!row) return undefined;
  for (const key of keys) if (typeof row[key] === "string" && row[key]) return row[key] as string;
  return undefined;
}

function recordStrings(value: unknown, key: string): string[] {
  const candidate = asRecord(value)?.[key];
  return Array.isArray(candidate) ? candidate.filter((item): item is string => typeof item === "string" && item.length > 0) : [];
}

export function sortPaperCandidates(items: AttentionItem[]): AttentionItem[] {
  return [...items].sort((left, right) => left.priority_rank - right.priority_rank);
}

export function nextPaperCandidateId(items: AttentionItem[], currentId: string | null): string | null {
  const eligible = sortPaperCandidates(items).filter((item) => Boolean(item.instrument_id?.trim()));
  if (currentId && eligible.some((item) => item.attention_id === currentId)) return currentId;
  return eligible[0]?.attention_id ?? null;
}

export function formatMinorCurrency(minor: number, currency: string): string | null {
  if (!Number.isFinite(minor) || !currency) return null;
  try {
    return new Intl.NumberFormat("en-US", { style: "currency", currency }).format(minor / 100);
  } catch { return null; }
}

function utilization(raw: number, limit: number): LimitUtilization {
  const available = Number.isFinite(raw) && Number.isFinite(limit) && limit > 0;
  return { raw, limit, available, percent: available ? Math.min(100, Math.max(0, (Math.abs(raw) / limit) * 100)) : 0 };
}

/**
 * Total P&L as the backend states it. `null` means a position has no current mark, so no total exists:
 * realized P&L is never shown in its place. A total is also withheld whenever a component is unavailable
 * (unknown is not zero): a payload that carries a P&L block without an unrealized figure has no total.
 * Only a payload with no P&L block at all (older demo shape) falls back to realized.
 */
export function totalPnlDisplay(data: PaperPortfolioResponse, realized: string): string | null {
  const stated = data.pnl?.total_display;
  if (stated === null) return null;
  if (data.pnl && (data.pnl.unrealized_display == null || data.pnl.unrealized_display === "")) return null;
  return stated === undefined ? realized : stated;
}

export type PaperFinancialMetric = { id: string; label: string; value: string; available: boolean };

export function paperFinancialSummary(portfolio?: PaperPortfolioResponse): PaperFinancialMetric[] {
  if (!portfolio) return [
    { id: "equity", label: "Equity", value: "Unavailable", available: false },
    { id: "cash", label: "Cash", value: "Unavailable", available: false },
    { id: "realized", label: "Realized P&L", value: "Unavailable", available: false },
    { id: "unrealized", label: "Unrealized P&L", value: "Unavailable", available: false },
    { id: "positions", label: "Open positions", value: "Unavailable", available: false },
    { id: "orders", label: "Working orders", value: "Unavailable", available: false },
  ];
  const currency = portfolio.account.currency;
  const cash = formatMinorCurrency(portfolio.account.cash_minor, currency) ?? "Unavailable";
  const realized = formatMinorCurrency(portfolio.account.realized_pnl_minor, currency) || portfolio.account.realized_pnl_display || "Unavailable";
  const marksComplete = portfolio.positions.every((position) => position.market_value_minor != null);
  const unrealizedComplete = portfolio.positions.every((position) => position.unrealized_pnl_minor != null);
  const equityMinor = marksComplete
    ? portfolio.account.cash_minor + portfolio.positions.reduce((sum, position) => sum + (position.market_value_minor ?? 0), 0)
    : null;
  const unrealizedMinor = unrealizedComplete
    ? portfolio.positions.reduce((sum, position) => sum + (position.unrealized_pnl_minor ?? 0), 0)
    : null;
  return [
    { id: "equity", label: "Equity", value: equityMinor == null ? "Unavailable" : (formatMinorCurrency(equityMinor, currency) ?? "Unavailable"), available: equityMinor != null },
    { id: "cash", label: "Cash", value: cash, available: cash !== "Unavailable" },
    { id: "realized", label: "Realized P&L", value: realized, available: realized !== "Unavailable" },
    { id: "unrealized", label: "Unrealized P&L", value: unrealizedMinor == null ? "Unavailable" : (formatMinorCurrency(unrealizedMinor, currency) ?? "Unavailable"), available: unrealizedMinor != null },
    { id: "positions", label: "Open positions", value: String(portfolio.positions.length), available: true },
    { id: "orders", label: "Working orders", value: String(portfolio.risk.open_order_count), available: true },
  ];
}

export function paperRiskMetrics(portfolio: PaperPortfolioResponse): PaperRiskMetric[] {
  const totalPnl = totalPnlDisplay(portfolio, portfolio.account.realized_pnl_display);
  const largest = Math.max(0, ...portfolio.positions.map((position) => Math.abs(position.quantity)));
  const positionUse = utilization(largest, portfolio.risk.limits.max_position_shares);
  const orderUse = utilization(portfolio.risk.open_order_count, portfolio.risk.limits.max_open_orders);
  const buyingPower = formatMinorCurrency(portfolio.account.buying_power_minor, portfolio.account.currency);
  return [
    { id: "total-pnl", label: "Total P&L", value: totalPnl ?? "Unavailable", available: totalPnl !== null },
    { id: "buying-power", label: "Buying power", value: buyingPower ?? "Unavailable", available: buyingPower !== null },
    { id: "gross-exposure", label: "Gross exposure", value: `${portfolio.exposure?.gross_shares ?? 0} sh`, available: true },
    { id: "largest-position", label: "Largest position", value: positionUse.available ? `${positionUse.raw} / ${positionUse.limit} sh` : "Unavailable", detail: positionUse.available ? "Position share limit" : "Position limit unavailable", available: positionUse.available, percent: positionUse.available ? positionUse.percent : undefined },
    { id: "open-orders", label: "Open orders", value: orderUse.available ? `${orderUse.raw} / ${orderUse.limit}` : "Unavailable", detail: orderUse.available ? "Open-order limit" : "Open-order limit unavailable", available: orderUse.available, percent: orderUse.available ? orderUse.percent : undefined },
  ];
}

export function derivePaperExceptions(portfolio: PaperPortfolioResponse): PaperException[] {
  const rows: Array<PaperException & { sourceOrder: number }> = [];
  let sourceOrder = 0;
  const add = (item: PaperException) => rows.push({ ...item, sourceOrder: sourceOrder++ });
  if (portfolio.risk.kill_switch_active) add({ code: "KILL_SWITCH_ACTIVE", severity: 0, message: "Kill switch is active." });
  const health = portfolio.data_health.state.toUpperCase();
  if (!HEALTHY.has(health)) add({ code: `DATA_${health}`, severity: 0, message: `Data health is ${health}.`, detail: portfolio.data_health.detail });
  const reconciliation = (portfolio.reconciliation_status ?? portfolio.risk.reconciliation_status).toUpperCase();
  if (!RECONCILED.has(reconciliation)) add({ code: `RECONCILIATION_${reconciliation}`, severity: 0, message: `Reconciliation is ${reconciliation}.` });
  const lastDecision = asRecord(portfolio.risk.last_decision);
  const decisionPayload = asRecord(lastDecision?.decision) ?? lastDecision;
  const decision = recordString(decisionPayload, ["risk_status", "decision", "status"]);
  const normalizedDecision = decision?.toUpperCase();
  const decisionReasons = recordStrings(decisionPayload, "reason_codes");
  if (decision && normalizedDecision && !HEALTHY_RISK_DECISION.has(normalizedDecision)) add({
    code: `RISK_${normalizedDecision}`,
    severity: 1,
    message: `Last risk decision: ${decision}.`,
    detail: decisionReasons.length ? decisionReasons.join(", ") : recordString(decisionPayload, ["reason_code", "reason", "decision_code"]),
  });
  portfolio.orders.forEach((order) => {
    const state = recordString(order, ["state", "status", "order_state"]);
    if (state && PROBLEM_ORDER_STATE.test(state.toUpperCase())) add({ code: `ORDER_${state.toUpperCase()}`, severity: 1, message: `Order ${recordString(order, ["order_id", "id"]) ?? "state"}: ${state}.` });
  });
  portfolio.positions.forEach((position) => {
    const quality = position.mark_quality?.toUpperCase();
    if (quality && !HEALTHY_MARK.has(quality)) add({ code: `MARK_${quality}`, severity: 2, message: `${position.symbol} mark is ${quality}.` });
  });
  return rows.sort((left, right) => left.severity - right.severity || left.sourceOrder - right.sourceOrder).slice(0, 5).map(({ sourceOrder: _sourceOrder, ...item }) => item);
}
