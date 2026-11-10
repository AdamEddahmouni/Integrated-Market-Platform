/**
 * Browser-local presentation state for the unified shell (Lane A v1.4).
 *
 * This is deliberately separate from `/screener/config` version 1: it never
 * carries specialist panel ids, instrument pins for specialist panels, quotes,
 * execution authority, or order state. A corrupt record restores the defaults.
 */

export const SHELL_CAPABILITIES_KEY = "imp.platform.shell.capabilities.v2";
export const SHELL_WINDOWS_KEY = "imp.platform.shell.windows.v2";
export const SHELL_UI_MODE_KEY = "imp.platform.ui.mode.v1";

export const DOCK_WIDTH_DEFAULT = 560;
export const DOCK_WIDTH_MIN = 380;
export const DOCK_WIDTH_MAX = 960;
export const SCREENER_MIN_WIDTH = 420;
const DOCK_WIDTH_INTERMEDIATE_MIN = 340;

export type ResearchView = "research" | "lab";

export type ShellCapabilities = {
  version: 2;
  dockWidth: number | null;
  maximized: boolean;
  researchView: ResearchView;
  researchPath?: string;
};

export const DEFAULT_SHELL_CAPABILITIES: ShellCapabilities = {
  version: 2,
  dockWidth: null,
  maximized: false,
  researchView: "research",
};

export type ShellPanelId =
  | "portfolio"
  | "evaluation"
  | "research"
  | "workspace"
  | "radar"
  | "live-canary"
  | "assistant-history";

export type DetachedKind = "portfolio" | "research" | "lab" | "workspace" | "radar" | "live-canary";

/** A detached window's safe identity and starting context. No authority, tokens, or commands. */
export type DetachedWindowSpec = {
  id: string;
  kind: DetachedKind;
  path: string;
  instrument: string | null;
  pinned: boolean;
  label: string;
};

const DETACHED_KINDS: readonly DetachedKind[] = ["portfolio", "research", "lab", "workspace", "radar", "live-canary"];
const MAX_DETACHED = 8;

export function isDetachedKind(value: unknown): value is DetachedKind {
  return typeof value === "string" && (DETACHED_KINDS as readonly string[]).includes(value);
}

function finite(value: unknown, fallback: number): number {
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}

export function clampDockWidth(width: number | null, viewport: number): number {
  const viewportWidth = finite(viewport, 1440);
  const intermediate = viewportWidth >= 1025 && viewportWidth <= 1180;
  const minimum = intermediate ? DOCK_WIDTH_INTERMEDIATE_MIN : DOCK_WIDTH_MIN;
  // Reserve 640px for the Screener, plus workspace padding and the gap.
  const available = viewportWidth - (intermediate ? 676 : SCREENER_MIN_WIDTH);
  const automatic = Math.max(DOCK_WIDTH_DEFAULT, Math.min(820, viewportWidth * 0.38));
  const preferred = width === null ? automatic : finite(width, DOCK_WIDTH_DEFAULT);
  return Math.round(Math.max(minimum, Math.min(DOCK_WIDTH_MAX, available, preferred)));
}

export function parseShellCapabilities(raw: string | null): ShellCapabilities {
  if (!raw) return { ...DEFAULT_SHELL_CAPABILITIES };
  try {
    const parsed = JSON.parse(raw) as unknown;
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return { ...DEFAULT_SHELL_CAPABILITIES };
    const record = parsed as Record<string, unknown>;
    if (record.version !== 2) return { ...DEFAULT_SHELL_CAPABILITIES };
    return {
      version: 2,
      dockWidth: typeof record.dockWidth === "number" && Number.isFinite(record.dockWidth)
        ? Math.round(record.dockWidth < DOCK_WIDTH_INTERMEDIATE_MIN ? DOCK_WIDTH_MIN : Math.min(DOCK_WIDTH_MAX, record.dockWidth))
        : null,
      maximized: record.maximized === true,
      researchView: record.researchView === "lab" ? "lab" : "research",
      ...(typeof record.researchPath === "string" && isResearchSectionPath(record.researchPath)
        ? { researchPath: record.researchPath } : {}),
    };
  } catch {
    return { ...DEFAULT_SHELL_CAPABILITIES };
  }
}

export function loadShellCapabilities(
  storage: Pick<Storage, "getItem"> | null = globalThis.localStorage,
): ShellCapabilities {
  try {
    return parseShellCapabilities(storage?.getItem(SHELL_CAPABILITIES_KEY) ?? null);
  } catch {
    return { ...DEFAULT_SHELL_CAPABILITIES };
  }
}

export function saveShellCapabilities(
  state: ShellCapabilities,
  storage: Pick<Storage, "setItem"> | null = globalThis.localStorage,
): void {
  try {
    storage?.setItem(SHELL_CAPABILITIES_KEY, JSON.stringify({
      version: 2,
      dockWidth: state.dockWidth,
      maximized: state.maximized,
      researchView: state.researchView,
      researchPath: state.researchPath,
    }));
  } catch {
    // Storage can be full or disabled; the open session keeps its arrangement.
  }
}

function internalPath(value: unknown, fallback: string): string {
  if (typeof value !== "string" || value.length > 300) return fallback;
  if (!value.startsWith("/") || value.startsWith("//") || value.includes("\\")) return fallback;
  return value;
}

function instrumentId(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const trimmed = value.trim();
  return /^[A-Za-z0-9][A-Za-z0-9._:-]{0,31}$/.test(trimmed) ? trimmed : null;
}

function windowId(value: unknown): string | null {
  if (typeof value !== "string") return null;
  return /^[A-Za-z0-9_-]{1,64}$/.test(value) ? value : null;
}

export function parseDetachedWindows(raw: string | null): DetachedWindowSpec[] {
  if (!raw) return [];
  try {
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    const seen = new Set<string>();
    const windows: DetachedWindowSpec[] = [];
    for (const entry of parsed) {
      if (!entry || typeof entry !== "object" || Array.isArray(entry)) continue;
      const record = entry as Record<string, unknown>;
      const id = windowId(record.id);
      if (!id || seen.has(id) || !isDetachedKind(record.kind)) continue;
      seen.add(id);
      const fallback = detachedFallbackPath(record.kind);
      windows.push({
        id,
        kind: record.kind,
        path: internalPath(record.path, fallback),
        instrument: instrumentId(record.instrument),
        pinned: record.pinned === true,
        label: typeof record.label === "string" && record.label.length <= 80 ? record.label : record.kind,
      });
      if (windows.length >= MAX_DETACHED) break;
    }
    return windows;
  } catch {
    return [];
  }
}

export function loadDetachedWindows(
  storage: Pick<Storage, "getItem"> | null = globalThis.localStorage,
): DetachedWindowSpec[] {
  try {
    return parseDetachedWindows(storage?.getItem(SHELL_WINDOWS_KEY) ?? null);
  } catch {
    return [];
  }
}

export function saveDetachedWindows(
  windows: readonly DetachedWindowSpec[],
  storage: Pick<Storage, "setItem"> | null = globalThis.localStorage,
): void {
  try {
    storage?.setItem(SHELL_WINDOWS_KEY, JSON.stringify(windows.slice(0, MAX_DETACHED)));
  } catch {
    // The window keeps running; only its restart hint is lost.
  }
}

export function panelForPath(pathname: string): ShellPanelId | null {
  const path = pathname.replace(/\/+$/, "") || "/";
  if (path === "/portfolio/evaluation") return "evaluation";
  if (path === "/portfolio") return "portfolio";
  if (path === "/research" || path.startsWith("/research/")) return "research";
  if (path === "/lab" || path.startsWith("/lab/")) return "research";
  if (path === "/workspace" || path.startsWith("/workspace/")) return "workspace";
  if (path === "/radar") return "radar";
  if (path === "/live-canary") return "live-canary";
  if (path === "/assistant/history") return "assistant-history";
  return null;
}

export function researchViewForPath(pathname: string): ResearchView {
  return pathname === "/lab" || pathname.startsWith("/lab/") ? "lab" : "research";
}

export function isResearchSectionPath(path: string): boolean {
  return /^\/(research(\/(evidence|validation|simulation))?|lab(\/(validation|simulation|chart-lab))?)$/.test(path);
}

export function detachedKindForPanel(panel: ShellPanelId): DetachedKind {
  if (panel === "evaluation") return "portfolio";
  if (panel === "research") return "research";
  if (panel === "live-canary") return "live-canary";
  if (panel === "assistant-history") return "research";
  return panel;
}

export function detachedFallbackPath(kind: DetachedKind): string {
  if (kind === "portfolio") return "/portfolio";
  if (kind === "workspace") return "/workspace";
  if (kind === "radar") return "/radar";
  if (kind === "live-canary") return "/live-canary";
  if (kind === "lab") return "/lab";
  return "/research";
}
