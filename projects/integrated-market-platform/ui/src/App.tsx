import { lazy, useEffect, useState } from "react";
import { QueryClient, QueryClientProvider, useQueryClient } from "@tanstack/react-query";
import {
  BrowserRouter,
  Link,
  Navigate,
  Route,
  Routes,
  useNavigate,
  useLocation,
  useSearchParams,
} from "react-router-dom";
import { api, type AttentionItem } from "./api/client";
import {
  queryKeys,
  useAttentionQuery,
  useAssistantMessagesQuery,
  useAssistantStatusQuery,
  useContextQuery,
  useReplaySessionQuery,
} from "./api/hooks";
import { ExplanationDrawer } from "./components/ExplanationDrawer";
import { InspectorPanel } from "./components/InspectorPanel";
import { LazyBoundary } from "./components/LazyBoundary";
import { ModeRadarRoute } from "./components/ModeRadarRoute";
import { ModeNowRoute } from "./components/ModeNowRoute";
import { ModePortfolioRoute } from "./components/ModePortfolioRoute";
import type { LoadState, ScrubState } from "./components/demo-now/DemoNowPage";
import type { NowDeskVariant } from "./components/now/nowDeskVariant";
import { AuthProvider, useOptionalAuth } from "./auth/AuthProvider";
import { OperatorLoginGate } from "./auth/OperatorLoginGate";
import { evaluateModeContext } from "./components/mode-session/modeAuthority";
import type { Mode } from "./components/mode-session/types";
import { CapabilityErrorBoundary } from "./platform/capabilityBoundary";
import { describeCapability, preservedQuery, redirectLocation } from "./platform/capabilityModel";
import { PlatformStateProvider, usePlatformState } from "./platform/instrumentSelection";
import { ShellLocationMarker } from "./platform/ShellLocationMarker";
import { useShellReadiness, type ShellReadiness } from "./platform/useShellReadiness";
import "./styles/tokens.css";
import "./styles/layout.css";
import "./styles/mode-session.css";
import "./styles/demo-now.css";
import "./styles/paper-now.css";
import "./styles/live-now.css";
import "./styles/demo-portfolio.css";
import "./styles/paper-portfolio.css";
import "./styles/live-portfolio.css";
import "./styles/demo-workspace.css";
import "./styles/paper-workspace.css";
import "./styles/live-workspace.css";
import "./styles/research.css";
import "./styles/workspace-module-mode.css";
import "./styles/shared-ui.css";
import "./styles/operator-control.css";
import "./styles/imp-product.css";
import "./styles/radar.css";
import "./components/opportunity/opportunity.css";
import "./components/imp-ui/imp-ui.css";
import "./styles/platform-shell.css";

const EvaluationPage = lazy(() => import("./components/evaluation/EvaluationPage"));
const AssistantHistoryPage = lazy(() =>
  import("./components/AssistantHistoryPage").then((module) => ({
    default: module.AssistantHistoryPage,
  })),
);
const ScreenerPage = lazy(() =>
  import("./components/screener/ScreenerEntry").then((module) => ({
    default: module.ScreenerEntry,
  })),
);
const AssistantSidecar = lazy(() =>
  import("./components/AssistantSidecar").then((module) => ({
    default: module.AssistantSidecar,
  })),
);
const ModeSqueezeWorkspaceRoute = lazy(() =>
  import("./components/squeeze/ModeSqueezeWorkspaceRoute").then((module) => ({
    default: module.ModeSqueezeWorkspaceRoute,
  })),
);
const ModeOrderFlowWorkspaceRoute = lazy(() =>
  import("./components/orderflow/ModeOrderFlowWorkspaceRoute").then((module) => ({
    default: module.ModeOrderFlowWorkspaceRoute,
  })),
);
const ModeOptionsWorkspaceRoute = lazy(() =>
  import("./components/options/ModeOptionsWorkspaceRoute").then((module) => ({
    default: module.ModeOptionsWorkspaceRoute,
  })),
);
const ModeLargeTransactionsWorkspaceRoute = lazy(() =>
  import("./components/largetransactions/ModeLargeTransactionsWorkspaceRoute").then((module) => ({
    default: module.ModeLargeTransactionsWorkspaceRoute,
  })),
);
const ModeOrderBookWorkspaceRoute = lazy(() =>
  import("./components/orderbook/ModeOrderBookWorkspaceRoute").then((module) => ({
    default: module.ModeOrderBookWorkspaceRoute,
  })),
);
const ModeFuturesWorkspaceRoute = lazy(() =>
  import("./components/futures/ModeFuturesWorkspaceRoute").then((module) => ({
    default: module.ModeFuturesWorkspaceRoute,
  })),
);
const ModeCatalystWorkspaceRoute = lazy(() =>
  import("./components/catalyst/ModeCatalystWorkspaceRoute").then((module) => ({
    default: module.ModeCatalystWorkspaceRoute,
  })),
);
const ModeFundEtfWorkspaceRoute = lazy(() =>
  import("./components/fundetf/ModeFundEtfWorkspaceRoute").then((module) => ({
    default: module.ModeFundEtfWorkspaceRoute,
  })),
);
const ModeDisclosureWorkspaceRoute = lazy(() =>
  import("./components/disclosure/ModeDisclosureWorkspaceRoute").then((module) => ({
    default: module.ModeDisclosureWorkspaceRoute,
  })),
);
const ModeInstitutionalFlowWorkspaceRoute = lazy(() =>
  import("./components/institutional/ModeInstitutionalFlowWorkspaceRoute").then((module) => ({
    default: module.ModeInstitutionalFlowWorkspaceRoute,
  })),
);
const OperatorSettingsPage = lazy(() =>
  import("./components/OperatorSettingsPage").then((module) => ({
    default: module.OperatorSettingsPage,
  })),
);
const ImpContextTrustLayer = lazy(() =>
  import("./components/imp-product/ImpContextTrustLayer").then((module) => ({
    default: module.ImpContextTrustLayer,
  })),
);
const ImpProductChrome = lazy(() =>
  import("./components/imp-product/ImpProductChrome").then((module) => ({
    default: module.ImpProductChrome,
  })),
);
const OperatorControlCenterPage = lazy(() =>
  import("./components/control/OperatorControlCenterPage").then((module) => ({
    default: module.OperatorControlCenterPage,
  })),
);
const ProviderHealthPanel = lazy(() =>
  import("./components/live/ProviderHealthPanel").then((module) => ({
    default: module.ProviderHealthPanel,
  })),
);
const LiveCanaryControlPlanePage = lazy(() =>
  import("./components/live/LiveCanaryControlPlanePage").then((module) => ({
    default: module.LiveCanaryControlPlanePage,
  })),
);
const WorkspaceRoute = lazy(() =>
  import("./components/WorkspaceRoute").then((module) => ({ default: module.WorkspaceRoute })),
);
const WorkspaceIndex = lazy(() =>
  import("./components/WorkspaceIndex").then((module) => ({ default: module.WorkspaceIndex })),
);
const ModeResearchRoute = lazy(() =>
  import("./components/ModeResearchRoute").then((module) => ({
    default: module.ModeResearchRoute,
  })),
);
const ModeLabRoute = lazy(() =>
  import("./components/ModeLabRoute").then((module) => ({
    default: module.ModeLabRoute,
  })),
);
/* StatusBar is lazy like the rest of the product chrome (ImpProductChrome is
 * lazy): the 203 KiB entry budget has ~2 KiB headroom, so the semantic-state
 * adapter and imp-ui primitives load with the shell chunk, not the entry. */
const CapabilityFrame = lazy(() => import("./platform/CapabilityFrame").then((module) => ({ default: module.CapabilityFrame })));
const StatusBar = lazy(() =>
  import("./components/mode-session/StatusBar").then((module) => ({
    default: module.StatusBar,
  })),
);
const queryClient = new QueryClient();

/** `/signals` merged into Command as a desk tab; old deep links land on the tab. */
function SignalsRedirect() {
  const [searchParams] = useSearchParams();
  const location = useLocation();
  const next = preservedQuery(searchParams);
  next.set("desk", "signals");
  return <Navigate to={`/?${next.toString()}${location.hash}`} replace />;
}

/** Legacy Markets route — donor bridge screeners removed; search lands on Main Screener. */
function ExploreRedirect() {
  const [searchParams] = useSearchParams();
  const location = useLocation();
  return <Navigate to={redirectLocation("/screener", searchParams, location.hash)} replace />;
}

/** Retired Radar Screeners tab — text search to Main Screener; bare links to Opportunities. */
function RadarScreenersRedirect() {
  const [searchParams] = useSearchParams();
  const location = useLocation();
  const base = searchParams.get("q") ? "/screener" : "/radar";
  return <Navigate to={redirectLocation(base, searchParams, location.hash)} replace />;
}

/** Command desk tabs: Overview and Signals are two desks of one page (`?desk=`). */
function CommandDeskTabs({ desk }: { desk: NowDeskVariant }) {
  return (
    <nav className="imp-ui-link-tabs imp-command-desk-tabs" aria-label="Command desks">
      <Link
        to="/"
        className={desk === "overview" ? "imp-ui-link-tab imp-ui-link-tab--active" : "imp-ui-link-tab"}
        aria-current={desk === "overview" ? "page" : undefined}
      >
        Overview
      </Link>
      <Link
        to="/?desk=signals"
        className={desk === "signals" ? "imp-ui-link-tab imp-ui-link-tab--active" : "imp-ui-link-tab"}
        aria-current={desk === "signals" ? "page" : undefined}
      >
        Signals
      </Link>
    </nav>
  );
}

function StartupRecoveryBanner() {
  const [message, setMessage] = useState<string | null>(null);
  useEffect(() => {
    void fetch("/state/startup")
      .then((response) => response.json())
      .then((payload) => {
        if (payload?.crash_recovery === "OPEN_SESSION_DETECTED") {
          setMessage(
            `Previous paper session detected (${payload.restore}). Positions restore from events; live marks wait for fresh Moomoo evidence.`,
          );
        } else if (payload?.crash_recovery === "CORRUPT_DB") {
          setMessage("Local state database failed integrity check. Original file was preserved.");
        }
      })
      .catch(() => undefined);
  }, []);
  if (!message) return null;
  return (
    <div className="startup-recovery-banner" role="status">
      {message}
    </div>
  );
}

/** Command route: one page, two desks. The desk lives in `?desk=` (deep-linkable). */
function CommandRoute({
  nowRouteProps,
}: {
  nowRouteProps: Omit<React.ComponentProps<typeof ModeNowRoute>, "desk">;
}) {
  const [searchParams] = useSearchParams();
  const desk: NowDeskVariant = searchParams.get("desk") === "signals" ? "signals" : "overview";
  return (
    <>
      <CommandDeskTabs desk={desk} />
      <ModeNowRoute {...nowRouteProps} desk={desk} />
    </>
  );
}

type WorkstationShellProps = {
  mode: Mode;
  onUiMode: (mode: Mode) => void;
  readiness: ShellReadiness;
};

function LiveCanaryRoute({ mode }: { mode: Mode }) {
  if (mode !== "LIVE") {
    return <p role="status">Live Canary is available only in a Live operator session.</p>;
  }
  return <LiveCanaryControlPlanePage mode={mode} />;
}

export function WorkstationShell({ mode, onUiMode, readiness }: WorkstationShellProps) {
  const navigate = useNavigate();
  const client = useQueryClient();
  const [drawerPayload, setDrawerPayload] = useState<Record<string, unknown> | null>(null);
  const [inspectorPayload, setInspectorPayload] = useState<Record<string, unknown> | null>(null);
  const [inspectorTab, setInspectorTab] = useState<string | null>(null);
  const [cursorIndex, setCursorIndex] = useState(0);
  const [maxIndex, setMaxIndex] = useState(0);
  const [scrubState, setScrubState] = useState<ScrubState>("idle");
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [assistantBusy, setAssistantBusy] = useState(false);
  const [selectionRef, setSelectionRef] = useState<string | null>(null);
  const contextQuery = useContextQuery();
  const attentionQuery = useAttentionQuery();
  const replaySessionQuery = useReplaySessionQuery();
  const assistantStatusQuery = useAssistantStatusQuery(assistantOpen);
  const assistantMessagesQuery = useAssistantMessagesQuery(conversationId);
  const contextState = contextQuery.isLoading
    ? "loading"
    : contextQuery.error || !contextQuery.data
      ? "error"
      : "ready";
  const modeEvaluation = evaluateModeContext(mode, contextQuery.data?.as_of_context);
  const paperActionsPermitted =
    contextState === "ready" && modeEvaluation.paperActionsPermitted;
  const auth = useOptionalAuth();
  const operatorPaperSubmitPermitted =
    paperActionsPermitted && (auth?.permitsCapability("paper.order.submit") ?? true);
  const attentionState: LoadState = attentionQuery.isLoading
    ? "loading"
    : attentionQuery.error || !attentionQuery.data
      ? "error"
      : "ready";
  const replayState: LoadState = replaySessionQuery.isLoading
    ? "loading"
    : replaySessionQuery.error || !replaySessionQuery.data
      ? "error"
      : "ready";

  useEffect(() => {
    if (replaySessionQuery.data) {
      setCursorIndex(replaySessionQuery.data.cursor_index);
      setMaxIndex(Math.max(0, replaySessionQuery.data.event_count - 1));
    }
  }, [replaySessionQuery.data]);

  useEffect(() => {
    if (!assistantOpen) return;
    if (conversationId) return;
    let cancelled = false;
    api.createAssistantConversation("Replay research session").then((conversation) => {
      if (!cancelled) setConversationId(conversation.conversation_id);
    });
    return () => {
      cancelled = true;
    };
  }, [assistantOpen, conversationId]);

  const refreshAll = async () => {
    await Promise.all([
      client.invalidateQueries({ queryKey: queryKeys.context }),
      client.invalidateQueries({ queryKey: queryKeys.attention }),
      client.invalidateQueries({ queryKey: queryKeys.opportunitiesSummary }),
      client.invalidateQueries({ queryKey: ["instrument"] }),
    ]);
  };

  const openExplainRef = async (ref: string) => {
    setSelectionRef(ref);
    setDrawerPayload(await api.getExplain(ref));
  };

  const openInspectRef = async (ref: string) => {
    setInspectorPayload(await api.getInspect(ref));
    setInspectorTab(null);
  };

  const openSqueezeHistory = async (symbol: string) => {
    const ref = `inspect:squeeze:timeline:${symbol.toUpperCase()}`;
    setInspectorPayload(await api.getInspect(ref));
    setInspectorTab("TIMELINE");
  };

  const openExplain = async (item: AttentionItem) => {
    await openExplainRef(item.explanation_ref);
  };

  const openInspect = async (item: AttentionItem) => {
    await openInspectRef(item.explanation_ref.replace("explain:", "inspect:"));
  };

  const scrub = async (index: number) => {
    setScrubState("pending");
    try {
      await api.scrubReplay(index);
      setCursorIndex(index);
      setMaxIndex(Math.max(maxIndex, index));
      await refreshAll();
      setScrubState("idle");
    } catch {
      setScrubState("error");
    }
  };

  const submitAssistantPrompt = async (prompt: string) => {
    if (!conversationId) return;
    setAssistantBusy(true);
    try {
      await api.submitAssistantPrompt(conversationId, prompt, selectionRef ?? undefined);
      await client.invalidateQueries({
        queryKey: queryKeys.assistantMessages(conversationId),
      });
      await client.invalidateQueries({ queryKey: queryKeys.assistantConversations });
    } finally {
      setAssistantBusy(false);
    }
  };

  const openAttentionWorkspace = (item: AttentionItem) => {
    if (item.instrument_id) {
      const query = new URLSearchParams({ attention: item.attention_id });
      if (item.opportunity_id) query.set("opportunity", item.opportunity_id);
      navigate(`/workspace/${encodeURIComponent(item.instrument_id)}?${query.toString()}`);
    }
  };

  const nowRouteProps = {
    mode,
    paperActionsPermitted: operatorPaperSubmitPermitted,
    items: attentionQuery.data?.items ?? [],
    tierSummary: attentionQuery.data?.tier_summary,
    attentionState,
    replayState,
    cursorIndex,
    eventCount: replaySessionQuery.data?.event_count,
    scrubState,
    onScrub: (index: number) => {
      void scrub(index);
    },
    onWhy: openExplain,
    onExplain: openExplain,
    onInspect: openInspect,
    onOpenWorkspace: openAttentionWorkspace,
    onAttentionRetry: () => void client.invalidateQueries({ queryKey: queryKeys.attention }),
  };

  const commandRoute = <CommandRoute nowRouteProps={nowRouteProps} />;
  const location = useLocation();
  const platform = usePlatformState();
  const described = describeCapability(location.pathname, location.search);
  const pin = described.id ? platform.pinFor(described.id) : null;
  const routeLocation = pin
    ? { ...location, pathname: location.pathname.replace(/^\/workspace\/[^/]+/, `/workspace/${encodeURIComponent(pin)}`) }
    : undefined;
  const selectionCleared = platform.cleared && !pin && Boolean(described.instrumentId);
  useEffect(() => {
    if (!described.id || pin || platform.cleared || !platform.instrumentId) return;
    const match = location.pathname.match(/^\/workspace\/([^/]+)(\/.*)?$/);
    if (!match || decodeURIComponent(match[1]) === platform.instrumentId) return;
    const rest = match[2] ?? "";
    navigate(`/workspace/${encodeURIComponent(platform.instrumentId)}${rest}${location.search}${location.hash}`, { replace: true });
  }, [described.id, described.instrumentId, pin, platform.cleared, platform.instrumentId, location.hash, location.pathname, location.search, navigate]);
  useEffect(() => {
    if (described.id) platform.rememberPanel(described.id);
    // Record the open capability once per id. The recorder closes over the latest layout.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [described.id]);

  const asOf = contextQuery.data?.as_of_context;
  const capabilityBody = selectionCleared ? (
    <p className="empty-state">No instrument selected.</p>
  ) : (
    <CapabilityErrorBoundary label={described.title || "Panel"} resetKey={described.id ?? location.pathname}>
      <LazyBoundary>
        <Routes {...(routeLocation ? { location: routeLocation } : {})}>
            <Route path="/" element={commandRoute} />
            <Route path="/screener" element={null} />
            <Route path="/signals" element={<SignalsRedirect />} />
            <Route path="/explore" element={<ExploreRedirect />} />
            <Route path="/discover" element={<Navigate to="/radar" replace />} />
            <Route path="/radar/screeners" element={<RadarScreenersRedirect />} />
            <Route
              path="/radar"
              element={
                <ModeRadarRoute
                  mode={mode}
                  paperActionsPermitted={operatorPaperSubmitPermitted}
                  onExplain={openExplain}
                  onInspect={openInspect}
                  onOpenWorkspace={openAttentionWorkspace}
                />
              }
            />
            <Route path="/workspace" element={<WorkspaceIndex />} />
            <Route path="/lab/*" element={<ModeLabRoute mode={mode} />} />
            <Route
              path="/workspace/:symbol"
              element={
                <WorkspaceRoute
                  mode={mode}
                  paperActionsPermitted={operatorPaperSubmitPermitted}
                  cursorIndex={cursorIndex}
                  maxIndex={maxIndex}
                  onScrub={scrub}
                  onExplain={openExplainRef}
                  onInspect={openInspectRef}
                  onOpenSqueezeHistory={openSqueezeHistory}
                />
              }
            />
            <Route
              path="/workspace/:symbol/squeeze"
              element={
                <ModeSqueezeWorkspaceRoute
                  mode={mode}
                  onExplain={openExplainRef}
                  onInspect={openInspectRef}
                  onOpenHistory={openSqueezeHistory}
                />
              }
            />
            <Route
              path="/workspace/:symbol/order-flow"
              element={
                <ModeOrderFlowWorkspaceRoute
                  mode={mode}
                  onExplain={openExplainRef}
                  onInspect={openInspectRef}
                />
              }
            />
            <Route
              path="/workspace/:symbol/order-book"
              element={
                <ModeOrderBookWorkspaceRoute
                  mode={mode}
                  onExplain={openExplainRef}
                  onInspect={openInspectRef}
                />
              }
            />
            <Route
              path="/workspace/:symbol/futures"
              element={
                <ModeFuturesWorkspaceRoute
                  mode={mode}
                  onExplain={openExplainRef}
                  onInspect={openInspectRef}
                />
              }
            />
            <Route
              path="/workspace/:symbol/catalyst"
              element={
                <ModeCatalystWorkspaceRoute
                  mode={mode}
                  onExplain={openExplainRef}
                  onInspect={openInspectRef}
                />
              }
            />
            <Route
              path="/workspace/:symbol/fund-etf"
              element={
                <ModeFundEtfWorkspaceRoute
                  mode={mode}
                  onExplain={openExplainRef}
                  onInspect={openInspectRef}
                />
              }
            />
            <Route
              path="/workspace/:symbol/options"
              element={
                <ModeOptionsWorkspaceRoute
                  mode={mode}
                  onExplain={openExplainRef}
                  onInspect={openInspectRef}
                />
              }
            />
            <Route
              path="/workspace/:symbol/large-transactions"
              element={
                <ModeLargeTransactionsWorkspaceRoute
                  mode={mode}
                  onExplain={openExplainRef}
                  onInspect={openInspectRef}
                />
              }
            />
            <Route
              path="/workspace/:symbol/disclosure"
              element={
                <ModeDisclosureWorkspaceRoute
                  mode={mode}
                  onExplain={openExplainRef}
                  onInspect={openInspectRef}
                />
              }
            />
            <Route
              path="/workspace/:symbol/institutional-flow"
              element={
                <ModeInstitutionalFlowWorkspaceRoute
                  mode={mode}
                  onExplain={openExplainRef}
                  onInspect={openInspectRef}
                />
              }
            />
            <Route path="/portfolio/evaluation" element={<EvaluationPage mode={mode} />} />
            <Route path="/research/*" element={<ModeResearchRoute mode={mode} />} />
            <Route
              path="/portfolio"
              element={
                <ModePortfolioRoute
                  mode={mode}
                  paperActionsPermitted={operatorPaperSubmitPermitted}
                />
              }
            />
            <Route path="/live-canary" element={<LiveCanaryRoute mode={mode} />} />
            <Route path="/settings" element={<OperatorSettingsPage mode={mode} />} />
            <Route path="/control" element={<OperatorControlCenterPage mode={mode} />} />
            <Route path="/diagnostics/provider" element={<ProviderHealthPanel />} />
            <Route path="/assistant/history" element={<AssistantHistoryPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </LazyBoundary>
    </CapabilityErrorBoundary>
  );

  return (
    <LazyBoundary label="Loading workstation…">
    <ImpProductChrome
      mode={mode}
      onUiMode={onUiMode}
      onEscape={() => {
        setDrawerPayload(null);
        setInspectorPayload(null);
        setAssistantOpen(false);
      }}
      onToggleAssistant={() => setAssistantOpen((open) => !open)}
      topStack={
        <>
          <LazyBoundary>
            <StatusBar mode={mode} context={contextQuery.data} contextState={contextState} />
          </LazyBoundary>
          {contextQuery.data ? (
            <LazyBoundary>
              <ImpContextTrustLayer context={contextQuery.data} />
            </LazyBoundary>
          ) : null}
          <p className="platform-backend-facts" data-backend-data-mode={asOf?.data_mode ?? ""} data-backend-execution-mode={asOf?.execution_mode ?? ""} data-backend-authority={asOf?.execution_authority ?? ""}>
            {asOf ? `DATA ${asOf.data_mode} · EXEC ${asOf.execution_mode} · AUTH ${asOf.execution_authority}` : "Backend context unavailable"}
          </p>
          {readiness.state === "ERROR" ? (
            <div className="startup-recovery-banner" role="alert">
              <p>Could not connect to the platform. The workspace stays open.</p>
              <button type="button" onClick={readiness.retry}>Retry readiness</button>
            </div>
          ) : null}
          {contextState === "error" ? (
            <div className="startup-recovery-banner" role="alert">
              <p>Platform context is unavailable. The workspace stays open.</p>
              <button type="button" onClick={() => void contextQuery.refetch()}>Retry context</button>
            </div>
          ) : null}
          <StartupRecoveryBanner />
        </>
      }
    >
      <div className="app-shell imp-product-embedded">
      <div className="app-body">
        <main className="main-content platform-stage" id="imp-main-content" tabIndex={-1}>
          <ShellLocationMarker />
          <section className="platform-screener platform-data" aria-label="Main Screener" data-market-paint="true">
            <LazyBoundary label="Loading Screener…"><ScreenerPage /></LazyBoundary>
          </section>
          {described.id ? (
            <LazyBoundary label="Loading panel…">
            <CapabilityFrame
              id={described.id}
              title={described.title}
              instrumentId={platform.instrumentFor(described.id) ?? described.instrumentId}
              pinned={Boolean(pin)}
              maximized={platform.geometryFor(described.id).maximized}
              source={asOf?.data_mode}
              timestamp={asOf?.as_of_time}
              dataMode={asOf?.data_mode}
              failed={contextState === "error"}
              onMaximize={() => {
                if (!described.id) return;
                platform.rememberPanel(described.id, { maximized: !platform.geometryFor(described.id).maximized });
              }}
              onPin={described.instrumentId || platform.instrumentId ? () => {
                if (!described.id) return;
                const current = pin ?? described.instrumentId ?? platform.instrumentId;
                if (!current) return;
                platform.setPin(described.id, pin ? null : current);
              } : undefined}
              onClose={() => navigate("/screener")}
            >
              {capabilityBody}
            </CapabilityFrame>
            </LazyBoundary>
          ) : capabilityBody}
        </main>
        {assistantOpen ? (
          <LazyBoundary label="Loading assistant…">
          <CapabilityFrame id="assistant" title="Assistant" onClose={() => setAssistantOpen(false)} failed={contextState === "error"} source={asOf?.data_mode} timestamp={asOf?.as_of_time} dataMode={asOf?.data_mode}>
            <LazyBoundary label="Loading assistant…">
              <AssistantSidecar
                open
                status={assistantStatusQuery.data}
                messages={assistantMessagesQuery.data?.messages ?? []}
                loading={assistantBusy || assistantMessagesQuery.isLoading}
                conversationId={conversationId}
                selectionRef={selectionRef}
                onClose={() => setAssistantOpen(false)}
                onSubmit={submitAssistantPrompt}
                onCitationClick={async (ref) => {
                  if (ref.startsWith("inspect:")) {
                    await openInspectRef(ref);
                    return;
                  }
                  await openExplainRef(ref);
                }}
              />
            </LazyBoundary>
          </CapabilityFrame>
          </LazyBoundary>
        ) : null}
      </div>
      {!assistantOpen ? (
        <button type="button" className="assistant-toggle" onClick={() => setAssistantOpen(true)} title="Toggle research assistant (A)">
          Assistant
        </button>
      ) : null}
      <ExplanationDrawer payload={drawerPayload} onClose={() => setDrawerPayload(null)} />
      <InspectorPanel
        payload={inspectorPayload}
        preferredTab={inspectorTab}
        onClose={() => {
          setInspectorPayload(null);
          setInspectorTab(null);
        }}
      />
      </div>
    </ImpProductChrome>
    </LazyBoundary>
  );
}

function ProductEntry() {
  const [uiMode, setUiMode] = useState<Mode>("DEMO");
  const readiness = useShellReadiness();
  return (
    <PlatformStateProvider>
      <div className="platform-shell-root platform-atmosphere" data-testid="platform-shell" data-platform-shell="open" data-ui-mode={uiMode} data-readiness={readiness.state} data-shell-epoch="1">
        <WorkstationShell mode={uiMode} onUiMode={setUiMode} readiness={readiness} />
      </div>
    </PlatformStateProvider>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <OperatorLoginGate>
        <QueryClientProvider client={queryClient}>
          <BrowserRouter>
            <ProductEntry />
          </BrowserRouter>
        </QueryClientProvider>
      </OperatorLoginGate>
    </AuthProvider>
  );
}
