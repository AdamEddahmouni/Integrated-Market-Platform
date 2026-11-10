import { useEffect, useState } from "react";
import { useContextQuery } from "../api/hooks";
import type { Mode } from "./mode-session/types";
import {
  canMutateOperatorSettings,
  operatorSettingsRestrictionNote,
  settingsPaperAction,
} from "./operator-settings/operatorSettingsMode";
import { OperatorActionButton } from "./operator-action/OperatorActionButton";
import { FactRows } from "./imp-ui/FactRows";
import { ErrorState } from "./imp-ui/FeedbackStates";
import { resolveSemanticState } from "../state/semanticState";
import { JsonDetailPanel } from "./shared/JsonDetailPanel";
import { PageHeader } from "./shared/PageHeader";

type OperatorState = {
  persistence_enabled?: boolean;
  state_dir?: string;
  schema_version?: number;
  safety?: Record<string, unknown>;
  watchlists?: Array<{ watchlist_id: string; name: string; items?: Array<{ instrument_id: string }> }>;
  recent_instruments?: Array<{ instrument_id: string }>;
  sessions?: Array<{ session_id: string; status: string; created_at: number }>;
  captures?: Array<{ capture_id: string; status: string; provider?: string }>;
  workspace?: { layout?: Record<string, unknown>; fallback?: boolean } | null;
  preferences?: Record<string, unknown>;
};

type StartupState = {
  opend?: { status?: string; ready_for_live_observational?: boolean; operator_message?: string };
  restore?: string;
  crash_recovery?: string;
  execution_deferred?: boolean;
  previous_session?: { session_id?: string; status?: string } | null;
  safety?: Record<string, unknown>;
};

type Props = {
  mode: Mode;
  embedded?: boolean;
};

export function OperatorSettingsPage({ mode, embedded = false }: Props) {
  const [startup, setStartup] = useState<StartupState | null>(null);
  const [state, setState] = useState<OperatorState | null>(null);
  const [watchInput, setWatchInput] = useState("AAPL");
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState(false);
  const context = useContextQuery();
  const mutationsEnabled = canMutateOperatorSettings(mode, context.isError ? undefined : context.data?.as_of_context);
  const restrictionNote = operatorSettingsRestrictionNote(mode);

  async function refresh() {
    const [boot, operator] = await Promise.all([
      fetch("/state/startup").then((response) => {
        if (!response.ok) throw new Error("STARTUP_STATE_UNAVAILABLE");
        return response.json();
      }),
      fetch("/operator/state").then((response) => {
        if (!response.ok) throw new Error("OPERATOR_STATE_UNAVAILABLE");
        return response.json();
      }),
    ]);
    setStartup(boot);
    setState(operator);
  }

  useEffect(() => {
    void reload();
  }, []);

  async function reload() {
    try {
      await refresh();
      setLoadError(false);
    } catch {
      setLoadError(true);
    }
  }

  async function addWatch() {
    if (!mutationsEnabled) return;
    const current = state?.watchlists?.[0];
    const existing = (current?.items ?? []).map((item) => item.instrument_id);
    try {
      const response = await fetch("/operator/watchlist", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          watchlist_id: current?.watchlist_id,
          instrument_ids: [...new Set([...existing, watchInput.toUpperCase()])],
        }),
      });
      if (!response.ok) throw new Error("WATCHLIST_UPDATE_FAILED");
      await refresh();
      setError(null);
    } catch {
      setError("Watchlist update failed");
    }
  }

  async function reindexCaptures() {
    if (!mutationsEnabled) return;
    try {
      const response = await fetch("/captures");
      if (!response.ok) throw new Error("CAPTURE_REINDEX_FAILED");
      await response.json();
      await refresh();
      setError(null);
    } catch {
      setError("Capture reindex failed. Retry after the local platform is ready.");
    }
  }

  async function replayCapture(captureId: string) {
    if (!mutationsEnabled) return;
    try {
      const response = await fetch("/captures/replay", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ capture_id: captureId }),
      });
      if (!response.ok) throw new Error("CAPTURE_REPLAY_FAILED");
      const payload = await response.json();
      setError(payload.provenance ? `Replay ready: ${payload.provenance}` : payload.error ?? "Replay request failed");
    } catch {
      setError("Replay request failed. Retry after the local platform is ready.");
    }
  }

  return (
    <section className="page settings-page">
      {!embedded ? <PageHeader title="Settings" eyebrow="Operator" subtitle="Persistence, provider readiness, watchlists, and replay controls." /> : null}
      {restrictionNote ? (
        <aside className="panel mode-restriction-note" role="note">
          <strong>Operator settings are read-only in {mode} mode.</strong>
          <p>{restrictionNote}</p>
        </aside>
      ) : null}
      {error ? <p className="order-ticket-error">{error}</p> : null}
      {loadError ? <ErrorState title="Settings state unavailable" onRetry={() => void reload()} /> : null}

      <section className="panel imp-operator-card">
        <h2>Provider</h2>
        {startup?.opend?.operator_message ? (
          <p>{startup.opend.operator_message}</p>
        ) : (
          <FactRows rows={[
            ["OpenD status", resolveSemanticState("providerHealth", startup?.opend?.status).label],
            ["Ready for live observation", startup?.opend?.ready_for_live_observational == null
              ? "Unavailable" : startup.opend.ready_for_live_observational ? "Yes" : "No"],
          ]} />
        )}
      </section>

      <section className="panel imp-operator-card">
        <h2>State</h2>
        <FactRows rows={[
          ["Persistence", state?.persistence_enabled == null ? "Unavailable" : state.persistence_enabled ? "On" : "Off"],
          ["Schema", state?.schema_version ?? "Unavailable"],
          ["Restore", resolveSemanticState("session", startup?.restore).label],
          ["Recovery", resolveSemanticState("session", startup?.crash_recovery).label],
          ["Execution deferred", startup?.execution_deferred == null ? "Unavailable" : startup.execution_deferred ? "Yes" : "No"],
        ]} />
        <details>
          <summary>Technical details</summary>
          <FactRows rows={[["State directory", state?.state_dir ?? "Unavailable"]]} />
          {startup?.opend ? <JsonDetailPanel title="OpenD details" value={startup.opend} /> : null}
        </details>
      </section>

      <section className="panel">
        <h2>Paper</h2>
        <ul>
          {(state?.sessions ?? []).map((session) => (
            <li key={session.session_id}>
              {session.status} · {session.session_id.slice(0, 12)}…
            </li>
          ))}
        </ul>
      </section>

      <section className="panel">
        <h2>Storage</h2>
        <p>Captures remain file-backed. Catalog statuses:</p>
        {mode === "PAPER" ? (
          <div className="live-actions">
            <OperatorActionButton action={settingsPaperAction("reindex-captures", "Reindex captures", mutationsEnabled)}
              onActivate={reindexCaptures} />
          </div>
        ) : null}
        <ul>
          {(state?.captures ?? []).slice(0, 12).map((capture) => (
            <li key={capture.capture_id}>
              {capture.capture_id} · {capture.status} · {capture.provider}{" "}
              {mode === "PAPER" && capture.status === "AVAILABLE" ? (
                <OperatorActionButton action={settingsPaperAction("replay-capture", "Replay", mutationsEnabled)}
                  onActivate={() => replayCapture(capture.capture_id)} />
              ) : null}
            </li>
          ))}
        </ul>
      </section>

      <section className="panel">
        <h2>UI</h2>
        <p>Recent instruments</p>
        <ul>
          {(state?.recent_instruments ?? []).map((row) => (
            <li key={row.instrument_id}>{row.instrument_id}</li>
          ))}
        </ul>
        <p>Default watchlist</p>
        {mode === "PAPER" ? (
          <div className="live-actions">
            <input aria-label="Watchlist symbol" disabled={!mutationsEnabled} value={watchInput}
              onChange={(event) => setWatchInput(event.target.value.toUpperCase())} />
            <OperatorActionButton action={settingsPaperAction("add-watchlist", "Add to watchlist", mutationsEnabled)}
              onActivate={addWatch} />
          </div>
        ) : null}
        <ul>
          {(state?.watchlists?.[0]?.items ?? []).map((item) => (
            <li key={item.instrument_id}>{item.instrument_id}</li>
          ))}
        </ul>
      </section>

      <section className="panel">
        <h2>Safety env (read-only)</h2>
        <JsonDetailPanel title="Safety configuration" value={state?.safety ?? startup?.safety ?? {}} />
      </section>
    </section>
  );
}
