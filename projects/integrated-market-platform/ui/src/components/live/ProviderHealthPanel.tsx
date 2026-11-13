import { useContextQuery, usePaperAutomationStatusQuery, useProviderHealthQuery, useReplaySessionQuery } from "../../api/hooks";
import { formatEt } from "../../lib/formatEt";
import { isRecordedDataMode, resolveSemanticState } from "../../state/semanticState";
import { FactRows } from "../imp-ui/FactRows";
import { ErrorState } from "../imp-ui/FeedbackStates";
import { JsonDetailPanel } from "../shared/JsonDetailPanel";
import { LoadingState } from "../shared/LoadingState";
import { PaperQuoteSubscriptions } from "../screener/panels/PaperQuoteSubscriptions";

function channelState(entitled: boolean, verified: boolean): string {
  if (!entitled) return "UNAVAILABLE";
  return verified ? "HEALTHY" : "DEGRADED";
}

export function ProviderHealthPanel({ embedded = false }: { embedded?: boolean } = {}) {
  const healthQuery = useProviderHealthQuery();
  const contextQuery = useContextQuery();
  const session = contextQuery.isError ? undefined : contextQuery.data?.as_of_context;
  const replay = isRecordedDataMode(session?.data_mode ?? healthQuery.data?.data_mode);
  const replayQuery = useReplaySessionQuery(replay);
  const paperEligible = session?.execution_authority === "PAPER_ONLY" && session.execution_mode === "INTERNAL_SIMULATION";
  const paper = usePaperAutomationStatusQuery(paperEligible);
  const health = healthQuery.data;
  if (healthQuery.isLoading) {
    return <LoadingState label="Loading provider diagnostics…" />;
  }
  if (healthQuery.isError) {
    return (
      <section className="provider-health-panel page">
        {!embedded ? <h1>Provider diagnostics</h1> : null}
        <ErrorState
          title="Provider diagnostics could not be loaded."
          affects="Connection, entitlement, and lag figures are unavailable until this request succeeds."
          onRetry={() => {
            void healthQuery.refetch();
          }}
        />
      </section>
    );
  }
  if (!health?.available) {
    const recorded = replayQuery.isError ? undefined : replayQuery.data;
    return (
      <section className="provider-health-panel page">
        {!embedded ? <h1>Provider diagnostics</h1> : null}
        <p>{health?.reason ?? "Live observational mode disabled."}</p>
        {replay ? <>
          <section className="panel imp-operator-card">
            <h3>Replay session</h3>
            <FactRows rows={[
              ["Local API", health ? "Reachable" : "Unavailable"],
              ["Session readiness", session ? "Context verified" : "Context unavailable"],
              ["Replay store", recorded ? recorded.instrument_id ? `Loaded · ${recorded.instrument_id}` : "Loaded" : "Unavailable"],
              ["Data mode", resolveSemanticState("dataMode", session?.data_mode ?? health?.data_mode).label],
              ["Recorded as of", formatEt(recorded?.as_of_context?.as_of_time ?? session?.as_of_time)],
              ["Cursor", recorded ? `Event ${recorded.cursor_index + 1} of ${recorded.event_count}` : "Unavailable"],
            ]} />
            {replayQuery.isError ? <ErrorState title="Replay cursor unavailable" onRetry={() => void replayQuery.refetch()} /> : null}
          </section>
          <section className="panel imp-operator-card">
            <h3>Live provider checks</h3>
            <FactRows rows={[["Moomoo OpenD", "Not probed in replay"], ["Finviz", "Not probed in replay"]]} />
          </section>
        </> : null}
      </section>
    );
  }
  const lifecycle = health.lifecycle ?? {};
  const summary = health.provider_summary ?? {};
  const registry = health.capability_registry;
  const capabilities = registry?.capabilities ?? {};
  const l1 = capabilities.US_EQUITY_L1;
  const trades = capabilities.US_EQUITY_TICKER;
  const depth = capabilities.US_EQUITY_DEPTH;
  const executionUse =
    lifecycle.execution_use === "INTERNAL_PAPER_ELIGIBLE" ? "INTERNAL_PAPER_ELIGIBLE" : "DISPLAY_ONLY";
  return (
    <section className="provider-health-panel page">
      {!embedded ? <h1>Provider diagnostics</h1> : null}
      <h2>MOOMOO · {String(lifecycle.connection_state ?? "UNKNOWN")}</h2>
      <dl className="metric-list">
        <div>
          <dt>Provider</dt>
          <dd>{String(summary.provider ?? "MOOMOO")}</dd>
        </div>
        <div>
          <dt>Role</dt>
          <dd>{String(lifecycle.provider_role ?? "MARKET_DATA")}</dd>
        </div>
        <div>
          <dt>OpenD</dt>
          <dd>{String(lifecycle.connection_state ?? summary.opend ?? "—")}</dd>
        </div>
        <div>
          <dt>Generation</dt>
          <dd>{String(lifecycle.provider_generation_id ?? summary.provider_generation ?? "—")}</dd>
        </div>
        <div>
          <dt>Market session</dt>
          <dd>{String(lifecycle.market_session ?? "—")}</dd>
        </div>
        <div>
          <dt>Basic quote</dt>
          <dd>{channelState(Boolean(l1?.account_entitled), Boolean(l1?.runtime_tested))}</dd>
        </div>
        <div>
          <dt>Trades</dt>
          <dd>{channelState(Boolean(trades?.account_entitled), Boolean(trades?.runtime_tested))}</dd>
        </div>
        <div>
          <dt>L2 depth</dt>
          <dd>{channelState(Boolean(depth?.account_entitled), Boolean(depth?.runtime_tested))}</dd>
        </div>
        <div>
          <dt>Execution eligibility</dt>
          <dd>{String(summary.execution_eligibility ?? executionUse)}</dd>
        </div>
        <div>
          <dt>Quote lag p50 / p95</dt>
          <dd>
            {String(summary.quote_lag_ms_p50 ?? "—")} / {String(summary.quote_lag_ms_p95 ?? "—")} ms
          </dd>
        </div>
        <div>
          <dt>Trade lag p50 / p95</dt>
          <dd>
            {String(summary.trade_lag_ms_p50 ?? "—")} / {String(summary.trade_lag_ms_p95 ?? "—")} ms
          </dd>
        </div>
        <div>
          <dt>Book lag p50 / p95</dt>
          <dd>
            {String(summary.book_lag_ms_p50 ?? "—")} / {String(summary.book_lag_ms_p95 ?? "—")} ms
          </dd>
        </div>
        <div>
          <dt>Queue high-water</dt>
          <dd>{String(summary.queue_high_water ?? "—")}</dd>
        </div>
        <div>
          <dt>Dropped events</dt>
          <dd>{String(summary.dropped ?? 0)}</dd>
        </div>
        <div>
          <dt>Duplicates</dt>
          <dd>{String(summary.duplicates ?? 0)}</dd>
        </div>
        <div>
          <dt>Reconnect count</dt>
          <dd>{String(lifecycle.reconnect_count ?? 0)}</dd>
        </div>
        <div>
          <dt>Quota</dt>
          <dd>
            {health.quota?.active_count ?? 0} / {health.quota?.max_quota ?? "?"}
          </dd>
        </div>
        <div>
          <dt>Last error</dt>
          <dd>{String(lifecycle.last_error ?? "—")}</dd>
        </div>
      </dl>
      <h3>Active subscriptions</h3>
      <ul>
        {(lifecycle.active_subscriptions ?? []).map((row) => (
          <li key={`${row.instrument_id}:${row.capability}`}>
            {row.instrument_id} · {row.capability} · refs {row.consumer_count}
          </li>
        ))}
      </ul>
      {paperEligible ? <section aria-labelledby="paper-quote-diagnostics-heading">
        <h3 id="paper-quote-diagnostics-heading">Paper automation quote subscriptions</h3>
        {paper.isPending ? <LoadingState label="Loading Paper quote status…" />
          : paper.isError ? <ErrorState title="Paper quote status could not be loaded." onRetry={() => void paper.refetch()} />
          : <PaperQuoteSubscriptions quotes={paper.data?.candidate_quotes} />}
      </section> : null}
      {health.execution_gate ? (
        <JsonDetailPanel title="Internal simulation gate" value={health.execution_gate} />
      ) : null}
      {health.finviz ? (
        <>
          <h2>FINVIZ ELITE · {String((health.finviz as { connection?: string }).connection ?? "UNKNOWN")}</h2>
          <dl className="metric-list">
            <div>
              <dt>Role</dt>
              <dd>{String((health.finviz as { role?: string }).role ?? "DISCOVERY / CONTEXT")}</dd>
            </div>
            <div>
              <dt>Authentication</dt>
              <dd>{String((health.finviz as { authentication?: string }).authentication ?? "—")}</dd>
            </div>
            <div>
              <dt>Credential source</dt>
              <dd>{String((health.finviz as { credential_source?: string }).credential_source ?? "—")}</dd>
            </div>
            <div>
              <dt>Credential generation</dt>
              <dd>{String((health.finviz as { finviz_credential_generation?: number }).finviz_credential_generation ?? "—")}</dd>
            </div>
            <div>
              <dt>Recovery mode</dt>
              <dd>{String((health.finviz as { recovery_mode?: string }).recovery_mode ?? "—")}</dd>
            </div>
            <div>
              <dt>Last auth error</dt>
              <dd>{String((health.finviz as { last_auth_error?: string }).last_auth_error ?? "NONE")}</dd>
            </div>
          </dl>
          {(health.finviz as { authentication?: string }).authentication?.startsWith("AUTH_") ? (
            <p className="auth-repair-hint">
              Finviz authentication requires operator action. Run: python tools/finviz/auth.py repair
            </p>
          ) : null}
        </>
      ) : null}
    </section>
  );
}
