import type { PanelId, PanelLayout } from "../api/screener";

/** The version-1 specialist ids. Kept local so a partial `api/screener` test mock cannot blank the validator. */
export const SPECIALIST_PANEL_IDS = ["order_flow", "cvd", "level2", "charts", "futures", "options", "short_squeeze", "rates_curve", "news",
  "institutional", "congress_gov", "setup", "connectivity", "ai_screener"] as const;

/** Mirrors server `validate_panel_layout` (version 1, 32 KiB, scalar panel entries). */
export const MAX_DOCKVIEW_LAYOUT_BYTES = 32_768;
export const DOCK_HEIGHT_RANGE = { min: 140, max: 1200 } as const;
const PANEL_ID_SET = new Set<string>(SPECIALIST_PANEL_IDS);

/**
 * A real Dockview 8 `toJSON()` sample with one floated panel passes
 * `validatePanelLayout` (`dockviewFloatingFixture.test.ts`). Floating groups
 * may be posted. Popout groups are never persisted.
 */
export const PERSIST_FLOATING_GROUPS = true;

export class PanelLayoutRejected extends Error {
  constructor(readonly code: string) {
    super(code);
    this.name = "PanelLayoutRejected";
  }
}

function isScalar(value: unknown): boolean {
  return value === null || typeof value === "string" || typeof value === "number" || typeof value === "boolean";
}

export function layoutViews(node: unknown): string[] {
  if (Array.isArray(node)) return node.flatMap((item) => layoutViews(item));
  if (!node || typeof node !== "object") return [];
  const views: string[] = [];
  for (const [key, value] of Object.entries(node as Record<string, unknown>)) {
    if (key === "views") {
      if (!Array.isArray(value) || value.some((item) => typeof item !== "string")) {
        throw new PanelLayoutRejected("INVALID_DOCK_LAYOUT");
      }
      views.push(...value);
    } else {
      views.push(...layoutViews(value));
    }
  }
  return views;
}

/** Presentation JSON only. `popoutGroups` are always removed. Floating groups stay only when the fixture passed. */
export function sanitizeDockviewJson(
  json: Record<string, unknown> | null | undefined,
  options?: { keepFloating?: boolean },
): Record<string, unknown> | null {
  if (!json || !json.panels || typeof json.panels !== "object" || Array.isArray(json.panels)) return null;
  const panels = Object.fromEntries(Object.entries(json.panels as Record<string, unknown>).map(([id, entry]) => {
    const source = entry && typeof entry === "object" ? entry as Record<string, unknown> : {};
    const scalar = Object.fromEntries(Object.entries(source).filter(([key, value]) => key !== "params" && isScalar(value)));
    return [id, scalar];
  }));
  const rest = { ...json };
  delete rest.popoutGroups;
  const keepFloating = options?.keepFloating ?? PERSIST_FLOATING_GROUPS;
  if (!keepFloating) delete rest.floatingGroups;
  return { ...rest, panels };
}

/** Judges a real Dockview `toJSON()` sample with floating groups retained and popouts removed. */
export function judgeFloatingSample(sample: Record<string, unknown>): { passes: boolean; code: string | null } {
  const kept = sanitizeDockviewJson(sample, { keepFloating: true });
  if (!kept || !("floatingGroups" in kept) || !kept.panels || typeof kept.panels !== "object") {
    return { passes: false, code: "FLOATING_NOT_IN_SAMPLE" };
  }
  const ids = Object.keys(kept.panels as Record<string, unknown>);
  try {
    validatePanelLayout({
      version: 1,
      open_panels: ids,
      active_panel: ids[0] ?? null,
      dock_height: 300,
      dockview_layout: kept,
    });
    return { passes: true, code: null };
  } catch (error) {
    return { passes: false, code: error instanceof PanelLayoutRejected ? error.code : "THREW" };
  }
}

export function validatePanelLayout(raw: unknown): PanelLayout {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) throw new PanelLayoutRejected("INVALID_PANEL_LAYOUT");
  const record = raw as Record<string, unknown>;
  if (record.version !== 1) throw new PanelLayoutRejected("INVALID_PANEL_LAYOUT");
  const openPanels = record.open_panels;
  const active = record.active_panel;
  const height = record.dock_height;
  let layout = record.dockview_layout;
  if (!Array.isArray(openPanels) || new Set(openPanels).size !== openPanels.length || openPanels.some((panel) => typeof panel !== "string" || !PANEL_ID_SET.has(panel))) {
    throw new PanelLayoutRejected("INVALID_PANEL_IDS");
  }
  if (active !== null && (typeof active !== "string" || !openPanels.includes(active))) {
    throw new PanelLayoutRejected("INVALID_ACTIVE_PANEL");
  }
  if (typeof height !== "number" || !Number.isInteger(height) || height < DOCK_HEIGHT_RANGE.min || height > DOCK_HEIGHT_RANGE.max) {
    throw new PanelLayoutRejected("INVALID_DOCK_HEIGHT");
  }
  if (layout !== null && layout !== undefined) {
    if (!layout || typeof layout !== "object" || Array.isArray(layout)) throw new PanelLayoutRejected("INVALID_DOCK_LAYOUT");
    const dock = layout as Record<string, unknown>;
    if (!dock.grid || typeof dock.grid !== "object" || Array.isArray(dock.grid)) throw new PanelLayoutRejected("INVALID_DOCK_LAYOUT");
    if (!dock.panels || typeof dock.panels !== "object" || Array.isArray(dock.panels)) throw new PanelLayoutRejected("INVALID_DOCK_LAYOUT");
    if (JSON.stringify(dock).length > MAX_DOCKVIEW_LAYOUT_BYTES) throw new PanelLayoutRejected("DOCK_LAYOUT_TOO_LARGE");
    const panels = dock.panels as Record<string, unknown>;
    const openSet = new Set(openPanels);
    const panelKeys = Object.keys(panels);
    if (panelKeys.length !== openSet.size || panelKeys.some((id) => !openSet.has(id)) || [...openSet].some((id) => !panelKeys.includes(id))) {
      throw new PanelLayoutRejected("DOCK_LAYOUT_PANEL_MISMATCH");
    }
    for (const [panelId, entry] of Object.entries(panels)) {
      if (!entry || typeof entry !== "object" || Array.isArray(entry)) throw new PanelLayoutRejected("INVALID_DOCK_PANEL");
      const fields = entry as Record<string, unknown>;
      if ("params" in fields || fields.id !== panelId || fields.contentComponent !== panelId || Object.values(fields).some((value) => !isScalar(value))) {
        throw new PanelLayoutRejected("INVALID_DOCK_PANEL");
      }
    }
    if (!layoutViews(dock.grid).every((id) => openSet.has(id))) throw new PanelLayoutRejected("DOCK_LAYOUT_PANEL_MISMATCH");
    if (openPanels.length === 0) layout = null;
  } else {
    layout = null;
  }
  return {
    version: 1,
    open_panels: openPanels as PanelId[],
    active_panel: (active ?? null) as PanelId | null,
    dock_height: height,
    dockview_layout: (layout ?? null) as PanelLayout["dockview_layout"],
  };
}

/** Restore never opens a browser popout. Floating groups restore only after the fixture passed. */
export function presentationForRestore(saved: unknown): Record<string, unknown> | null {
  if (!saved || typeof saved !== "object" || Array.isArray(saved)) return null;
  const copy = { ...(saved as Record<string, unknown>) };
  delete copy.popoutGroups;
  if (!PERSIST_FLOATING_GROUPS) delete copy.floatingGroups;
  return copy;
}

/** Returns a postable layout, or null when the server rules would reject it. Never throws. */
export function layoutForPost(raw: unknown): PanelLayout | null {
  try {
    const candidate = raw && typeof raw === "object" ? { ...(raw as Record<string, unknown>) } : null;
    if (!candidate) return null;
    if (candidate.dockview_layout && typeof candidate.dockview_layout === "object") {
      candidate.dockview_layout = sanitizeDockviewJson(candidate.dockview_layout as Record<string, unknown>);
    }
    return validatePanelLayout(candidate);
  } catch {
    return null;
  }
}
