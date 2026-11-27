import type { PaperAutomationReport, PaperAutomationStatus } from "../../api/paperAutomation";

const REASONS: Record<string, string> = {
  BOUNDED_PROPOSAL_ACCEPTED: "The server accepted the bounded proposal; execution still required preview, risk and submit.",
  PRETRADE_REDUCED_REPREVIEW_NEXT_CYCLE: "Pre-trade risk reduced the requested size. No order was submitted; a fresh preview is required next cycle.",
  PAPER_ORDER_SUBMITTED_INTERNAL_SIMULATION: "The order was submitted to the internal simulator only.",
  SIM_RISK_NOT_APPROVED: "The simulator risk engine did not approve the order; no fill was created.",
  MODEL_UNAVAILABLE: "The configured inference source was unavailable; no model decision was invented.",
  INVALID_MODEL_OUTPUT: "The inference output failed the action contract; no order was submitted.",
  STALE_MARKET_DATA: "Market evidence was outside its freshness policy; the action was refused.",
  MISSING_MARKET_DATA: "Required market evidence was missing; the action was refused.",
  MISSING_AUTHORITY: "Paper execution authority was unavailable; the action was refused.",
  DUPLICATE_INTENT: "The same intent was already recorded; no duplicate order was submitted.",
  QUOTE_STALE_OR_UNAVAILABLE: "The current quote was stale or unavailable; the action requires revalidation.",
  MISSING_PROPOSAL: "No valid model proposal was available; no order was submitted.",
  CURRENT_QUOTE_NOT_MET: "The current-quote condition was not met.",
};

const reasonText = (code: string) => REASONS[code] ?? code.replace(/_/g, " ").toLowerCase();
const money = (minor: number | null | undefined) => minor == null ? "Unavailable" : `${minor < 0 ? "−" : ""}$${(Math.abs(minor) / 100).toFixed(2)}`;
const stamp = (value: string | null | undefined) => value ? new Date(value).toLocaleString("en-US", { timeZone: "America/New_York", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" }) + " ET" : "Unavailable";
const shortId = (value: string | null | undefined) => value ? `${value.slice(0, 12)}…` : "Unavailable";

function Facts({ items }: { items: Array<[string, string]> }) {
  return <dl className="autonomy-timeline-facts">{items.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>;
}

export function PaperAutonomousTimeline({ status, report, reportState }: {
  status?: PaperAutomationStatus;
  report?: PaperAutomationReport;
  reportState: "loading" | "ready" | "error";
}) {
  const decisions = [...(report?.recent_decisions ?? [])].sort((left, right) => left.decision_time.localeCompare(right.decision_time));
  const intents = status?.recent_intents ?? [];
  const trades = report?.intent_trades ?? [];
  const intentFor = (decisionId: string) => intents.find((intent) => intent.decision_id === decisionId);
  const tradeFor = (decisionId: string) => trades.find((trade) => trade.decision_id === decisionId);
  const orphanIntents = intents.filter((intent) => !decisions.some((decision) => decision.decision_id === intent.decision_id));

  if (reportState === "error") {
    return <p role="alert">Autonomous evidence is unavailable. Controller state is not substituted for decision records.</p>;
  }
  if (!decisions.length && !orphanIntents.length) {
    return <p>No validated action decisions or order intents were recorded. An armed or running controller alone does not imply activity.</p>;
  }

  return (
    <ol className="autonomy-timeline" aria-label="Recorded autonomous decision lifecycle">
      {decisions.map((decision) => {
        const intent = intentFor(decision.decision_id);
        const trade = tradeFor(decision.decision_id);
        const codes = [...new Set([...decision.reason_codes, ...decision.blocker_codes, ...(intent?.reason_codes ?? [])])];
        const inferenceSource = decision.inference.error_code || decision.inference.error_message
          ? `Inference failed · ${decision.inference.error_code ?? decision.inference.error_message}`
          : decision.action_state === "REVALIDATION_REQUIRED"
            ? "No inference output recorded"
            : decision.inference.simulated ? "Controlled simulated inference" : "Recorded inference";
        return (
          <li key={decision.decision_id} className={`autonomy-stage autonomy-stage--${decision.action_state.toLowerCase()}`}>
            <div className="autonomy-stage-marker" aria-hidden="true">{decision.action_state}</div>
            <article>
              <header className="autonomy-stage-header">
                <div><strong>{decision.instrument_id}</strong><span>{decision.action_state}</span></div>
                <time dateTime={decision.decision_time}>{stamp(decision.decision_time)}</time>
              </header>
              <p className="autonomy-rationale">{decision.rationale || "No rationale text was recorded."}</p>
              <Facts items={[
                ["Validated decision", `${decision.action_state}${decision.previous_state ? ` from ${decision.previous_state}` : ""} · ${decision.execution_readiness ?? "readiness unavailable"}`],
                ["Inference source", inferenceSource],
                ["Model", [decision.inference.provider_id, decision.inference.model_id, decision.inference.runtime].filter(Boolean).join(" · ") || "Unavailable"],
                ["Position at evaluation", `${decision.position.state ?? "Unavailable"}${decision.position.quantity != null ? ` · ${decision.position.quantity}` : ""}`],
                ["Risk / intent", intent ? `${intent.state} · ${intent.action} ${intent.side ?? ""} ${intent.quantity ?? ""}`.trim() : decision.action_state === "HOLD" ? "HOLD · no order intent recorded" : "No order intent recorded"],
              ]} />
              {intent ? <Facts items={[
                ["Order", `${intent.latest_order_state ?? intent.order_state ?? "Unavailable"} · ${shortId(intent.order_id)}`],
                ["Fill", intent.filled_quantity ? `${intent.filled_quantity} @ ${money(intent.fill_price_minor)} · ${intent.latest_order_state === "FILLED" ? "simulated fill" : "fill details unavailable"}` : "No fill recorded"],
              ]} /> : null}
              {trade ? <Facts items={[
                ["Position impact", `${trade.position_before ?? "Unavailable"} → ${trade.position_after ?? "Unavailable"} · ${trade.position_effect ?? "effect unavailable"}`],
                ["Ledger impact", `${money(trade.realized_pnl_delta_minor)} realized delta · ${trade.simulator_version ?? "simulator unavailable"}`],
              ]} /> : null}
              {codes.length ? <ul className="autonomy-reasons">{codes.map((code) => <li key={code}><strong>{code}</strong><span>{reasonText(code)}</span></li>)}</ul> : null}
              <details className="autonomy-evidence">
                <summary>Evidence and record linkage</summary>
                {decision.evidence.current_market_evidence.length ? <ul>
                  {decision.evidence.current_market_evidence.map((item, index) => <li key={`${item.capability}-${index}`}>
                    <strong>{item.capability ?? "Evidence"}</strong> · {item.source ?? "source unavailable"} · {item.freshness_status ?? "freshness unavailable"}
                    {item.facts && Object.keys(item.facts).length ? <span>{Object.entries(item.facts).map(([key, value]) => `${key}=${String(value)}`).join(" · ")}</span> : null}
                  </li>)}
                </ul> : <p>No current-market evidence facts were recorded.</p>}
                {decision.conditions.length ? <Facts items={decision.conditions.map((condition) => [condition.condition_id, `${condition.status}${condition.reason_codes.length ? ` · ${condition.reason_codes.join(", ")}` : ""}`])} /> : null}
                <dl className="autonomy-record-ids">
                  <div><dt>Decision</dt><dd>{decision.decision_id}</dd></div>
                  <div><dt>Evidence snapshot</dt><dd>{decision.evidence_snapshot_id ?? "Unavailable"}</dd></div>
                  <div><dt>Risk reference</dt><dd>{decision.risk_decision_ref ?? "Not recorded"}</dd></div>
                  {intent ? <div><dt>Intent</dt><dd>{intent.intent_id}</dd></div> : null}
                </dl>
              </details>
            </article>
          </li>
        );
      })}
      {orphanIntents.map((intent) => <li key={intent.intent_id} className="autonomy-stage autonomy-stage--intent">
        <div className="autonomy-stage-marker" aria-hidden="true">INTENT</div>
        <article><header className="autonomy-stage-header"><div><strong>{intent.instrument_id}</strong><span>{intent.action} · {intent.state}</span></div><time>{stamp(intent.updated_at)}</time></header>
          <Facts items={[["Decision linkage", "No validated decision record was available in this report"], ["Order", intent.latest_order_state ?? intent.order_state ?? "Unavailable"]]} />
        </article>
      </li>)}
    </ol>
  );
}
