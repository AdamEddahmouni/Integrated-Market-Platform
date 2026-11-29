import type { PaperAutomationReport, PaperAutomationStatus } from "../../api/paperAutomation";

import { humanizeEnum } from "../../state/semanticState";
import { CopyableIdentifier } from "../imp-ui/CopyableIdentifier";
import { RecordedDecisionDetails, recordedAction, recordedReason } from "../paper/RecordedDecisionDetails";

const money = (minor: number | null | undefined) => minor == null ? "Unavailable" : `${minor < 0 ? "−" : ""}$${(Math.abs(minor) / 100).toFixed(2)}`;
const stamp = (value: string | null | undefined) => value ? new Date(value).toLocaleString("en-US", { timeZone: "America/New_York", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" }) + " ET" : "Unavailable";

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
  if (reportState === "loading") return <p role="status">Loading saved decisions…</p>;
  if (!decisions.length && !orphanIntents.length) {
    return <p>No validated action decisions or order intents were recorded. An armed or running controller alone does not imply activity.</p>;
  }

  return (
    <ol className="autonomy-timeline" aria-label="Recorded autonomous decision lifecycle">
      {decisions.map((decision) => {
        const intent = intentFor(decision.decision_id);
        const trade = tradeFor(decision.decision_id);
        const reason = decision.blocker_codes[0] ?? decision.reason_codes[0];
        const inferenceSource = decision.inference.error_code || decision.inference.error_message
          ? "Inference failed"
          : decision.action_state === "REVALIDATION_REQUIRED"
            ? "No inference output recorded"
            : decision.inference.simulated ? "Controlled simulated inference" : decision.inference.model_id ? "Recorded model inference" : "Inference source unavailable";
        return (
          <li key={decision.decision_id} className={`autonomy-stage autonomy-stage--${decision.action_state.toLowerCase()}`}>
            <div className="autonomy-stage-marker" aria-hidden="true">{decision.action_state === "REVALIDATION_REQUIRED" ? "Blocked" : humanizeEnum(decision.action_state)}</div>
            <article>
              <header className="autonomy-stage-header">
                <div><strong>{decision.instrument_id}</strong><span>{recordedAction(decision.action_state)}</span></div>
                <time dateTime={decision.decision_time}>{stamp(decision.decision_time)}</time>
              </header>
              <p className="autonomy-rationale">{reason ? recordedReason(reason) : decision.rationale || "The saved record has limited reasoning."}</p>
              <Facts items={[
                ["Execution readiness", decision.execution_readiness ? humanizeEnum(decision.execution_readiness) : "Unavailable"],
                ["Inference source", inferenceSource],
                ["Position at evaluation", `${decision.position.state ?? "Unavailable"}${decision.position.quantity != null ? ` · ${decision.position.quantity}` : ""}`],
                ["Order intent", intent ? `${humanizeEnum(intent.state)} · ${intent.side ? humanizeEnum(intent.side) : ""} ${intent.quantity ?? ""}`.trim() : "No order intent recorded"],
              ]} />
              {intent ? <Facts items={[
                ["Order result", humanizeEnum(intent.latest_order_state ?? intent.order_state ?? "Unavailable")],
                ["Fill", intent.filled_quantity ? `${intent.filled_quantity} @ ${money(intent.fill_price_minor)} · ${intent.latest_order_state === "FILLED" ? "simulated fill" : "fill details unavailable"}` : "No fill recorded"],
              ]} /> : null}
              {trade ? <Facts items={[
                ["Position impact", `${trade.position_before ?? "Unavailable"} → ${trade.position_after ?? "Unavailable"} · ${trade.position_effect ?? "effect unavailable"}`],
                ["Ledger impact", `${money(trade.realized_pnl_delta_minor)} realized P&L change`],
              ]} /> : null}
              <details className="autonomy-evidence">
                <summary>Decision evidence</summary>
                <RecordedDecisionDetails decision={decision} />
                {intent && <details className="recorded-decision-technical">
                  <summary>Order intent and references</summary>
                  <dl className="experiment-lineage">
                    <div><dt>Intent</dt><dd><CopyableIdentifier value={intent.intent_id} /></dd></div>
                    {intent.order_id && <div><dt>Order</dt><dd><CopyableIdentifier value={intent.order_id} /></dd></div>}
                  </dl>
                  {intent.reason_codes.length > 0 && <ul>{intent.reason_codes.map((code) => <li key={code}>{recordedReason(code)}</li>)}</ul>}
                  <details><summary>Raw intent record</summary><pre>{JSON.stringify(intent, null, 2)}</pre></details>
                </details>}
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
