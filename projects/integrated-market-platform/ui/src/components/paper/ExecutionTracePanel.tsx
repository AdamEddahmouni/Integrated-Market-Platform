import { useEffect, useRef } from "react";
import { usePaperTraceQuery } from "../../api/hooks";
import type { PaperTraceResponse } from "../../api/schemas";
import { humanizeEnum } from "../../state/semanticState";
import { CopyableIdentifier } from "../imp-ui/CopyableIdentifier";
import { formatMoney } from "../paper-portfolio/paperExperimentPresentation";
import { PaperPersistedSourceContextPanel } from "../paper-portfolio/PaperPersistedSourceContextPanel";
import { parsePersistedPaperDecisionProvenance } from "../paper-portfolio/paperDecisionProvenance";
import { LoadingState } from "../shared/LoadingState";

type Trace = PaperTraceResponse["trace"];

type ExecutionTracePanelProps = {
  intentId?: string;
  orderId?: string;
  allocationDecisionId?: string;
  onClose: () => void;
};

const STAGES: Record<string, string> = {
  ORDER_INTENT: "Order intent",
  RISK_DECISION: "Risk check",
  EXECUTION_AUTHORIZATION: "Execution permission",
  ORDER_SUBMISSION: "Order submission",
  ORDER_STATE: "Order result",
  ORDER_READY: "Ready to submit",
  PAPER_FILL: "Simulated fill",
  FILL: "Simulated fill",
  PORTFOLIO_IMPACT: "Portfolio impact",
  PORTFOLIO_SETTLEMENT: "Portfolio settlement",
  PREDICTION_SETTLEMENT: "Prediction settlement",
};

function describeStep(step: NonNullable<Trace["steps"]>[number]) {
  const values = step.metadata;
  if (step.stage === "RISK_DECISION" && values?.decision === "APPROVE") {
    return typeof values.approved_quantity === "number"
      ? "Approved " + values.approved_quantity + " shares."
      : "Approved.";
  }
  if (step.stage === "EXECUTION_AUTHORIZATION" && values?.execution_authority === "AUTHORIZED") {
    return "Approved for the internal simulator.";
  }
  if (step.stage === "FILL" && typeof values?.fill_price_minor === "number") {
    return "Simulated at " + formatMoney(values.fill_price_minor, "USD") + " per share.";
  }
  if (step.stage === "PORTFOLIO_IMPACT" && typeof values?.cash_minor === "number") {
    const position = typeof values.position_quantity === "number" ? "Position after fill " + values.position_quantity + " shares. " : "";
    return position + "Cash after fill " + formatMoney(values.cash_minor, "USD") + ".";
  }
  if (step.stage === "ORDER_INTENT") return step.summary;
  return humanizeEnum(step.summary);
}

function traceProvenance(trace: Trace) {
  let correlation = trace.correlation_id?.trim() || null;
  let clientOrder = null;
  let snapshot: unknown = null;
  for (const step of trace.steps ?? []) {
    const metadata = step.metadata;
    const intent = metadata?.intent;
    const nested = intent && typeof intent === "object" && !Array.isArray(intent)
      ? intent as Record<string, unknown>
      : undefined;
    const correlationId = nested?.correlation_id ?? metadata?.correlation_id;
    const clientOrderId = nested?.client_order_id ?? metadata?.client_order_id;
    if (!correlation && typeof correlationId === "string") correlation = correlationId.trim() || null;
    if (!clientOrder && typeof clientOrderId === "string") clientOrder = clientOrderId.trim() || null;
    snapshot ??= nested?.decision_source_snapshot ?? metadata?.decision_source_snapshot;
  }
  return { correlation, ...parsePersistedPaperDecisionProvenance(correlation, clientOrder, null, snapshot) };
}

function TraceContents({ trace }: { trace: Trace }) {
  const provenance = traceProvenance(trace);
  const source = provenance.persistedSourceContext;
  const references = [
    ...Object.entries(trace.correlation),
    ["Decision correlation", provenance.correlation],
    ["Broker order", trace.broker_order_id],
  ] as const;
  const steps = trace.stages?.map((stage) => ({
    label: STAGES[stage.stage] ?? humanizeEnum(stage.stage),
    summary: humanizeEnum(stage.status),
  })) ?? trace.steps?.map((step) => ({
    label: STAGES[step.stage] ?? humanizeEnum(step.stage),
    summary: describeStep(step),
  })) ?? [];

  return (
    <>
      <dl className="experiment-trade-facts">
        <div>
          <dt>Market data provider</dt>
          <dd>{trace.data_mode === "FIXTURE_REPLAY"
            ? "Controlled replay"
            : trace.market_data_provider ? humanizeEnum(trace.market_data_provider) : "Unavailable"}</dd>
        </div>
        <div><dt>Execution</dt><dd>{trace.execution_mode === "INTERNAL_SIMULATION" ? "Internal paper simulator" : trace.execution_mode ? humanizeEnum(trace.execution_mode) : "Unavailable"}</dd></div>
        <div><dt>Broker order submitted</dt><dd>{trace.broker_order_submitted === undefined ? "Unavailable" : trace.broker_order_submitted ? "Yes" : "No"}</dd></div>
        {trace.completeness && <div><dt>Trace completeness</dt><dd>{humanizeEnum(trace.completeness.state)}</dd></div>}
        {trace.settlement?.portfolio && <div><dt>Portfolio settlement</dt><dd>{humanizeEnum(trace.settlement.portfolio)}</dd></div>}
        {trace.settlement?.prediction && <div><dt>Prediction settlement</dt><dd>{humanizeEnum(trace.settlement.prediction)}</dd></div>}
      </dl>
      {steps.length > 0 ? (
        <ol className="trace-step-list">
          {steps.map((step, index) => <li key={index}><strong>{step.label}</strong><span>{step.summary}</span></li>)}
        </ol>
      ) : <p>No execution steps were recorded for this reference.</p>}
      <details className="recorded-decision-technical">
        <summary>Technical details</summary>
        <dl className="experiment-lineage">
          {provenance.isDecisionProvenance && <div><dt>Decision provenance</dt><dd>{provenance.provenanceLabel}</dd></div>}
          {trace.execution_provider && <div><dt>Execution provider</dt><dd>{humanizeEnum(trace.execution_provider)}</dd></div>}
          {trace.execution_authority && <div><dt>Authority</dt><dd>{humanizeEnum(trace.execution_authority)}</dd></div>}
          {references.map(([label, value]) => value && (
            <div key={label}><dt>{humanizeEnum(label)}</dt><dd><CopyableIdentifier value={value} /></dd></div>
          ))}
          {trace.stages?.flatMap(({ ids, stage }, index) => Object.entries(ids ?? {}).map(([key, id]) => (
            <div key={index + ":" + key}><dt>{humanizeEnum(stage)} · {humanizeEnum(key)}</dt><dd><CopyableIdentifier value={id} /></dd></div>
          )))}
        </dl>
        {(source.snapshotAvailable || source.snapshotMismatch) && <PaperPersistedSourceContextPanel persisted={source} compact />}
        <details><summary>Raw trace record</summary><pre>{JSON.stringify(trace, null, 2)}</pre></details>
      </details>
    </>
  );
}

export function ExecutionTracePanel({ intentId, orderId, allocationDecisionId, onClose }: ExecutionTracePanelProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const traceQuery = usePaperTraceQuery(
    { intentId, orderId, allocationDecisionId },
    Boolean(intentId || orderId || allocationDecisionId),
  );

  useEffect(() => {
    const element = dialog.current;
    const trigger = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    if (element?.showModal) element.showModal();
    else if (element) element.open = true;
    return () => {
      if (element?.close) element.close();
      trigger?.focus({ preventScroll: true });
    };
  }, []);

  return (
    <dialog ref={dialog} className="execution-trace-panel" aria-label="Execution trace"
      onKeyDown={(event) => {
        if (event.key !== "Escape") return;
        event.preventDefault();
        event.stopPropagation();
        onClose();
      }}
      onCancel={(event) => { event.preventDefault(); onClose(); }}>
      <header>
        <h2>Execution trace</h2>
        <button type="button" className="portfolio-action-secondary" onClick={onClose}>Close</button>
      </header>
      <div className="execution-trace-body">
        {traceQuery.isLoading && <LoadingState label="Loading trace…" />}
        {traceQuery.isError && <p role="alert">The execution trace is unavailable.</p>}
        {traceQuery.data && <TraceContents trace={traceQuery.data.trace} />}
      </div>
    </dialog>
  );
}
