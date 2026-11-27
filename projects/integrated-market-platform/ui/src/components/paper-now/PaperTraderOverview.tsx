import type { ReactNode } from "react";
import type { PaperAutomationReport, PaperAutomationStatus } from "../../api/paperAutomation";
import { resolveSemanticState } from "../../state/semanticState";
import { StatePill } from "../imp-ui/StatePill";

export type PaperTraderOverviewProps = {
  status?: PaperAutomationStatus;
  statusState: "loading" | "ready" | "error";
  report?: PaperAutomationReport;
  reportState: "loading" | "ready" | "error";
};

const money = (minor: number | null | undefined) =>
  minor == null ? "Unavailable" : `${minor < 0 ? "−" : ""}$${(Math.abs(minor) / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const count = (value: number | null | undefined) => value == null ? "Unavailable" : value.toLocaleString("en-US");
const stamp = (value: string | null | undefined) => value ? new Date(value).toLocaleString("en-US", { timeZone: "America/New_York", dateStyle: "medium", timeStyle: "short" }) : "Unavailable";
const marketStamp = (value: number | null | undefined) => value == null ? "Unavailable" : new Date(value / 1_000_000).toLocaleString("en-US", { timeZone: "America/New_York", dateStyle: "medium", timeStyle: "short" });

const BLOCKER_EXPLANATIONS: Record<string, string> = {
  PAPER_EXECUTION_ENVIRONMENT_DISABLED: "Paper execution is disabled in the installed environment.",
  LIVE_INTERNAL_SIMULATION_ENVIRONMENT_DISABLED: "The live-data Paper composition is not authorized.",
  LIVE_INTERNAL_SIMULATION_DEFERRED: "Execution through the live-data Paper composition is deferred.",
  EXECUTION_AUTHORITY_BLOCKED: "The ledger is refusing Paper execution authority.",
  RESTORED_SESSION_EXECUTION_DEFERRED: "This restored session must be explicitly activated before it can trade.",
  PAPER_AUTHORITY_UNAVAILABLE: "The backend cannot establish Paper execution authority.",
  LIVE_EXECUTION_ENVIRONMENT_ENABLED: "A live-execution gate is set, so autonomous Paper trading is blocked.",
  BROKER_PAPER_ENVIRONMENT_ENABLED: "A broker-Paper gate is set, so internal-only automation is blocked.",
  EXECUTION_MODE_NOT_INTERNAL_SIMULATION: "The account is not using the internal simulator.",
  EXECUTION_PROVIDER_NOT_INTERNAL: "The account is not bound to the internal execution provider.",
  ACTIVE_PAPER_EXPERIMENT_REQUIRED: "There is no active Paper experiment for this controller.",
  AUTOMATION_ACCOUNT_MISMATCH: "The controller policy and current Paper account do not match.",
  PAPER_RISK_POLICY_CHANGED: "The account risk policy changed after this controller was configured.",
  RUNNING_ELSEWHERE: "Another process owns this Paper controller.",
  CONTROLLER_NOT_ALIVE: "The controller should be running, but its worker is not alive.",
  LIVE_RUNTIME_UNAVAILABLE: "The live market-data runtime is unavailable.",
  LIVE_FEED_UNHEALTHY: "The market-data connection is not healthy enough for trading.",
  LIVE_FEED_SILENT: "The market-data connection is open but no fresh events are arriving.",
  EVIDENCE_READ_FAILED: "The trader could not read the market evidence it needs.",
  CYCLE_OVERDUE: "The controller has missed its expected evaluation heartbeat.",
  ENTRY_WINDOW_CLOSED: "New entries are closed for this market session.",
  DAY_START_EQUITY_UNAVAILABLE: "The session's starting equity is unavailable, so risk cannot be evaluated.",
  DAILY_LOSS_LIMIT: "The owner's daily-loss limit has halted new entries.",
  SHORT_MAINTENANCE_MARGIN_BREACH: "A short position needs a maintenance-margin cover.",
  AUTONOMOUS_SPENDING_NOT_AUTHORIZED: "Unattended AI spending is not authorized.",
  AI_COVERAGE_BUDGET_INSUFFICIENT: "The approved AI budget cannot cover the planned evaluation.",
  LOCAL_RUNTIME_ARCHIVE_NOT_FOUND: "The pinned local runtime trust archive is missing.",
  LOCAL_ARTIFACT_VERIFICATION_UNAVAILABLE: "The local AI artifacts could not be verified.",
};

function explainCode(code: string): string {
  if (code.startsWith("BATCH_FAILED:")) {
    return `The local AI evaluation failed. ${explainCode(code.slice("BATCH_FAILED:".length))}`;
  }
  return BLOCKER_EXPLANATIONS[code] ?? "The server reported a condition that prevents normal operation.";
}

function DiagnosticCode({ code }: { code: string }) {
  return <details className="paper-trader-diagnostic"><summary>Diagnostic code</summary><code>{code}</code></details>;
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return <div className="paper-trader-fact"><dt>{label}</dt><dd>{children}</dd></div>;
}

/** Primary Paper overview: operational truth first, diagnostics behind a disclosure. */
export function PaperTraderOverview({ status: observedStatus, statusState, report: observedReport, reportState }: PaperTraderOverviewProps) {
  // React Query may retain the last successful body after a refetch error. It is evidence of the failed read, not current truth.
  const status = statusState === "error" ? undefined : observedStatus;
  const report = reportState === "error" ? undefined : observedReport;
  const primary = status ? resolveSemanticState("paperAutomation", status.status) : resolveSemanticState("paperAutomation", "UNAVAILABLE");
  const authority = status?.authority;
  const authorityState = authority ? resolveSemanticState("executionAuthority", authority.allowed ? "PAPER_ONLY" : "BLOCKED") : resolveSemanticState("executionAuthority", "BLOCKED");
  const provider = status?.provider ? resolveSemanticState("providerHealth", status.provider.state) : resolveSemanticState("providerHealth", "UNAVAILABLE");
  const valuation = status?.risk?.valuation_quality ? resolveSemanticState("dataHealth", status.risk.valuation_quality, { dataMode: status.authority?.data_mode }) : resolveSemanticState("dataHealth", "UNAVAILABLE");
  const ai = status?.engine ? resolveSemanticState("paperAutomation", status.engine.state) : resolveSemanticState("paperAutomation", "UNAVAILABLE");
  const blockers = status?.blockers ?? [];
  const positions = status?.positions ?? [];
  const risk = status?.risk;
  const clocks = report?.time_context;
  const recentIntents = status?.recent_intents ?? [];
  const lastCycleActions = status?.last_cycle?.actions ?? [];

  return <section className="paper-trader-overview" aria-labelledby="paper-trader-heading">
    <header className="paper-trader-overview-header">
      <div><span className="paper-eyebrow">Autonomous US stock trader</span><h2 id="paper-trader-heading">Trader status</h2></div>
      <div className="paper-trader-header-actions">
        <a href="#stock-discovery">Stock discovery</a>
        <StatePill tone={primary.tone} label={primary.label} raw={status?.status} />
      </div>
    </header>
    {statusState === "error" && <p role="alert">Trader status is unavailable. No authority or activity is inferred from this failed read.</p>}
    <dl className="paper-trader-facts">
      <Fact label="Operating">{status?.status_label ?? (statusState === "loading" ? "Loading…" : "Unavailable")}</Fact>
      <Fact label="Authorized"><StatePill tone={authorityState.tone} label={authority?.allowed ? "Internal simulation authorized" : "Not authorized"} raw={authority?.execution_authority} size="sm" />{authority && authority.blockers.length > 0 ? <span className="paper-trader-detail">{authority.blockers.join(", ")}</span> : null}</Fact>
      <Fact label="Market session">{status?.session ? `${status.session.label} · ${status.session.session_date}${status.session.minutes_to_close != null ? ` · ${status.session.minutes_to_close} min to close` : ""}` : "Unavailable"}</Fact>
      <Fact label="Market data"><StatePill tone={provider.tone} label={provider.label} raw={status?.provider?.state} size="sm" /><span className="paper-trader-detail">Portfolio marks: {valuation.label}</span></Fact>
      <Fact label="Local AI"><StatePill tone={ai.tone} label={ai.label} raw={status?.engine?.state} size="sm" />{status?.engine?.reason ? <><span className="paper-trader-detail">{explainCode(status.engine.reason)}</span><DiagnosticCode code={status.engine.reason} /></> : null}</Fact>
      <Fact label="Controller">{status ? `${status.armed ? "Armed" : "Not armed"} · desired ${status.desired_state} · worker ${status.liveness?.worker_alive ? "alive" : "not alive"}` : "Unavailable"}</Fact>
    </dl>

    <div className="paper-trader-explanation">
      <h3>{blockers.length ? "Why it is not trading" : "Current blockers"}</h3>
      {!status ? <p>Trader status is unavailable; no blocker or activity is inferred from this failed or pending read.</p>
        : blockers.length ? <ul>{blockers.map((blocker, index) => <li key={`${blocker.category}-${blocker.code}-${index}`}><strong>{blocker.category}</strong> · {explainCode(blocker.code)}<DiagnosticCode code={blocker.code} /></li>)}</ul>
        : <p>No open blockers were reported. This does not assert that a model decision or fill occurred.</p>}
      {status?.universe?.last_result?.reason ? <div className="paper-trader-universe">Last universe run: <strong>{explainCode(status.universe.last_result.reason)}</strong><DiagnosticCode code={status.universe.last_result.reason} /></div> : null}
    </div>

    <div className="paper-trader-summary-grid">
      <section aria-labelledby="paper-trader-positions"><h3 id="paper-trader-positions">Positions</h3>
        {!status ? <p>Positions unavailable.</p> : positions.length ? <ul>{positions.map((position) => <li key={position.instrument_id}><strong>{position.instrument_id}</strong> · {position.side} {position.quantity} · unrealized {money(position.unrealized_pnl_minor)}</li>)}</ul> : <p>No open simulated positions.</p>}
      </section>
      <section aria-labelledby="paper-trader-risk"><h3 id="paper-trader-risk">Simulated risk</h3>
        {risk ? <dl><div><dt>Equity</dt><dd>{money(risk.equity_minor)}</dd></div><div><dt>Day P&amp;L</dt><dd>{money(risk.day_pnl_minor)}</dd></div><div><dt>Exposure</dt><dd>{money(risk.exposure_minor)} / {money(risk.max_aggregate_exposure_minor)}</dd></div><div><dt>Open positions</dt><dd>{count(risk.open_positions)} / {count(risk.max_open_positions)}</dd></div></dl> : <p>Risk utilization unavailable.</p>}
      </section>
      <section aria-labelledby="paper-trader-results"><h3 id="paper-trader-results">Recorded simulated results</h3>
        {reportState === "error" ? <p role="alert">Report unavailable; last successful values are not presented as current.</p> : report ? <dl><div><dt>Fills</dt><dd>{count(report.fills.count)}</dd></div><div><dt>Realized P&amp;L</dt><dd>{money(report.outcomes.realized_pnl_minor)}</dd></div><div><dt>Total P&amp;L</dt><dd>{money(report.portfolio.total_pnl_minor)}</dd></div><div><dt>Report generated</dt><dd>{stamp(report.generated_at)}</dd></div></dl> : <p>Loading simulated results…</p>}
      </section>
    </div>

    <section className="paper-trader-activity" aria-labelledby="paper-trader-activity-heading">
      <h3 id="paper-trader-activity-heading">Autonomous activity</h3>
      {recentIntents.length ? <ul>
        {recentIntents.slice(0, 8).map((intent) => <li key={intent.intent_id}>
          <strong>{intent.instrument_id}</strong> · {intent.action} · {intent.state}
          <span className="paper-trader-detail">{intent.decision_origin ? `${intent.decision_origin} · ` : ""}{intent.reason_codes.join(", ") || "No reason codes recorded"}</span>
          {intent.filled_quantity ? <span className="paper-trader-detail">Filled {intent.filled_quantity} at {intent.fill_price_minor == null ? "unavailable price" : money(intent.fill_price_minor)} · {stamp(intent.updated_at)}</span> : null}
        </li>)}
      </ul> : lastCycleActions.length ? <ul>
        {lastCycleActions.slice(0, 8).map((action, index) => <li key={`${action.instrument_id}-${index}`}>
          <strong>{action.instrument_id}</strong> · {action.action} · {action.outcome}
          <span className="paper-trader-detail">{action.reason_codes.join(", ") || "No reason codes recorded"}</span>
        </li>)}
      </ul> : <p>No autonomous intents or last-cycle actions were recorded. Controller status alone does not imply a decision or fill.</p>}
    </section>

    {clocks && <details className="paper-trader-clocks"><summary>Market and report clocks</summary><dl>
      <div><dt>Newest market event</dt><dd>{marketStamp(clocks.market_event_time_ns.newest)}</dd></div>
      <div><dt>Newest market receive</dt><dd>{marketStamp(clocks.market_receive_time_ns.newest)}</dd></div>
      <div><dt>Newest market available</dt><dd>{marketStamp(clocks.market_available_time_ns.newest)}</dd></div>
      <div><dt>Portfolio valuation</dt><dd>{marketStamp(clocks.portfolio_valuation_time_ns)}</dd></div>
      <div><dt>Controller cycle</dt><dd>{stamp(clocks.controller_last_cycle_completed_at)}</dd></div>
    </dl><p>A new report does not make old market data fresh.</p></details>}
  </section>;
}
