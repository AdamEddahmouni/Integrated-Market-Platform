import { Suspense, lazy, useEffect, useMemo, useRef, useState } from "react";
import { Route, Routes } from "react-router-dom";
import { EmbeddedPage } from "../shared/PageTitle";
import { ImpBullMark } from "../imp-product/ImpBullMark";
import { ImpIcon } from "../../platform/ImpIcon";
import { SourceFreshness } from "../../platform/SourceFreshness";
import { useContextQuery } from "../../api/hooks";
import { isRecordedDataMode } from "../../state/semanticState";
import { AttentionBanner } from "../imp-ui/AttentionBanner";
import { StatePill } from "../imp-ui/StatePill";
import { ModeMismatchAlert } from "../mode-session/ModeMismatchAlert";
import { ModePortfolioRoute } from "../ModePortfolioRoute";
import { ModeResearchRoute } from "../ModeResearchRoute";
import { ModeLabRoute } from "../ModeLabRoute";
import { ModeRadarRoute } from "../ModeRadarRoute";
import { WorkspaceRoute } from "../WorkspaceRoute";
import { ModeOptionsWorkspaceRoute } from "../options/ModeOptionsWorkspaceRoute";
import { ModeSqueezeWorkspaceRoute } from "../squeeze/ModeSqueezeWorkspaceRoute";
import { ModeOrderFlowWorkspaceRoute } from "../orderflow/ModeOrderFlowWorkspaceRoute";
import { ModeOrderBookWorkspaceRoute } from "../orderbook/ModeOrderBookWorkspaceRoute";
import { ModeFuturesWorkspaceRoute } from "../futures/ModeFuturesWorkspaceRoute";
import { ModeCatalystWorkspaceRoute } from "../catalyst/ModeCatalystWorkspaceRoute";
import { ModeFundEtfWorkspaceRoute } from "../fundetf/ModeFundEtfWorkspaceRoute";
import { ModeLargeTransactionsWorkspaceRoute } from "../largetransactions/ModeLargeTransactionsWorkspaceRoute";
import { ModeDisclosureWorkspaceRoute } from "../disclosure/ModeDisclosureWorkspaceRoute";
import { ModeInstitutionalFlowWorkspaceRoute } from "../institutional/ModeInstitutionalFlowWorkspaceRoute";
import {
  notifyDetachedClosed,
  notifyReattach,
  loadUiMode,
  subscribeInstrument,
  subscribeUiMode,
  type UiMode,
} from "../../platform/windowBridge";
import type { DetachedWindowSpec } from "../../platform/shellCapabilities";
import { ResearchLabNav } from "./ResearchLabNav";

const EvaluationPage = lazy(() => import("../evaluation/EvaluationPage"));
const LiveCanaryControlPlanePage = lazy(() =>
  import("../live/LiveCanaryControlPlanePage").then((module) => ({ default: module.LiveCanaryControlPlanePage })),
);

const noop = async () => undefined;

function workspacePath(spec: DetachedWindowSpec, instrument: string | null): string {
  const lane = spec.path.match(/^\/workspace\/[^/]+(\/.*)?$/)?.[1] ?? "";
  if (instrument) return `/workspace/${encodeURIComponent(instrument)}${lane}`;
  return spec.path.startsWith("/workspace/") ? spec.path : "/workspace";
}

/**
 * An independent IMP window. It shares design tokens, authentication, and the
 * selected instrument when its panel follows selection. It never carries
 * execution authority from layout state: Portfolio stays monitoring-only and
 * the workspace keeps the same Paper gates as the main window. It repeats the
 * dock's frame facts (source and data-mode chip, as-of, replay marker, and the
 * backend mismatch alert) from its own `/context` poll, so a popped-out panel
 * can never read as current data when the backend is replaying a recording.
 */
export function DetachedWindow({ spec }: { spec: DetachedWindowSpec }) {
  const [mode, setMode] = useState<UiMode>(() => loadUiMode());
  const [instrument, setInstrument] = useState<string | null>(spec.instrument);
  const [closeBlocked, setCloseBlocked] = useState(false);
  const reattached = useRef(false);
  const followsSelection = spec.kind === "workspace" && !spec.pinned;
  // The popup has no Screener to keep `/context` warm, so it polls on its own.
  const contextQuery = useContextQuery({ refetchInterval: 5_000 });
  const asOf = contextQuery.data?.as_of_context;
  const contextFailed = Boolean(contextQuery.error) || (!contextQuery.isLoading && !asOf);
  const recorded = !contextFailed && isRecordedDataMode(asOf?.data_mode);

  useEffect(() => {
    document.title = `IMP — ${spec.label}`;
    const close = () => {
      // Reattach already removes the saved record and returns the panel to the
      // main window. Do not let the subsequent pagehide look like a second close.
      if (!reattached.current) notifyDetachedClosed(spec);
    };
    window.addEventListener("pagehide", close);
    return () => window.removeEventListener("pagehide", close);
  }, [spec]);

  useEffect(() => {
    if (!followsSelection) return;
    return subscribeInstrument((id) => setInstrument(id));
  }, [followsSelection]);

  // The main window owns the mode; a detached panel follows it instead of keeping the mode it opened with.
  useEffect(() => subscribeUiMode(setMode), []);

  const pathname = spec.kind === "workspace" ? workspacePath(spec, instrument) : spec.path;
  const location = useMemo(
    () => ({ pathname, search: "", hash: "", state: null, key: `detached-${spec.id}` }),
    [pathname, spec.id],
  );

  const closeCurrentWindow = () => {
    try {
      window.close();
    } catch {
      setCloseBlocked(true);
      return;
    }
    window.setTimeout(() => setCloseBlocked(true), 120);
  };

  const reattach = () => {
    reattached.current = true;
    notifyReattach(spec);
    try {
      window.opener?.focus?.();
    } catch {
      // The opener may have gone away; reattachment still uses the bridge.
    }
    closeCurrentWindow();
  };

  return (
    <div className="imp-detached-shell" data-detached-window={spec.kind}>
      <header className="imp-detached-header">
        <div className="imp-detached-brand">
          <ImpBullMark className="imp-bull-mark" />
          <div className="imp-detached-wordmark">
            <span className="imp-wordmark-title">IMP</span>
            <span className="imp-wordmark-tag">Detached capability</span>
          </div>
        </div>
        <div className="imp-detached-identity">
          <p className="imp-eyebrow">{spec.kind.toUpperCase()}</p>
          <h1>{spec.label}</h1>
        </div>
        {instrument ? <span className="imp-detached-instrument">{instrument}</span> : null}
        <div className="imp-detached-actions">
          <button type="button" className="imp-shell-button" onClick={reattach}>
            <ImpIcon name="dock" size={15} /> Reattach
          </button>
          <button
            type="button"
            className="imp-icon-button"
            aria-label="Close this window"
            title="Close this window"
            onClick={closeCurrentWindow}
          >
            <ImpIcon name="close" size={16} />
          </button>
        </div>
      </header>
      {followsSelection ? (
        <p className="imp-detached-note" role="note">
          Following the shared IMP instrument{instrument ? ` · ${instrument}` : ""}. This window has no order-entry
          authority; use the main window's Workspace for Paper actions.
        </p>
      ) : null}
      <div
        className="imp-detached-facts"
        role="group"
        aria-label="Data source and session"
        data-testid="detached-frame-facts"
        data-backend-data-mode={contextFailed ? "" : asOf?.data_mode ?? ""}
      >
        <SourceFreshness
          source={contextFailed ? null : asOf?.data_mode}
          timestamp={contextFailed ? null : asOf?.as_of_time}
          dataMode={asOf?.data_mode}
          failed={contextFailed}
        />
        {recorded ? (
          <StatePill
            tone="replay"
            label="Historical replay · recorded data"
            raw={asOf?.data_mode}
            size="sm"
          />
        ) : null}
        {contextQuery.isLoading ? <span role="status">Verifying backend context…</span> : null}
      </div>
      {contextFailed ? (
        <AttentionBanner
          tone="caution"
          affects="Source, as-of time, and data mode cannot be verified. Treat every value in this window as unverified."
        >
          Backend context unavailable.
        </AttentionBanner>
      ) : (
        <ModeMismatchAlert mode={mode} asOf={asOf} />
      )}
      {closeBlocked ? (
        <p className="imp-detached-note" role="alert">
          The browser did not close this window automatically. Close the tab, or use Reattach to return the panel to
          the main IMP window.
        </p>
      ) : null}
      <main className="imp-detached-body" id="imp-main-content" tabIndex={-1}>
        <EmbeddedPage.Provider value>
        {spec.kind === "research" || spec.kind === "lab" ? <ResearchLabNav /> : null}
        <Suspense fallback={<p role="status">Loading {spec.label}…</p>}>
          <Routes location={location}>
            <Route path="/portfolio" element={<ModePortfolioRoute mode={mode} paperActionsPermitted={false} />} />
            <Route path="/portfolio/evaluation" element={<EvaluationPage mode={mode} />} />
            <Route path="/research/*" element={<ModeResearchRoute mode={mode} />} />
            <Route path="/lab/*" element={<ModeLabRoute mode={mode} />} />
            <Route
              path="/workspace/:symbol"
              element={
                <WorkspaceRoute
                  mode={mode}
                  paperActionsPermitted={false}
                  cursorIndex={0}
                  maxIndex={0}
                  onScrub={noop}
                  onExplain={noop}
                  onInspect={noop}
                  onOpenSqueezeHistory={noop}
                />
              }
            />
            <Route
              path="/workspace/:symbol/squeeze"
              element={<ModeSqueezeWorkspaceRoute mode={mode} onExplain={noop} onInspect={noop} onOpenHistory={noop} />}
            />
            <Route
              path="/workspace/:symbol/order-flow"
              element={<ModeOrderFlowWorkspaceRoute mode={mode} onExplain={noop} onInspect={noop} />}
            />
            <Route
              path="/workspace/:symbol/order-book"
              element={<ModeOrderBookWorkspaceRoute mode={mode} onExplain={noop} onInspect={noop} />}
            />
            <Route
              path="/workspace/:symbol/futures"
              element={<ModeFuturesWorkspaceRoute mode={mode} onExplain={noop} onInspect={noop} />}
            />
            <Route
              path="/workspace/:symbol/catalyst"
              element={<ModeCatalystWorkspaceRoute mode={mode} onExplain={noop} onInspect={noop} />}
            />
            <Route
              path="/workspace/:symbol/fund-etf"
              element={<ModeFundEtfWorkspaceRoute mode={mode} onExplain={noop} onInspect={noop} />}
            />
            <Route
              path="/workspace/:symbol/options"
              element={<ModeOptionsWorkspaceRoute mode={mode} onExplain={noop} onInspect={noop} />}
            />
            <Route
              path="/workspace/:symbol/large-transactions"
              element={<ModeLargeTransactionsWorkspaceRoute mode={mode} onExplain={noop} onInspect={noop} />}
            />
            <Route
              path="/workspace/:symbol/disclosure"
              element={<ModeDisclosureWorkspaceRoute mode={mode} onExplain={noop} onInspect={noop} />}
            />
            <Route
              path="/workspace/:symbol/institutional-flow"
              element={<ModeInstitutionalFlowWorkspaceRoute mode={mode} onExplain={noop} onInspect={noop} />}
            />
            <Route
              path="/radar"
              element={<ModeRadarRoute mode={mode} paperActionsPermitted={false} persistSelection={false} onExplain={noop} onInspect={noop} onOpenWorkspace={noop} />}
            />
            <Route
              path="/live-canary"
              element={
                mode === "LIVE" ? (
                  <LiveCanaryControlPlanePage mode={mode} />
                ) : (
                  <p role="status">Live Canary is available only in a Live operator session.</p>
                )
              }
            />
            <Route
              path="/assistant/history"
              element={<p role="status">Assistant history stays in the main IMP window.</p>}
            />
            <Route path="*" element={<p role="status">This detached panel has no supported view.</p>} />
          </Routes>
        </Suspense>
        </EmbeddedPage.Provider>
      </main>
    </div>
  );
}
