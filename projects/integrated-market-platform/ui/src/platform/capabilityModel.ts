/** Query keys that legacy URLs must keep on first load and refresh. */
export const PRESERVED_QUERY_KEYS = ["desk", "q", "work", "attention", "opportunity", "claim", "panel"] as const;
export type PreservedQueryKey = (typeof PRESERVED_QUERY_KEYS)[number];

export type CapabilityId =
  | "command"
  | "radar"
  | "workspace"
  | "squeeze"
  | "order-flow"
  | "order-book"
  | "futures"
  | "catalyst"
  | "fund-etf"
  | "options"
  | "large-transactions"
  | "disclosure"
  | "institutional-flow"
  | "portfolio"
  | "evaluation"
  | "research"
  | "lab"
  | "control"
  | "settings"
  | "diagnostics"
  | "assistant-history"
  | "live-canary";

const LANE_IDS: Record<string, CapabilityId> = {
  squeeze: "squeeze",
  "order-flow": "order-flow",
  "order-book": "order-book",
  futures: "futures",
  catalyst: "catalyst",
  "fund-etf": "fund-etf",
  options: "options",
  "large-transactions": "large-transactions",
  disclosure: "disclosure",
  "institutional-flow": "institutional-flow",
};

export type CapabilityDescription = {
  id: CapabilityId | null;
  title: string;
  instrumentId: string | null;
  query: Partial<Record<PreservedQueryKey, string>>;
};

export function preservedQuery(params: URLSearchParams): URLSearchParams {
  const next = new URLSearchParams();
  for (const key of PRESERVED_QUERY_KEYS) {
    const value = params.get(key);
    if (value) next.append(key, value);
  }
  return next;
}

/** Legacy redirects keep recognized keys and the historical `q` encoding. */
export function redirectLocation(base: string, params: URLSearchParams, hash = ""): string {
  const next = preservedQuery(params);
  const keys = [...next.keys()];
  if (keys.length === 1 && keys[0] === "q") return `${base}?q=${encodeURIComponent(next.get("q")!)}${hash}`;
  const query = [...next.entries()].map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(value)}`).join("&");
  return `${base}${query ? `?${query}` : ""}${hash}`;
}

function queryOf(search: string): Partial<Record<PreservedQueryKey, string>> {
  const params = new URLSearchParams(search.startsWith("?") ? search.slice(1) : search);
  const query: Partial<Record<PreservedQueryKey, string>> = {};
  for (const key of PRESERVED_QUERY_KEYS) {
    const value = params.get(key);
    if (value) query[key] = value;
  }
  return query;
}

export function describeCapability(pathname: string, search: string): CapabilityDescription {
  const path = pathname.replace(/\/+$/, "") || "/";
  const query = queryOf(search);
  const workspace = path.match(/^\/workspace\/([^/]+)(?:\/([^/]+))?$/);
  if (workspace) {
    const instrumentId = decodeURIComponent(workspace[1]);
    const lane = workspace[2];
    if (!lane) return { id: "workspace", title: "Workspace", instrumentId, query };
    return { id: LANE_IDS[lane] ?? null, title: lane, instrumentId, query };
  }
  if (path === "/" || (path === "/screener" && query.desk)) {
    return { id: "command", title: "Command", instrumentId: null, query };
  }
  if (path === "/screener") return { id: null, title: "Screener", instrumentId: null, query };
  if (path === "/radar" || path === "/discover") return { id: "radar", title: "Radar", instrumentId: null, query };
  if (path === "/workspace") return { id: "workspace", title: "Workspace", instrumentId: null, query };
  if (path === "/portfolio/evaluation") return { id: "evaluation", title: "Evaluation", instrumentId: null, query };
  if (path === "/portfolio") return { id: "portfolio", title: "Portfolio", instrumentId: null, query };
  if (path === "/research" || path.startsWith("/research/")) return { id: "research", title: "Research", instrumentId: null, query };
  if (path === "/lab" || path.startsWith("/lab/")) return { id: "lab", title: "Lab", instrumentId: null, query };
  if (path === "/control") return { id: "control", title: "Control", instrumentId: null, query };
  if (path === "/settings") return { id: "settings", title: "Settings", instrumentId: null, query };
  if (path === "/diagnostics/provider") return { id: "diagnostics", title: "Diagnostics", instrumentId: null, query };
  if (path === "/assistant/history") return { id: "assistant-history", title: "Assistant history", instrumentId: null, query };
  if (path === "/live-canary") return { id: "live-canary", title: "Live Canary", instrumentId: null, query };
  return { id: null, title: "Screener", instrumentId: null, query };
}

/**
 * Route dependencies recorded before the existing screens were hosted in the shell.
 * Adapters keep these inputs on the real router location. Lane modules are not rewritten.
 */
export const CAPABILITY_INVENTORY = [
  { id: "command", component: "CommandRoute / ModeNowRoute", params: [], search: ["desk"], props: ["mode", "paperActionsPermitted", "attention", "explain", "inspect", "scrub"] },
  { id: "radar", component: "ModeRadarRoute / RadarOpportunitiesPanel", params: [], search: ["q"], props: ["mode", "paperActionsPermitted", "onExplain", "onInspect", "onOpenWorkspace"] },
  { id: "workspace", component: "WorkspaceRoute", params: ["symbol"], search: ["work", "attention", "opportunity"], props: ["mode", "paperActionsPermitted", "cursorIndex", "onScrub", "onExplain", "onInspect"] },
  { id: "squeeze", component: "ModeSqueezeWorkspaceRoute", params: ["symbol"], search: ["work", "attention", "opportunity"], props: ["mode", "onExplain", "onInspect", "onOpenHistory"] },
  { id: "order-flow", component: "ModeOrderFlowWorkspaceRoute", params: ["symbol"], search: ["work", "attention", "opportunity"], props: ["mode", "onExplain", "onInspect"] },
  { id: "order-book", component: "ModeOrderBookWorkspaceRoute", params: ["symbol"], search: ["work", "attention", "opportunity"], props: ["mode", "onExplain", "onInspect"] },
  { id: "futures", component: "ModeFuturesWorkspaceRoute", params: ["symbol"], search: ["work", "attention", "opportunity"], props: ["mode", "onExplain", "onInspect"] },
  { id: "catalyst", component: "ModeCatalystWorkspaceRoute", params: ["symbol"], search: ["work", "attention", "opportunity"], props: ["mode", "onExplain", "onInspect"] },
  { id: "fund-etf", component: "ModeFundEtfWorkspaceRoute", params: ["symbol"], search: ["work", "attention", "opportunity"], props: ["mode", "onExplain", "onInspect"] },
  { id: "options", component: "ModeOptionsWorkspaceRoute", params: ["symbol"], search: ["work", "attention", "opportunity"], props: ["mode", "onExplain", "onInspect"] },
  { id: "large-transactions", component: "ModeLargeTransactionsWorkspaceRoute", params: ["symbol"], search: ["work", "attention", "opportunity"], props: ["mode", "onExplain", "onInspect"] },
  { id: "disclosure", component: "ModeDisclosureWorkspaceRoute", params: ["symbol"], search: ["work", "attention", "opportunity"], props: ["mode", "onExplain", "onInspect"] },
  { id: "institutional-flow", component: "ModeInstitutionalFlowWorkspaceRoute", params: ["symbol"], search: ["work", "attention", "opportunity"], props: ["mode", "onExplain", "onInspect"] },
  { id: "portfolio", component: "ModePortfolioRoute", params: [], search: [], props: ["mode", "paperActionsPermitted"] },
  { id: "evaluation", component: "EvaluationPage", params: [], search: [], props: ["mode"] },
  { id: "research", component: "ModeResearchRoute", params: [], search: ["claim", "panel"], props: ["mode"] },
  { id: "lab", component: "ModeLabRoute", params: [], search: [], props: ["mode"] },
  { id: "control", component: "OperatorControlCenterPage", params: [], search: [], props: ["mode"] },
  { id: "settings", component: "OperatorSettingsPage", params: [], search: [], props: ["mode"] },
  { id: "diagnostics", component: "ProviderHealthPanel", params: [], search: [], props: [] },
  { id: "assistant-history", component: "AssistantHistoryPage", params: [], search: [], props: [] },
  { id: "live-canary", component: "LiveCanaryControlPlanePage", params: [], search: [], props: ["mode"] },
] as const;
