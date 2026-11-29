import type { ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import type { ContextResponse } from "../../api/client";
import { isRecordedDataMode, resolveModeRibbon, resolveSemanticState } from "../../state/semanticState";
import { StatePill } from "../imp-ui/StatePill";
import { FreshnessIndicator } from "../imp-ui/FreshnessIndicator";
import { AttentionBanner } from "../imp-ui/AttentionBanner";
import { ModeMismatchAlert } from "./ModeMismatchAlert";
import { evaluateModeContext } from "./modeAuthority";
import type { Mode } from "./types";

type Props = {
  mode: Mode;
  /** Parsed `/context` response; undefined while unavailable. */
  context?: ContextResponse;
  contextState: "loading" | "ready" | "error";
  /**
   * The platform could not be reached (readiness or context). Folded into the
   * single connection banner so an outage never stacks several alerts.
   */
  connectionLost?: boolean;
  /** One retry for the connection banner. */
  onRetryConnection?: () => void;
  /** Compact replay cursor controls, rendered inside the ribbon row. */
  replayControls?: ReactNode;
  /** Extra technical facts (capabilities, raw backend line) for the disclosure. */
  technicalDetails?: ReactNode;
  /** Shell embedding keeps one short status row; replay and raw facts stay disclosed. */
  compact?: boolean;
};

function formatAsOfTime(
  iso: string | undefined,
  timezone: string | undefined,
  withDate: boolean,
): string {
  if (!iso) return "unknown time";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "unknown time";
  try {
    return new Intl.DateTimeFormat(undefined, {
      ...(withDate ? { year: "numeric", month: "short", day: "numeric" } : {}),
      hour: "numeric",
      minute: "2-digit",
      timeZone: timezone || undefined,
      timeZoneName: "short",
    }).format(date);
  } catch {
    return date.toISOString();
  }
}

/**
 * The one status ribbon: mode + execution authority + data health + as-of/scope
 * + replay cursor, with raw enums, capabilities and timestamps behind the L4
 * details disclosure. Every data claim derives from backend `data_mode`; the UI
 * mode only frames it. Fail-closed messaging (mismatch / unavailable context)
 * is preserved as one banner row beneath the bar.
 */
export function StatusBar({
  mode,
  context,
  contextState,
  connectionLost = false,
  onRetryConnection,
  replayControls,
  technicalDetails,
  compact = false,
}: Props) {
  const navigate = useNavigate();
  const verifiedContext = contextState === "ready" && !connectionLost ? context : undefined;
  const asOf = verifiedContext?.as_of_context;
  const evaluation = evaluateModeContext(mode, asOf);
  const unavailable =
    contextState === "error" || (contextState !== "loading" && evaluation.status === "unavailable");
  // A failed poll can leave the last payload in the cache. It is no longer a
  // verified session, so the ribbon stops making claims from it.
  const known = contextState === "ready" && Boolean(asOf);
  const recorded = isRecordedDataMode(asOf?.data_mode);
  const controlledReplay =
    Boolean(verifiedContext?.controlled_replay) ||
    Boolean(asOf?.controlled_replay) ||
    String(asOf?.evidence_class ?? "").toUpperCase() === "CONTROLLED_REPLAY";
  const controlledProjection =
    controlledReplay ||
    Boolean((verifiedContext as { controlled_projection?: boolean } | undefined)?.controlled_projection) ||
    String(asOf?.data_provider ?? "").toUpperCase() === "CONTROLLED_FIXTURE";
  const ribbon = resolveModeRibbon(
    mode,
    known ? asOf?.data_mode : undefined,
    contextState === "loading" ? "loading" : unavailable ? "unavailable" : evaluation.status,
    { params: { controlled: controlledProjection } },
  );
  const authorityState = resolveSemanticState(
    "executionAuthority",
    asOf?.execution_authority ?? (contextState === "ready" ? "BLOCKED" : undefined),
  );
  const healthState = resolveSemanticState("dataHealth", verifiedContext?.quality_summary.state, {
    dataMode: asOf?.data_mode,
  });
  const quality = verifiedContext?.quality_summary.state;
  const isControlledProjection = controlledProjection && asOf?.data_mode === "LIVE_OBSERVATIONAL";
  const healthLabel = isControlledProjection && quality === "PASS" ? "Fixture data available"
    : isControlledProjection && !verifiedContext?.scope_symbols?.length && quality === "UNAVAILABLE"
      ? "Select an instrument" : healthState.label;
  const dataState = resolveSemanticState("dataMode", asOf?.data_mode, {
    params: { provider: asOf?.data_provider, controlled: controlledProjection },
  });
  const scope = verifiedContext?.scope_symbols ?? [];
  const scopeLabel = scope.length
    ? `${mode === "DEMO" || recorded ? "Replay scope: " : ""}${scope.join(", ")}`
    : "No instrument selected";
  // Recorded data does not decay (semantic-state-system §6): show when it was
  // recorded. Freshness banding applies to live/delayed data only.
  const isLiveData =
    (asOf?.data_mode === "LIVE_OBSERVATIONAL" || asOf?.data_mode === "BROKER_DELAYED") &&
    !controlledProjection;

  const showMismatch = contextState === "ready" && evaluation.status === "mismatch";
  const showUnavailable = unavailable || connectionLost;
  return (
    <div className="imp-status-bar-stack">
      <section
        className={`imp-status-bar${compact ? " imp-status-bar--compact" : ""}`}
        aria-label="Session environment"
        data-mode={mode}
        data-testid="imp-status-bar"
        data-controlled-replay={controlledReplay ? "true" : "false"}
        data-ribbon-state={known ? evaluation.status : "unknown"}
      >
        <span className="imp-status-bar-mode" data-testid="imp-status-bar-mode">
          <StatePill tone={ribbon.tone} label={ribbon.label} raw={mode} />
          {ribbon.sentence && !compact ? (
            <span className="imp-status-bar-mode-sentence">{ribbon.sentence}</span>
          ) : null}
        </span>
        <span className="imp-status-bar-item" data-testid="imp-status-bar-authority">
          <StatePill
            tone={authorityState.tone}
            label={authorityState.label}
            raw={asOf?.execution_authority}
            size="sm"
          />
        </span>
        <button
          type="button"
          className="imp-status-bar-health"
          onClick={() => navigate("/diagnostics/provider")}
          data-testid="imp-status-bar-health"
        >
          <StatePill
            tone={healthState.tone}
            label={healthLabel}
            raw={verifiedContext?.quality_summary.state}
            size="sm"
          />
          {asOf && isLiveData ? (
            <FreshnessIndicator asOf={asOf.as_of_time} cadenceSeconds={5} />
          ) : null}
          {!asOf ? <FreshnessIndicator backendLabel="UNKNOWN" /> : null}
        </button>
        {asOf ? (
          <span className="imp-status-bar-item imp-status-bar-data">
            {recorded ? (
              <time dateTime={asOf.as_of_time}>
                Recorded {formatAsOfTime(asOf.as_of_time, asOf.timezone, true)}
              </time>
            ) : (
              <>
                {dataState.label}
                {" · "}
                <time dateTime={asOf.as_of_time}>
                  as of {formatAsOfTime(asOf.as_of_time, asOf.timezone, false)}
                </time>
              </>
            )}
          </span>
        ) : null}
        {!compact ? <span className="imp-status-bar-item imp-status-bar-scope" title={scopeLabel}>
          {scopeLabel}
        </span> : null}
        {!compact && replayControls ? replayControls : null}
        <details className="imp-status-bar-details">
          <summary>{compact ? "Details" : "Technical details"}</summary>
          <div className="imp-status-bar-disclosure">
          {compact && replayControls ? replayControls : null}
          <dl className="imp-status-bar-details-grid">
            <div>
              <dt>UI mode</dt>
              <dd>{mode}</dd>
            </div>
            <div>
              <dt>Data</dt>
              <dd>{asOf?.data_mode ?? "UNAVAILABLE"}</dd>
            </div>
            <div>
              <dt>Execution</dt>
              <dd>{asOf?.execution_mode ?? "UNAVAILABLE"}</dd>
            </div>
            <div>
              <dt>Authority</dt>
              <dd>{asOf?.execution_authority ?? "UNAVAILABLE"}</dd>
            </div>
            <div>
              <dt>Quality</dt>
              <dd>{verifiedContext?.quality_summary.state ?? "UNAVAILABLE"}</dd>
            </div>
            <div>
              <dt>Scope</dt>
              <dd>{scopeLabel}</dd>
            </div>
            <div>
              <dt>As of (raw)</dt>
              <dd>{asOf?.as_of_time ?? "UNAVAILABLE"}</dd>
            </div>
          </dl>
          {technicalDetails}
          </div>
        </details>
      </section>
      {controlledReplay ? (
        <AttentionBanner
          tone="caution"
          affects="Decisions and evidence here are CONTROLLED_REPLAY — not live market data and not Live trading authority."
        >
          CONTROLLED REPLAY · NOT LIVE MARKET DATA
        </AttentionBanner>
      ) : null}
      {contextState === "loading" && !connectionLost ? (
        <p className="imp-status-bar-note" role="status">
          Verifying backend context…
        </p>
      ) : null}
      {showUnavailable ? (
        <AttentionBanner
          tone="caution"
          className="imp-connection-banner"
          affects="Execution controls remain locked. The workspace stays open and reconnects automatically."
          action={
            onRetryConnection
              ? { label: "Retry", onClick: onRetryConnection }
              : { label: "Open Diagnostics", href: "/diagnostics/provider" }
          }
        >
          Backend context unavailable.
        </AttentionBanner>
      ) : null}
      {showMismatch && !showUnavailable ? <ModeMismatchAlert mode={mode} asOf={asOf} /> : null}
    </div>
  );
}
