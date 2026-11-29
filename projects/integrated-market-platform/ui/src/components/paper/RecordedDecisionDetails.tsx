import type { PaperAutomationReport } from "../../api/paperAutomation";
import { humanizeEnum } from "../../state/semanticState";
import { CopyableIdentifier } from "../imp-ui/CopyableIdentifier";
import { formatMoney } from "../paper-portfolio/paperExperimentPresentation";
import { conditionText } from "../screener/lifecycle/lifecyclePresentation";

export type RecordedDecision = NonNullable<PaperAutomationReport["recent_decisions"]>[number];

const ACTIONS: Record<string, string> = {
  ENTER: "Enter a position",
  HOLD: "Keep the position open",
  EXIT: "Exit the position",
  REVALIDATION_REQUIRED: "Wait for fresh evidence",
  NO_ACTION: "Take no action",
};
const REASONS: Record<string, string> = {
  BOUNDED_PROPOSAL_ACCEPTED: "The proposed action met the decision policy. Any order still had to pass pre-trade checks.",
  PRETRADE_REDUCED_REPREVIEW_NEXT_CYCLE: "Pre-trade checks reduced the requested size. A fresh preview was required before submitting.",
  PAPER_ORDER_SUBMITTED_INTERNAL_SIMULATION: "The order was submitted to IMP’s simulator.",
  SIM_RISK_NOT_APPROVED: "The simulator’s risk check blocked the order.",
  MODEL_UNAVAILABLE: "The configured inference source was unavailable.",
  INVALID_MODEL_OUTPUT: "The inference output did not pass validation.",
  STALE_MARKET_DATA: "The recorded evidence exceeded its allowed age.",
  MISSING_MARKET_DATA: "Required market evidence was missing.",
  MISSING_AUTHORITY: "Paper execution authority was unavailable.",
  DUPLICATE_INTENT: "The system had already recorded this order intent.",
  QUOTE_STALE_OR_UNAVAILABLE: "The system could not confirm a timely quote, so it did not place a simulated order.",
  MISSING_PROPOSAL: "No usable proposal was available.",
  CURRENT_QUOTE_NOT_MET: "The quote did not pass the freshness check.",
};

export const recordedAction = (action: string) => ACTIONS[action] ?? humanizeEnum(action);
export const recordedReason = (reason: string) => REASONS[reason] ?? humanizeEnum(reason);

function inferenceLabel(decision: RecordedDecision) {
  if (decision.inference.error_code || decision.inference.error_message) return "Inference failed";
  if (decision.action_state === "REVALIDATION_REQUIRED") return "No inference output recorded";
  if (decision.inference.simulated) return "Controlled simulated inference";
  if (decision.inference.model_id) return "Recorded model inference";
  return "Inference source unavailable";
}

function evidenceSummary(evidence: RecordedDecision["evidence"]["current_market_evidence"][number], currency: string) {
  const facts = evidence.facts;
  if (evidence.capability === "QUOTE" && typeof facts?.price === "number") {
    return "Quote " + formatMoney(Math.round(facts.price * 100), currency);
  }
  if (evidence.capability === "TECHNICALS" && typeof facts?.change_pct === "number") {
    const change = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2, signDisplay: "exceptZero" }).format(facts.change_pct);
    return "Price change " + change + "%";
  }
  return evidence.capability ? humanizeEnum(evidence.capability) : "Recorded evidence";
}

export function RecordedDecisionDetails({ decision, currency = "USD" }: { decision: RecordedDecision; currency?: string }) {
  const evidence = decision.evidence;
  const items = [...evidence.current_market_evidence, ...evidence.reference_evidence];
  const reasons = [...new Set([...decision.blocker_codes, ...decision.reason_codes])];
  const references = [
    ["Decision", decision.decision_id],
    ["Evidence snapshot", decision.evidence_snapshot_id],
    ["Risk check", decision.risk_decision_ref],
    ["Opportunity", decision.opportunity_id],
  ] as const;
  const controlled = items.some((item) => item.source === "CONTROLLED_FIXTURE");
  const metChecks = new Set(decision.conditions.filter((condition) => condition.status === "MET").map((condition) => condition.condition_id));
  const actionEvidence = decision.action_state === "ENTER" && metChecks.has("DIRECTION_SUPPORTED")
    ? "The recorded price evidence passed the direction check for the proposed entry."
    : decision.action_state === "HOLD" && metChecks.has("THESIS_CONTINUES")
      ? "The recorded evidence still supported keeping the position open."
      : decision.action_state === "EXIT" && metChecks.has("THESIS_REVERSED")
        ? "The recorded reversal check passed and supported closing the position."
        : null;

  return (
    <div className="recorded-decision">
      <p className="recorded-decision-origin">{inferenceLabel(decision)}{controlled && " · Controlled demonstration inputs"}</p>
      <h4>Why this decision was made</h4>
      {actionEvidence && <p>{actionEvidence}</p>}
      {reasons.length > 0
        ? <ul>{reasons.map((code) => <li key={code}>{recordedReason(code)}</li>)}</ul>
        : <p>{decision.rationale ?? "The saved record has limited reasoning."}</p>}

      <h4>Information evaluated</h4>
      {items.length > 0 ? (
        <ul>{items.map((item, index) => (
          <li key={index}>
            <strong>{evidenceSummary(item, currency)}</strong>
            {" · "}{item.source === "CONTROLLED_FIXTURE" ? "Controlled fixture" : item.source ?? "Source unavailable"}
            {item.freshness_status && " · " + humanizeEnum(item.freshness_status) + " at evaluation"}
          </li>
        ))}</ul>
      ) : <p>No evidence is available in this saved decision.</p>}
      <p>{evidence.missing.length > 0
        ? "The record lists missing inputs. See Technical details."
        : "The evidence record lists no missing inputs."}</p>

      {decision.conditions.length > 0 && (
        <>
          <h4>Decision checks</h4>
          <ul>{decision.conditions.map((condition) => (
            <li key={condition.condition_id}>
              {conditionText(condition.condition_id)} · {humanizeEnum(condition.status)}
            </li>
          ))}</ul>
        </>
      )}

      <details className="recorded-decision-technical">
        <summary>Technical details</summary>
        {decision.rationale && <p><strong>Recorded rationale</strong> {decision.rationale}</p>}
        <dl className="experiment-lineage">
          {references.map(([label, value]) => value && (
            <div key={label}><dt>{label}</dt><dd><CopyableIdentifier value={value} /></dd></div>
          ))}
        </dl>
        <details>
          <summary>Raw decision record</summary>
          <pre>{JSON.stringify(decision, null, 2)}</pre>
        </details>
      </details>
    </div>
  );
}
