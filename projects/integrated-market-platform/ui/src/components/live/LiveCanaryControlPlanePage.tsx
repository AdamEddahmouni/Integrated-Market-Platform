import { useQuery } from "@tanstack/react-query";
import { useContextQuery, useLiveCanarySnapshotQuery } from "../../api/hooks";
import { formatEt } from "../../lib/formatEt";
import { humanizeEnum, isRecordedDataMode, resolveSemanticState, type StateDomain } from "../../state/semanticState";
import { FactRows } from "../imp-ui/FactRows";
import { ErrorState } from "../imp-ui/FeedbackStates";
import { StatePill } from "../imp-ui/StatePill";
import type { Mode } from "../mode-session/types";
import { LoadingState } from "../shared/LoadingState";

type ReliabilityPayload = {
  observability_state: string;
  as_of_ns: number;
  health_matrix: {
    entries: Array<{
      component: string;
      state: string;
      freshness_ns: number | null;
      blocking_live: boolean;
      current_issue: string | null;
    }>;
    blocking_dependencies: string[];
  };
  slo_summary: {
    overall_status: string;
    objectives: Array<{ objective_id: string; status: string }>;
  };
  persistence_health: { disposition: string; blocking_live: boolean };
  backup_status: { integrity_status: string; last_backup_id: string };
  alert_delivery_configured: boolean;
};

async function fetchJson<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) {
    throw new Error(`Request failed: ${response.status}`);
  }
  return response.json() as Promise<T>;
}

type Props = {
  mode: Mode;
};

export function LiveCanaryControlPlanePage({ mode }: Props) {
  const context = useContextQuery();
  const replay = !context.isError && isRecordedDataMode(context.data?.as_of_context?.data_mode);
  const snapshotQuery = useLiveCanarySnapshotQuery("canary-plane");
  const { data: snap, isLoading, error } = snapshotQuery;
  const reliabilityQuery = useQuery({
    queryKey: ["canary-reliability"],
    queryFn: () => fetchJson<ReliabilityPayload>("/canary/reliability"),
    refetchInterval: 15000,
  });
  const reliability = reliabilityQuery.isError ? undefined : reliabilityQuery.data;
  if (isLoading) {
    return <LoadingState label="Loading live canary control plane…" />;
  }
  if (error || !snap) {
    return <ErrorState title="Canary snapshot unavailable" onRetry={() => void snapshotQuery.refetch()} />;
  }

  const canaryWarning = replay ? "Replay session · Canary observation only" : snap.broker?.endsWith(".paper")
    ? "BROKER PAPER CANARY — SANDBOX — READ-ONLY"
    : "LIVE CANARY — REAL MONEY — HUMAN CONFIRMATION REQUIRED";
  const programCapRemaining = snap.program_cap_remaining ?? {};
  const actionQueue = (snap as { action_queue?: Array<Record<string, unknown>> }).action_queue ?? [];
  const stampLabel = replay ? "Recorded as of" : "Snapshot as of";
  const state = (domain: StateDomain, value: string | null | undefined) => {
    const result = resolveSemanticState(domain, value);
    return <StatePill label={result.label} raw={result.raw} tone={result.tone} size="sm" />;
  };

  return (
    <div className="live-canary-control-plane" data-testid="live-canary-control-plane">
      <header className="panel imp-operator-card">
        <div className="live-banner-critical">
          <strong>{canaryWarning}</strong>
        </div>
        <FactRows rows={[
          ["Canary execution mode", replay ? <StatePill tone="replay" label="Recorded snapshot" /> : state("executionAuthority", snap.execution_mode_label)],
          ["Paper terminal", <StatePill tone="paper" label="Paper — internal simulation only" />],
        ]} />
        <p className="live-observability-boundary">
          {mode} workstation · Read-only operational observability
        </p>
      </header>

      <section className="panel imp-operator-card">
        <h2>Safety State</h2>
        <p>
          Live blocked: <strong>{snap.live_blocked ? "YES" : "NO"}</strong>
        </p>
        {snap.block_reasons.length > 0 ? (
          <ul>
            {snap.block_reasons.map((reason) => (
              <li key={reason} title={reason}>{humanizeEnum(reason)}</li>
            ))}
          </ul>
        ) : null}
        <FactRows rows={[
          ["Broker", snap.broker ?? "Unavailable"],
          ["Account environment", replay ? "Replay" : humanizeEnum(snap.account_environment ?? "Unavailable")],
          ["Account fingerprint", snap.account_fingerprint ?? "Unavailable"],
          ["Broker health", replay ? "Not probed in replay" : state("providerHealth", snap.broker_health)],
          ["Reconciliation", state("platform", snap.reconciliation_health)],
          [stampLabel, formatEt(snap.as_of_ns)],
        ]} />
      </section>

      <section className="panel imp-operator-card">
        <h2>Kill Switches</h2>
        <FactRows rows={[["Global", state("platform", snap.kill_switch_global)],
          ["Program", state("platform", snap.kill_switch_program)], ["Session", state("platform", snap.kill_switch_session)]]} />
        <p className="hint">
          Reported state only. Execution controls are unavailable in the mode-aware workstation.
        </p>
      </section>

      <section className="panel imp-operator-card">
        <h2>Program / Session</h2>
        <FactRows rows={[
          ["Program state", state("platform", snap.program_state)], ["Session state", state("session", snap.session_state)],
          ["Authorization", state("executionAuthority", snap.authorization_status ?? "NONE")],
          ["Remaining sessions", programCapRemaining.sessions ?? "Unavailable"],
          ["Remaining orders", programCapRemaining.orders ?? "Unavailable"],
          ["Remaining notional (minor units)", programCapRemaining.notional_minor ?? "Unavailable"],
        ]} />
      </section>

      <section className="panel imp-operator-card">
        <h2>Incidents</h2>
        <p>
          Open: {snap.incident_summary.open ?? 0} | Critical open:{" "}
          {snap.incident_summary.critical_open ?? 0}
        </p>
        {snap.unresolved_critical_incidents.length > 0 ? (
          <ul>
            {snap.unresolved_critical_incidents.map((id) => (
              <li key={id}>{id}</li>
            ))}
          </ul>
        ) : (
          <p>No unresolved critical incidents.</p>
        )}
      </section>

      <section className="panel imp-operator-card" data-testid="operational-reliability">
        <h2>Operational Reliability (BUILD 32)</h2>
        {reliability ? (
          <>
            <FactRows rows={[
              ["Observability", replay ? "Recorded snapshot" : state("platform", reliability.observability_state)],
              ["Service objectives", replay ? "Not probed in replay" : state("platform", reliability.slo_summary.overall_status)],
              ["Persistence", replay ? "Recorded snapshot" : state("platform", reliability.persistence_health.disposition)],
              [stampLabel, formatEt(reliability.as_of_ns)],
              ["Backup integrity", state("platform", reliability.backup_status.integrity_status)],
              ["Alert delivery configured", reliability.alert_delivery_configured ? "Yes (console)" : "No"],
            ]} />
            <table className="health-matrix-table">
              <thead>
                <tr>
                  <th>Component</th>
                  <th>State</th>
                  <th>Blocking live?</th>
                </tr>
              </thead>
              <tbody>
                {reliability.health_matrix.entries.map((entry) => (
                  <tr key={entry.component}>
                    <td>{entry.component}</td>
                    <td>{replay ? "Recorded" : state("platform", entry.state)}</td>
                    <td>{entry.blocking_live ? "YES" : "NO"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        ) : reliabilityQuery.isError ? (
          <ErrorState title="Operational reliability unavailable" onRetry={() => void reliabilityQuery.refetch()} />
        ) : (
          <p className="loading">Loading operational reliability state…</p>
        )}
        <p className="hint">
          Operational health does not authorize trading. Session authorization and per-order confirmation
          remain required.
        </p>
      </section>

      <section className="panel imp-operator-card">
        <h2>Action Queue</h2>
        {actionQueue.length === 0 ? (
          <p>No pending operator decisions.</p>
        ) : (
          <ul>
            {actionQueue.map((item, index) => (
              <li key={`${item.item_type}-${index}`}>
                {String(item.item_type)} — requires explicit review
              </li>
            ))}
          </ul>
        )}
        <p className="hint">No generic ENABLE LIVE button. Authorization and confirmation remain separate.</p>
      </section>

    </div>
  );
}
