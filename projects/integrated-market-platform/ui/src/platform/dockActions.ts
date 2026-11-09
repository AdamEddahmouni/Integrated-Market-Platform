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

export function floatPanel<T>(api: { addFloatingGroup: (panel: T) => void } | null | undefined, panel: T | undefined): void {
  if (!api || panel == null) return;
  api.addFloatingGroup(panel);
}

export function resizePanel(group: { api: { width: number; setSize: (size: { width: number }) => void } } | undefined, delta: number): void {
  if (!group) return;
  group.api.setSize({ width: Math.max(160, group.api.width + delta) });
}
