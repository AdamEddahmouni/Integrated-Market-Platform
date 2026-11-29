import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { QueryClient, QueryClientProvider, useQueryClient } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { api, type AttentionItem } from "./api/client";
import {
  queryKeys,
  useAssistantMessagesQuery,
  useAssistantStatusQuery,
  useContextQuery,
  useReplaySessionQuery,
} from "./api/hooks";
import { ExplanationDrawer } from "./components/ExplanationDrawer";
import { InspectorPanel } from "./components/InspectorPanel";
import { LazyBoundary } from "./components/LazyBoundary";
import { ModeRadarRoute } from "./components/ModeRadarRoute";
import { ModePortfolioRoute } from "./components/ModePortfolioRoute";
import { ModeResearchRoute } from "./components/ModeResearchRoute";
import { ModeLabRoute } from "./components/ModeLabRoute";
import { AuthProvider, useOptionalAuth } from "./auth/AuthProvider";
import { OperatorLoginGate } from "./auth/OperatorLoginGate";
import { evaluateModeContext, modeForContext } from "./components/mode-session/modeAuthority";
import type { Mode } from "./components/mode-session/types";
import { CapabilityErrorBoundary } from "./platform/capabilityBoundary";
import { redirectLocation } from "./platform/capabilityModel";
import { PlatformStateProvider, usePlatformState } from "./platform/instrumentSelection";
import { decodeInstrumentRouteParam } from "./api/instrumentIdentity";
import { ShellLocationMarker } from "./platform/ShellLocationMarker";
import { useShellReadiness, type ShellReadiness } from "./platform/useShellReadiness";
const CapabilityDock = lazy(() =>
  import("./components/shell/CapabilityDock").then((module) => ({ default: module.CapabilityDock })),
);
const UtilityDrawer = lazy(() =>
  import("./components/shell/UtilityDrawer").then((module) => ({ default: module.UtilityDrawer })),
);
const ExitPlatformButton = lazy(() =>
  import("./components/shared/ExitPlatformButton").then((module) => ({ default: module.ExitPlatformButton })),
);
import {
  detachedKindForPanel,
  loadShellCapabilities,
  isResearchSectionPath,
  panelForPath,
  saveShellCapabilities,
  type DetachedWindowSpec,
  type ShellCapabilities,
  type ShellPanelId,
} from "./platform/shellCapabilities";
import {
  clearShellClosing,
  closeDetachedWindows,
  createDetachedSpec,
  dismissDetachedWindows,
  focusDetachedWindow,
  loadUiMode,
  markShellClosing,
  openDetachedWindow,
  parseDetachedSpec,
  pendingDetachedCount,
  restoreDetachedWindows,
  reattachTrackedWindow,
  saveUiMode,
  subscribeDetachedCount,
  subscribeWindowMessages,
  trackedDetachedSpecs,
} from "./platform/windowBridge";
import type { PrimaryNavId } from "./components/NavShell";
import type { GlobalSearchTarget } from "./components/imp-product/ImpCommandSearch";
import type { LoadState, ScrubState } from "./components/demo-now/DemoNowPage";
import { ResearchLabNav } from "./components/shell/ResearchLabNav";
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
  import("./components/AssistantHistoryPage").then((module) => ({ default: module.AssistantHistoryPage })),
);
const ScreenerEntry = lazy(() =>
  import("./components/screener/ScreenerEntry").then((module) => ({ default: module.ScreenerEntry })),
);
const AssistantSidecar = lazy(() =>
  import("./components/AssistantSidecar").then((module) => ({ default: module.AssistantSidecar })),
);
const ModeSqueezeWorkspaceRoute = lazy(() =>
  import("./components/squeeze/ModeSqueezeWorkspaceRoute").then((module) => ({ default: module.ModeSqueezeWorkspaceRoute })),
);
const ModeOrderFlowWorkspaceRoute = lazy(() =>
  import("./components/orderflow/ModeOrderFlowWorkspaceRoute").then((module) => ({ default: module.ModeOrderFlowWorkspaceRoute })),
);
const ModeOptionsWorkspaceRoute = lazy(() =>
  import("./components/options/ModeOptionsWorkspaceRoute").then((module) => ({ default: module.ModeOptionsWorkspaceRoute })),
);
const ModeLargeTransactionsWorkspaceRoute = lazy(() =>
  import("./components/largetransactions/ModeLargeTransactionsWorkspaceRoute").then((module) => ({ default: module.ModeLargeTransactionsWorkspaceRoute })),
);
const ModeOrderBookWorkspaceRoute = lazy(() =>
  import("./components/orderbook/ModeOrderBookWorkspaceRoute").then((module) => ({ default: module.ModeOrderBookWorkspaceRoute })),
);
const ModeFuturesWorkspaceRoute = lazy(() =>
  import("./components/futures/ModeFuturesWorkspaceRoute").then((module) => ({ default: module.ModeFuturesWorkspaceRoute })),
);
const ModeCatalystWorkspaceRoute = lazy(() =>
  import("./components/catalyst/ModeCatalystWorkspaceRoute").then((module) => ({ default: module.ModeCatalystWorkspaceRoute })),
);
const ModeFundEtfWorkspaceRoute = lazy(() =>
  import("./components/fundetf/ModeFundEtfWorkspaceRoute").then((module) => ({ default: module.ModeFundEtfWorkspaceRoute })),
);
const ModeDisclosureWorkspaceRoute = lazy(() =>
  import("./components/disclosure/ModeDisclosureWorkspaceRoute").then((module) => ({ default: module.ModeDisclosureWorkspaceRoute })),
);
const ModeInstitutionalFlowWorkspaceRoute = lazy(() =>
  import("./components/institutional/ModeInstitutionalFlowWorkspaceRoute").then((module) => ({ default: module.ModeInstitutionalFlowWorkspaceRoute })),
);
const WorkspaceRoute = lazy(() =>
  import("./components/WorkspaceRoute").then((module) => ({ default: module.WorkspaceRoute })),
);
const WorkspaceIndex = lazy(() =>
  import("./components/WorkspaceIndex").then((module) => ({ default: module.WorkspaceIndex })),
);
const OperatorSettingsPage = lazy(() =>
  import("./components/OperatorSettingsPage").then((module) => ({ default: module.OperatorSettingsPage })),
);
const ImpContextTrustLayer = lazy(() =>
  import("./components/imp-product/ImpContextTrustLayer").then((module) => ({ default: module.ImpContextTrustLayer })),
);
const ImpProductChrome = lazy(() =>
  import("./components/imp-product/ImpProductChrome").then((module) => ({ default: module.ImpProductChrome })),
);
const ProviderHealthPanel = lazy(() =>
  import("./components/live/ProviderHealthPanel").then((module) => ({ default: module.ProviderHealthPanel })),
);
const LiveCanaryControlPlanePage = lazy(() =>
  import("./components/live/LiveCanaryControlPlanePage").then((module) => ({ default: module.LiveCanaryControlPlanePage })),
);
const CapabilityFrame = lazy(() =>
  import("./platform/CapabilityFrame").then((module) => ({ default: module.CapabilityFrame })),
);
const StatusBar = lazy(() =>
  import("./components/mode-session/StatusBar").then((module) => ({ default: module.StatusBar })),
);
const DetachedWindow = lazy(() =>
  import("./components/shell/DetachedWindow").then((module) => ({ default: module.DetachedWindow })),
);

const queryClient = new QueryClient();

const PANEL_TITLES: Record<ShellPanelId, string> = {
  portfolio: "Portfolio",
  evaluation: "Portfolio Evaluation",
  research: "Research",
  workspace: "Workspace",
  radar: "Opportunities",
  "live-canary": "Live Canary",
  "assistant-history": "Assistant History",
};

function dockTitleFor(panelId: ShellPanelId, path: string): string {
  if (panelId === "research" && (path === "/lab" || path.startsWith("/lab/"))) return "Research · Lab";
  return PANEL_TITLES[panelId];
}

function dockSubtitleFor(panelId: ShellPanelId): string {
  if (panelId === "portfolio") return "Positions, balances, orders, and performance. Monitoring only.";
  if (panelId === "evaluation") return "Portfolio evaluation from the existing backend contract.";
  if (panelId === "research") return "Models, forecasts, backtests, evidence, and the integrated Lab.";
  if (panelId === "workspace") return "Instrument workspace beside the permanent Screener.";
  if (panelId === "radar") return "Opportunity ranking preserved as a Screener-side panel.";
  if (panelId === "live-canary") return "Existing Live Canary gates; Live remains observational.";
  return "Prior research-assistant conversations.";
}

const RESTORE_NOTICE_DISMISSED_KEY = "imp.shell.restoreNotice.dismissed.v1";

function restoreNoticeDismissed(): boolean {
  try {
    return window.sessionStorage.getItem(RESTORE_NOTICE_DISMISSED_KEY) === "1";
  } catch {
    return false;
  }
}

/**
 * Startup recovery notice. A restored Paper session only concerns the Paper
 * view, so it is shown there alone, in plain language, and can be dismissed for
 * the browser session. A failed database integrity check is shown in every mode.
 */
function StartupRecoveryBanner({ mode }: { mode: Mode }) {
  const [recovery, setRecovery] = useState<string | null>(null);
  const [dismissed, setDismissed] = useState(() => restoreNoticeDismissed());
  useEffect(() => {
    void fetch("/state/startup")
      .then((response) => response.json())
      .then((payload) => {
        const value = payload?.crash_recovery;
        setRecovery(value === "OPEN_SESSION_DETECTED" || value === "CORRUPT_DB" ? value : null);
      })
      .catch(() => undefined);
  }, []);
  if (recovery === "CORRUPT_DB") {
    return (
      <div className="startup-recovery-banner" role="status">
        Local state database failed integrity check. Original file was preserved.
      </div>
    );
  }
  if (recovery !== "OPEN_SESSION_DETECTED" || mode !== "PAPER" || dismissed) return null;
  const dismiss = () => {
    setDismissed(true);
    try {
      window.sessionStorage.setItem(RESTORE_NOTICE_DISMISSED_KEY, "1");
    } catch {
      // Storage may be unavailable; the notice still closes for this mount.
    }
  };
  return (
    <div className="startup-recovery-banner" role="status" data-testid="paper-restore-notice">
      <p>A previous Paper session was restored; positions update when fresh data arrives.</p>
      <button type="button" className="imp-text-button" onClick={dismiss}>Dismiss</button>
    </div>
  );
}

/**
 * Legacy deep links keep their meaning inside the unified shell. They never
 * render a second application and never reintroduce Command/Radar/Workspace/
 * Lab/Control as primary destinations.
 */
function LegacyPathRedirect({ onUnknownPath }: { onUnknownPath: (message: string) => void }) {
  const navigate = useNavigate();
  const location = useLocation();
  useEffect(() => {
    const path = location.pathname.replace(/\/+$/, "") || "/";
    const params = new URLSearchParams(location.search);
    if (panelForPath(path)) return;
    if (path === "/signals") {
      navigate("/screener", { replace: true });
      return;
    }
    if (path === "/control") {
      navigate("/diagnostics/provider", { replace: true });
      return;
    }
    if (path === "/discover") {
      navigate("/radar", { replace: true });
      return;
    }
    if (path === "/explore") {
      navigate(redirectLocation("/screener", params, location.hash), { replace: true });
      return;
    }
    if (path === "/radar/screeners") {
      navigate(params.get("q") ? redirectLocation("/screener", params, location.hash) : "/radar", { replace: true });
      return;
    }
    if (path === "/" || path === "/command" || path === "/screener" || path === "/settings" || path === "/diagnostics/provider") return;
    onUnknownPath("Page not found. The Main Screener is open.");
    navigate("/screener", { replace: true });
  }, [location.hash, location.pathname, location.search, navigate, onUnknownPath]);
  return null;
}

function LiveCanaryRoute({ mode }: { mode: Mode }) {
  if (mode !== "LIVE") {
    return <p role="status">Live Canary is available only in a Live operator session.</p>;
  }
  return <LiveCanaryControlPlanePage mode={mode} />;
}

type WorkstationShellProps = {
  mode: Mode;
  onUiMode: (mode: Mode) => void;
  readiness: ShellReadiness;
};

export function WorkstationShell({ mode, onUiMode, readiness }: WorkstationShellProps) {
  const navigate = useNavigate();
  const location = useLocation();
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
  const [assistantError, setAssistantError] = useState<string | null>(null);
  const [selectionRef, setSelectionRef] = useState<string | null>(null);
  const [shellState, setShellState] = useState<ShellCapabilities>(() => loadShellCapabilities());
  const [maximizedPanel, setMaximizedPanel] = useState<ShellPanelId | null>(() => {
    const initialPanel = panelForPath(window.location.pathname);
    return initialPanel === "workspace" || initialPanel === "portfolio" ? initialPanel : null;
  });
  const [shellMessage, setShellMessage] = useState("");
  const [blockedDetach, setBlockedDetach] = useState<DetachedWindowSpec | null>(null);
  const [restorableCount, setRestorableCount] = useState(() => pendingDetachedCount());
  const [detachedSpecs, setDetachedSpecs] = useState(trackedDetachedSpecs);
  const detachedSpecsRef = useRef(detachedSpecs);
  const reattachingId = useRef<string | null>(null);
  const returnPanelRef = useRef("/screener");

  const contextQuery = useContextQuery({ refetchInterval: 5_000 });
  const replaySessionQuery = useReplaySessionQuery();
  const assistantStatusQuery = useAssistantStatusQuery(assistantOpen);
  const assistantMessagesQuery = useAssistantMessagesQuery(conversationId);
  const auth = useOptionalAuth();
  const platform = usePlatformState();

  const path = location.pathname;
  const panelId = panelForPath(path);
  const maximized = panelId !== null && maximizedPanel === panelId;
  useEffect(() => {
    setMaximizedPanel((current) => panelId === "workspace" || panelId === "portfolio" ? panelId : current === panelId ? current : null);
  }, [panelId]);
  const utility: "settings" | "diagnostics" | null =
    path === "/settings" ? "settings" : path === "/diagnostics/provider" ? "diagnostics" : null;
  useEffect(() => {
    if (contextQuery.isLoading) return;
    if (path === "/") navigate(mode === "PAPER" ? "/command" : "/screener", { replace: true });
    else if (path === "/command" && mode !== "PAPER") navigate("/screener", { replace: true });
  }, [contextQuery.isLoading, mode, navigate, path]);

  useEffect(() => {
    if (path !== "/command" || location.hash !== "#autonomous-activity") return;
    const frame = requestAnimationFrame(() => {
      document.getElementById("autonomous-activity")?.scrollIntoView({ block: "start", behavior: "smooth" });
    });
    return () => cancelAnimationFrame(frame);
  }, [location.hash, path]);

  const contextState: LoadState = contextQuery.isLoading
    ? "loading"
    : contextQuery.error || !contextQuery.data
      ? "error"
      : "ready";
  const modeEvaluation = evaluateModeContext(mode, contextQuery.data?.as_of_context);
  const paperActionsPermitted = contextState === "ready" && modeEvaluation.paperActionsPermitted;
  const operatorPaperSubmitPermitted =
    paperActionsPermitted && (auth?.permitsCapability("paper.order.submit") ?? true);

  const asOf = contextState === "ready" ? contextQuery.data?.as_of_context : undefined;
  const primarySurface: "command" | "screener" = mode === "PAPER" && !panelId && (path === "/command" || path === "/") ? "command" : "screener";
  const activeNav: PrimaryNavId =
    panelId === "workspace" ? "workspace"
      : panelId === "portfolio" || panelId === "evaluation" ? "portfolio"
        : panelId === "research" ? "research"
          : mode === "PAPER" && !panelId && (path === "/command" || path === "/") ? (location.hash === "#autonomous-activity" ? "activity" : "command")
            : "screener";

  const pin = panelId === "workspace" ? platform.pinFor("workspace") : null;
  const workspaceMatch = path.match(/^\/workspace\/([^/]+)/);
  const workspaceSymbol = workspaceMatch ? decodeInstrumentRouteParam(workspaceMatch[1]) : "";
  const workspaceCleared = panelId === "workspace" && platform.cleared && !pin;
  const dockInstrument = panelId === "workspace" && !workspaceCleared
    ? pin ?? (workspaceSymbol || platform.instrumentId)
    : null;
  const dockTitle = panelId ? dockTitleFor(panelId, path) : "";
  const routeLocation = pin && workspaceMatch
    ? { ...location, pathname: path.replace(/^\/workspace\/[^/]+/, `/workspace/${encodeURIComponent(pin)}`) }
    : undefined;

  useEffect(() => {
    saveShellCapabilities(shellState);
  }, [shellState]);

  useEffect(() => {
    if (!panelId && !utility) returnPanelRef.current = `${path}${location.search}${location.hash}`;
  }, [location.hash, location.search, panelId, path, utility]);

  useEffect(() => {
    if (panelId !== "research" || !isResearchSectionPath(path)) return;
    const view = path === "/lab" || path.startsWith("/lab/") ? "lab" : "research";
    setShellState((state) => state.researchPath === path ? state : { ...state, researchView: view, researchPath: path });
  }, [panelId, path]);

  useEffect(() => {
    if (replaySessionQuery.data) {
      setCursorIndex(replaySessionQuery.data.cursor_index);
      setMaxIndex(Math.max(0, replaySessionQuery.data.event_count - 1));
    }
  }, [replaySessionQuery.data]);

  // Opening the assistant is a read: no conversation is created until the
  // first message is sent (see `submitAssistantPrompt`).
  const assistantToggleRef = useRef<HTMLButtonElement | null>(null);
  const assistantWasOpen = useRef(false);
  useEffect(() => {
    // Closing the assistant returns focus to the control that opens it.
    if (assistantWasOpen.current && !assistantOpen) assistantToggleRef.current?.focus();
    assistantWasOpen.current = assistantOpen;
  }, [assistantOpen]);

  useEffect(() => {
    clearShellClosing();
  }, []);

  useEffect(() => subscribeDetachedCount((count) => {
    setRestorableCount(count);
    const next = trackedDetachedSpecs();
    const closed = detachedSpecsRef.current.find((item) => item.id !== reattachingId.current &&
      !next.some((open) => open.id === item.id));
    if (closed) setShellMessage(`${closed.label} window closed.`);
    detachedSpecsRef.current = next;
    setDetachedSpecs(next);
  }), []);

  useEffect(() => subscribeWindowMessages((message) => {
    if (message.type === "reattach") {
      setShellMessage("");
      setBlockedDetach(null);
      navigate(message.spec.path);
    }
  }), [navigate]);

  useEffect(() => {
    const onPageHide = () => {
      // Keep saved records for restoration while this shell closes its popups.
      markShellClosing();
      closeDetachedWindows();
    };
    window.addEventListener("pagehide", onPageHide);
    return () => window.removeEventListener("pagehide", onPageHide);
  }, []);

  const previousWorkspaceSelection = useRef({ id: platform.instrumentId, pin });
  useEffect(() => {
    const previous = previousWorkspaceSelection.current;
    previousWorkspaceSelection.current = { id: platform.instrumentId, pin };
    if (panelId !== "workspace" || pin || platform.cleared || !platform.instrumentId || !workspaceSymbol) return;
    // Direct links keep their instrument until the operator changes the shared
    // selection or unpins the dock. A saved selection cannot replace a link.
    if (previous.id === platform.instrumentId && !previous.pin) return;
    if (workspaceSymbol === platform.instrumentId) return;
    const rest = path.replace(/^\/workspace\/[^/]+/, "");
    navigate(`/workspace/${encodeURIComponent(platform.instrumentId)}${rest}${location.search}${location.hash}`, { replace: true });
  }, [location.hash, location.search, navigate, panelId, path, pin, platform.cleared, platform.instrumentId, workspaceSymbol]);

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
  const openExplain = async (item: AttentionItem) => openExplainRef(item.explanation_ref);
  const openInspect = async (item: AttentionItem) => openInspectRef(item.explanation_ref.replace("explain:", "inspect:"));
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
    setAssistantBusy(true);
    setAssistantError(null);
    try {
      let id = conversationId;
      if (!id) {
        // Lazily created on the first sent message, never on open.
        const conversation = await api.createAssistantConversation("Research session");
        id = conversation.conversation_id;
        setConversationId(id);
      }
      await api.submitAssistantPrompt(id, prompt, selectionRef ?? undefined);
      await client.invalidateQueries({ queryKey: queryKeys.assistantMessages(id) });
      await client.invalidateQueries({ queryKey: queryKeys.assistantConversations });
    } catch {
      setAssistantError("The message could not be sent. Nothing was recorded for it; try again.");
    } finally {
      setAssistantBusy(false);
    }
  };
  const openAssistantConversation = (id: string) => {
    setAssistantError(null);
    setConversationId(id);
    setAssistantOpen(true);
  };
  const openAttentionWorkspace = (item: AttentionItem) => {
    if (!item.instrument_id) return;
    const query = new URLSearchParams({ attention: item.attention_id });
    if (item.opportunity_id) query.set("opportunity", item.opportunity_id);
    navigate(`/workspace/${encodeURIComponent(item.instrument_id)}?${query.toString()}`);
  };

  const dockTrigger = useRef<HTMLElement | null>(null);
  const closePanel = () => {
    setMaximizedPanel(null);
    const trigger = dockTrigger.current;
    (trigger?.isConnected ? trigger : document.getElementById("imp-main-content"))?.focus();
    dockTrigger.current = null;
    navigate(returnPanelRef.current || (mode === "PAPER" ? "/command" : "/screener"));
  };

  const openSettings = () => navigate("/settings");
  const openDiagnostics = () => navigate("/diagnostics/provider");
  const closeUtility = () => navigate(returnPanelRef.current || "/screener");

  const selectNav = (id: PrimaryNavId) => {
    const active = document.activeElement;
    dockTrigger.current = id !== "screener" && id !== "command" && active instanceof HTMLElement && active.closest(".imp-app-header") ? active : null;
    if (id === "command") navigate("/command");
    else if (id === "screener") navigate("/screener");
    else if (id === "workspace") navigate(platform.instrumentId ? `/workspace/${encodeURIComponent(platform.instrumentId)}` : "/workspace");
    else if (id === "activity") navigate("/command#autonomous-activity");
    else if (id === "portfolio") navigate("/portfolio");
    else navigate(shellState.researchPath ?? (shellState.researchView === "lab" ? "/lab" : "/research"));
  };

  const openSearchTarget = (target: GlobalSearchTarget) => {
    if (target === "settings") openSettings();
    else if (target === "diagnostics") openDiagnostics();
    else selectNav(target);
  };

  const openDetachedPanel = (spec: DetachedWindowSpec): boolean => {
    const handle = openDetachedWindow(spec);
    if (!handle) {
      setBlockedDetach(spec);
      setShellMessage(
        "The browser blocked the detached window. Allow pop-ups for this IMP origin, then retry. The panel stayed open here.",
      );
      return false;
    }
    setBlockedDetach(null);
    setShellMessage("");
    setMaximizedPanel(null);
    navigate("/screener");
    return true;
  };

  const detachPanel = () => {
    if (!panelId) return;
    const kind = path === "/lab" || path.startsWith("/lab/") ? "lab" : detachedKindForPanel(panelId);
    const spec = createDetachedSpec({
      kind,
      path: `${path}${location.search}`,
      instrument: dockInstrument,
      pinned: Boolean(pin),
      label: dockTitle,
    });
    openDetachedPanel(spec);
  };

  const reattachPanel = (spec: DetachedWindowSpec) => {
    reattachingId.current = spec.id;
    try {
      reattachTrackedWindow(spec.id);
      navigate(spec.path);
    } finally {
      reattachingId.current = null;
    }
  };

  const retryDetach = () => {
    if (blockedDetach) openDetachedPanel(blockedDetach);
  };

  const dismissShellMessage = () => {
    setShellMessage("");
    setBlockedDetach(null);
  };

  const restoreWindows = () => {
    const result = restoreDetachedWindows();
    if (result.blocked > 0) {
      setShellMessage(
        `The browser blocked ${result.blocked} detached ${result.blocked === 1 ? "window" : "windows"}. Allow pop-ups for this IMP origin, then try Restore again.`,
      );
    }
    // Restored windows are tracked, so the pending count drops to exactly the
    // number the browser blocked; the bridge subscription updates it.
  };

  const dismissRestore = () => {
    dismissDetachedWindows();
  };

  const capabilityBody = panelId ? (
    workspaceCleared ? (
      <p className="imp-empty-state">No instrument selected. Pinned panels keep their own instrument.</p>
    ) : (
      <CapabilityErrorBoundary label={dockTitle} resetKey={panelId}>
        <LazyBoundary>
          <Routes {...(routeLocation ? { location: routeLocation } : {})}>
            <Route path="/portfolio/evaluation" element={<EvaluationPage mode={mode} />} />
            <Route
              path="/portfolio"
              element={<ModePortfolioRoute mode={mode} paperActionsPermitted={operatorPaperSubmitPermitted} />}
            />
            <Route path="/research/*" element={<ModeResearchRoute mode={mode} />} />
            <Route path="/lab/*" element={<ModeLabRoute mode={mode} />} />
            <Route path="/workspace" element={<WorkspaceIndex />} />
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
              element={<ModeOrderFlowWorkspaceRoute mode={mode} onExplain={openExplainRef} onInspect={openInspectRef} />}
            />
            <Route
              path="/workspace/:symbol/order-book"
              element={<ModeOrderBookWorkspaceRoute mode={mode} onExplain={openExplainRef} onInspect={openInspectRef} />}
            />
            <Route
              path="/workspace/:symbol/futures"
              element={<ModeFuturesWorkspaceRoute mode={mode} onExplain={openExplainRef} onInspect={openInspectRef} />}
            />
            <Route
              path="/workspace/:symbol/catalyst"
              element={<ModeCatalystWorkspaceRoute mode={mode} onExplain={openExplainRef} onInspect={openInspectRef} />}
            />
            <Route
              path="/workspace/:symbol/fund-etf"
              element={<ModeFundEtfWorkspaceRoute mode={mode} onExplain={openExplainRef} onInspect={openInspectRef} />}
            />
            <Route
              path="/workspace/:symbol/options"
              element={<ModeOptionsWorkspaceRoute mode={mode} onExplain={openExplainRef} onInspect={openInspectRef} />}
            />
            <Route
              path="/workspace/:symbol/large-transactions"
              element={<ModeLargeTransactionsWorkspaceRoute mode={mode} onExplain={openExplainRef} onInspect={openInspectRef} />}
            />
            <Route
              path="/workspace/:symbol/disclosure"
              element={<ModeDisclosureWorkspaceRoute mode={mode} onExplain={openExplainRef} onInspect={openInspectRef} />}
            />
            <Route
              path="/workspace/:symbol/institutional-flow"
              element={<ModeInstitutionalFlowWorkspaceRoute mode={mode} onExplain={openExplainRef} onInspect={openInspectRef} />}
            />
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
            <Route path="/live-canary" element={<LiveCanaryRoute mode={mode} />} />
            <Route
              path="/assistant/history"
              element={<AssistantHistoryPage onOpenConversation={openAssistantConversation} />}
            />
            <Route path="*" element={null} />
          </Routes>
        </LazyBoundary>
      </CapabilityErrorBoundary>
    )
  ) : null;

  return (
    <LazyBoundary label="Loading workstation…">
      <ImpProductChrome
        mode={mode}
        onUiMode={onUiMode}
        activeNav={activeNav}
        onSelectNav={selectNav}
        onOpenPanel={openSearchTarget}
        restoration={{ count: restorableCount, onRestore: restoreWindows, onDismiss: dismissRestore }}
        utilityOpen={utility}
        onOpenSettings={openSettings}
        onOpenDiagnostics={openDiagnostics}
        onCloseUtility={closeUtility}
        onToggleAssistant={() => setAssistantOpen((open) => !open)}
        onEscape={() => {
          setDrawerPayload(null);
          setInspectorPayload(null);
          setAssistantOpen(false);
        }}
        topStack={
          <>
            <LazyBoundary>
              <StatusBar mode={mode} context={contextQuery.data} contextState={contextState} compact
                connectionLost={readiness.state === "ERROR" && contextState !== "ready"}
                onRetryConnection={() => {
                  readiness.retry();
                  void contextQuery.refetch();
                }}
                technicalDetails={asOf && contextQuery.data ? <>
                  <p
              className="platform-backend-facts"
              data-backend-data-mode={asOf?.data_mode ?? ""}
              data-backend-execution-mode={asOf?.execution_mode ?? ""}
              data-backend-authority={asOf?.execution_authority ?? ""}
            >
                    {`DATA ${asOf.data_mode} · EXEC ${asOf.execution_mode} · AUTH ${asOf.execution_authority}`}
                  </p>
                  <LazyBoundary><ImpContextTrustLayer context={contextQuery.data} /></LazyBoundary>
                </> : null}
                replayControls={asOf && replaySessionQuery.data ? (
              <div className="imp-replay-controls" role="group" aria-label="Replay controls">
                <span className="imp-replay-position">
                  Event {Math.min(cursorIndex + 1, Math.max(1, maxIndex + 1))} of {maxIndex + 1}
                </span>
                <button
                  type="button"
                  className="imp-text-button"
                  disabled={scrubState === "pending" || cursorIndex <= 0}
                  onClick={() => void scrub(cursorIndex - 1)}
                >
                  Previous event
                </button>
                <button
                  type="button"
                  className="imp-text-button"
                  disabled={scrubState === "pending" || cursorIndex >= maxIndex}
                  onClick={() => void scrub(cursorIndex + 1)}
                >
                  Next event
                </button>
                {scrubState === "pending" ? <span role="status">Moving replay…</span> : null}
                {scrubState === "error" ? (
                  <span role="status" className="imp-replay-error">
                    Replay could not move. The last confirmed event remains visible.
                  </span>
                ) : null}
              </div>
                ) : null} />
            </LazyBoundary>
            {shellMessage ? (
              <div className="imp-shell-message" role="alert">
                <span>{shellMessage}</span>
                {blockedDetach ? (
                  <button type="button" className="imp-text-button" onClick={retryDetach}>Retry detach</button>
                ) : null}
                <button type="button" className="imp-text-button" onClick={dismissShellMessage}>Dismiss</button>
              </div>
            ) : null}
            <StartupRecoveryBanner mode={mode} />
          </>
        }
      >
        <LegacyPathRedirect onUnknownPath={setShellMessage} />
        <div
          className={`imp-workspace${maximized ? " imp-workspace--maximized" : ""}${panelId === "research" ? " imp-workspace--research" : ""}`}
          id="imp-main-content"
          tabIndex={-1}
        >
          <section className="imp-screener-surface" aria-label="Main Screener" data-testid="main-screener-surface">
            <ShellLocationMarker />
            <CapabilityErrorBoundary label="Main Screener" resetKey="screener">
              <LazyBoundary label="Loading Screener…">
                <ScreenerEntry
                  shellHandlesConnection
                  mode={mode}
                  surface={primarySurface}
                  paperActionsPermitted={operatorPaperSubmitPermitted}
                  onWhy={openExplain}
                  onExplain={openExplain}
                  onInspect={openInspect}
                  onOpenWorkspace={openAttentionWorkspace}
                  onAttentionRetry={() => void client.invalidateQueries({ queryKey: queryKeys.attention })}
                />
              </LazyBoundary>
            </CapabilityErrorBoundary>
          </section>
          {panelId && capabilityBody ? (
            <Suspense
              fallback={
                <aside className="imp-capability-dock" aria-label={`${dockTitle} panel`}>
                  <p className="imp-empty-state" role="status">Loading {dockTitle}…</p>
                </aside>
              }
            >
              <CapabilityDock
                id={panelId}
                title={dockTitle}
                subtitle={dockSubtitleFor(panelId)}
                instrument={dockInstrument}
                pinned={Boolean(pin)}
                onPin={panelId === "workspace" && dockInstrument ? () => {
                  platform.setPin("workspace", pin ? null : dockInstrument);
                } : undefined}
                preferredWidth={shellState.dockWidth}
                onWidth={(width) => setShellState((state) => ({ ...state, dockWidth: width }))}
                maximized={maximized}
                onMaximize={() => setMaximizedPanel((current) => current === panelId ? null : panelId)}
                onClose={closePanel}
                onDetach={detachPanel}
                source={asOf?.data_mode}
                timestamp={asOf?.as_of_time}
                dataMode={asOf?.data_mode}
                failed={contextState === "error"}
                controlled={Boolean(contextQuery.data?.controlled_projection)}
              >
                {panelId === "research" ? (
                  <div className="imp-research-capability">
                    <ResearchLabNav />
                    {capabilityBody}
                  </div>
                ) : capabilityBody}
              </CapabilityDock>
            </Suspense>
          ) : null}
        </div>
        {detachedSpecs.length ? (
          <aside className="imp-detached-stubs" aria-label="Detached windows">
            {detachedSpecs.map((spec) => (
              <div className="imp-detached-stub" key={spec.id}>
                <span>{spec.label} is open in another window</span>
                <button type="button" className="imp-text-button" onClick={() => focusDetachedWindow(spec.id)}>Focus</button>
                <button type="button" className="imp-text-button" onClick={() => reattachPanel(spec)}>Reattach</button>
              </div>
            ))}
          </aside>
        ) : null}
        <div className="imp-shell-footer">
          {!assistantOpen ? (
            <button ref={assistantToggleRef} type="button" className="assistant-toggle"
              onClick={() => setAssistantOpen(true)} title="Toggle research assistant (A)">Assistant</button>
          ) : null}
        </div>
        {assistantOpen ? (
          <div className="imp-assistant-layer">
            <LazyBoundary label="Loading assistant…">
              <CapabilityFrame
                id="assistant"
                title="Assistant"
                onClose={() => setAssistantOpen(false)}
                failed={contextState === "error"}
                source={asOf?.data_mode}
                timestamp={asOf?.as_of_time}
                dataMode={asOf?.data_mode}
              >
                <LazyBoundary label="Loading assistant…">
                  <AssistantSidecar
                    open
                    status={assistantStatusQuery.data}
                    messages={assistantMessagesQuery.data?.messages ?? []}
                    loading={assistantBusy || (Boolean(conversationId) && assistantMessagesQuery.isLoading)}
                    conversationId={conversationId}
                    selectionRef={selectionRef}
                    messagesError={Boolean(conversationId) && Boolean(assistantMessagesQuery.isError)}
                    onRetryMessages={() => void assistantMessagesQuery.refetch?.()}
                    submitError={assistantError}
                    embedded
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
          </div>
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
        {utility ? (
          <Suspense fallback={<p role="status">Loading {utility}…</p>}>
            <UtilityDrawer
              open={utility}
              title={utility === "settings" ? "Settings" : "Diagnostics"}
              subtitle={utility === "settings"
                ? "Providers, preferences, and saved-screen behavior from the existing configuration contract."
                : "Service health, provider connectivity, and data freshness from the existing monitoring routes."}
              onClose={closeUtility}
            >
              <Suspense fallback={<p role="status">Loading {utility}…</p>}>
                {utility === "settings" ? <OperatorSettingsPage mode={mode} embedded /> : <ProviderHealthPanel embedded />}
              </Suspense>
              {utility === "settings" ? (
                <div className="imp-utility-footer">
                  <p>Stopping the platform does not change its trading policy or account state.</p>
                  <Suspense fallback={null}>
                    <ExitPlatformButton className="imp-shell-button" />
                  </Suspense>
                </div>
              ) : null}
            </UtilityDrawer>
          </Suspense>
        ) : null}
      </ImpProductChrome>
    </LazyBoundary>
  );
}

function ProductEntry() {
  const [uiMode, setUiMode] = useState<Mode>(() => loadUiMode());
  const readiness = useShellReadiness();
  const contextQuery = useContextQuery();
  const changeMode = (mode: Mode) => {
    setUiMode(mode);
    saveUiMode(mode);
  };
  // The chip follows the reported backend session. A browser-local selection (typically an old `Demo`) is
  // adopted over once the session implies another mode, and again whenever the session itself changes; a
  // deliberate switch after that still holds until the backend session moves.
  const backendMode = modeForContext(contextQuery.data?.as_of_context);
  const appliedBackendMode = useRef<Mode | null>(null);
  const effectiveMode = backendMode && appliedBackendMode.current !== backendMode ? backendMode : uiMode;
  useEffect(() => {
    if (!backendMode || appliedBackendMode.current === backendMode) return;
    appliedBackendMode.current = backendMode;
    setUiMode(backendMode);
    saveUiMode(backendMode);
  }, [backendMode]);
  return (
    <PlatformStateProvider>
      <div
        className="platform-shell-root platform-atmosphere"
        data-testid="platform-shell"
        data-platform-shell="open"
        data-ui-mode={effectiveMode}
        data-readiness={readiness.state}
        data-shell-epoch="1"
      >
        <WorkstationShell mode={effectiveMode} onUiMode={changeMode} readiness={readiness} />
      </div>
    </PlatformStateProvider>
  );
}

function AppEntry() {
  const spec = parseDetachedSpec(typeof window === "undefined" ? "" : window.location.search);
  if (spec) {
    return (
      <Suspense fallback={<p role="status">Loading detached IMP window…</p>}>
        <DetachedWindow spec={spec} />
      </Suspense>
    );
  }
  return <ProductEntry />;
}

export default function App() {
  return (
    <AuthProvider>
      <OperatorLoginGate>
        <QueryClientProvider client={queryClient}>
          <BrowserRouter>
            <AppEntry />
          </BrowserRouter>
        </QueryClientProvider>
      </OperatorLoginGate>
    </AuthProvider>
  );
}
