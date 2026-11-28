export type DockPanelApi = {
  isMaximized: () => boolean;
  maximize: () => void;
  exitMaximized: () => void;
};

export function toggleMaximize(panel: { api: DockPanelApi } | undefined): "missing" | "maximized" | "restored" {
  if (!panel) return "missing";
  if (panel.api.isMaximized()) {
    panel.api.exitMaximized();
    return "restored";
  }
  panel.api.maximize();
  return "maximized";
}

export type FloatingBox = { x?: number; y?: number; width?: number; height?: number };

/** Dockview floats are positioned relative to its host, while the recording
 * viewport is absolute. Reserve enough room that the whole box stays visible. */
export function floatingBoxFor(
  host: { clientWidth: number; getBoundingClientRect: () => { top: number } } | null | undefined,
  viewportHeight: number,
): FloatingBox {
  const top = Math.max(0, host?.getBoundingClientRect().top ?? 0);
  return {
    x: 16,
    y: 8,
    width: Math.max(360, Math.min(960, (host?.clientWidth ?? 1200) - 32)),
    height: Math.max(240, Math.min(560, viewportHeight - top - 32)),
  };
}

export function floatPanel<T>(
  api: { addFloatingGroup: (panel: T, options?: FloatingBox) => void } | null | undefined,
  panel: T | undefined,
  box?: FloatingBox,
): void {
  if (!api || panel == null) return;
  if (box) api.addFloatingGroup(panel, box);
  else api.addFloatingGroup(panel);
}

export function resizePanel(group: { api: { width: number; setSize: (size: { width: number }) => void } } | undefined, delta: number): void {
  if (!group) return;
  group.api.setSize({ width: Math.max(160, group.api.width + delta) });
}
