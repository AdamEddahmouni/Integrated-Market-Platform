import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { loadShellLayout, saveShellLayout, type ShellGeometry, type ShellLayoutV1, type ShellPanelRecord } from "./shellLayout";
import { currentInstrumentId, publishInstrument, subscribeInstrument } from "./windowBridge";

const DEFAULT_GEOMETRY: ShellGeometry = { width: 560, height: 420, x: 24, y: 24, maximized: false };

export function instrumentForPanel(pin: string | null, selection: string | null, cleared: boolean): string | null {
  if (pin) return pin;
  if (cleared) return null;
  return selection;
}

type PlatformState = {
  instrumentId: string | null;
  cleared: boolean;
  setInstrumentId: (id: string | null) => void;
  pinFor: (panelId: string) => string | null;
  setPin: (panelId: string, instrumentId: string | null) => void;
  instrumentFor: (panelId: string) => string | null;
  geometryFor: (panelId: string) => ShellGeometry;
  rememberPanel: (panelId: string, geometry?: Partial<ShellGeometry>) => void;
  layout: ShellLayoutV1;
};

const PlatformStateContext = createContext<PlatformState | null>(null);

function upsert(layout: ShellLayoutV1, panelId: string, patch: Partial<ShellPanelRecord>): ShellLayoutV1 {
  const existing = layout.panels.find((panel) => panel.id === panelId);
  if (existing && patch.geometry === undefined && patch.pin === undefined) return layout;
  const next: ShellPanelRecord = {
    id: panelId,
    order: existing?.order ?? layout.panels.length,
    geometry: { ...DEFAULT_GEOMETRY, ...existing?.geometry, ...patch.geometry },
    pin: patch.pin === undefined ? existing?.pin ?? null : patch.pin,
  };
  const panels = existing
    ? layout.panels.map((panel) => panel.id === panelId ? next : panel)
    : [...layout.panels, next];
  return { version: 1, panels };
}

export function PlatformStateProvider({ children }: { children: ReactNode }) {
  const [layout, setLayout] = useState<ShellLayoutV1>(() => loadShellLayout());
  const [instrumentId, setInstrument] = useState<string | null>(() => currentInstrumentId());
  const [cleared, setCleared] = useState(false);

  const commit = useCallback((next: ShellLayoutV1 | ((current: ShellLayoutV1) => ShellLayoutV1)) => {
    setLayout((current) => {
      const resolved = typeof next === "function" ? next(current) : next;
      if (resolved === current) return current;
      saveShellLayout(resolved);
      return resolved;
    });
  }, []);

  const setInstrumentId = useCallback((id: string | null) => {
    setInstrument((current) => {
      if (current != null && id == null) setCleared(true);
      else if (id != null) setCleared(false);
      return id;
    });
    // Detached windows follow the shared selection. Layout and pins stay local.
    publishInstrument(id);
  }, []);

  // A selection made in another IMP window reaches this one without granting
  // any authority; it only changes which instrument eligible panels display.
  useEffect(() => subscribeInstrument((id) => {
    setInstrument(id);
    if (id != null) setCleared(false);
  }), []);

  const value = useMemo<PlatformState>(() => ({
    instrumentId,
    cleared,
    setInstrumentId,
    pinFor: (panelId) => layout.panels.find((panel) => panel.id === panelId)?.pin ?? null,
    setPin: (panelId, pin) => commit((current) => upsert(current, panelId, { pin })),
    instrumentFor: (panelId) => instrumentForPanel(
      layout.panels.find((panel) => panel.id === panelId)?.pin ?? null,
      instrumentId,
      cleared,
    ),
    geometryFor: (panelId) => layout.panels.find((panel) => panel.id === panelId)?.geometry ?? DEFAULT_GEOMETRY,
    rememberPanel: (panelId, geometry) => commit((current) => {
      const existing = current.panels.find((panel) => panel.id === panelId);
      if (existing && !geometry) return current;
      const frame: ShellGeometry = { ...DEFAULT_GEOMETRY, ...existing?.geometry, ...geometry };
      return upsert(current, panelId, { geometry: frame });
    }),
    layout,
  }), [cleared, commit, instrumentId, layout, setInstrumentId]);

  return <PlatformStateContext.Provider value={value}>{children}</PlatformStateContext.Provider>;
}

export function usePlatformState(): PlatformState {
  const value = useContext(PlatformStateContext);
  if (!value) throw new Error("usePlatformState must be used within PlatformStateProvider");
  return value;
}

export function usePublishScreenerInstrument(): (id: string | null) => void {
  const value = useContext(PlatformStateContext);
  return value?.setInstrumentId ?? (() => undefined);
}
