export const SHELL_LAYOUT_KEY = "imp.platform.shell.layout.v1";

export type ShellGeometry = {
  width: number;
  height: number;
  x: number;
  y: number;
  maximized: boolean;
};

export type ShellPanelRecord = {
  id: string;
  order: number;
  geometry: ShellGeometry;
  pin: string | null;
};

export type ShellLayoutV1 = {
  version: 1;
  panels: ShellPanelRecord[];
};

export const EMPTY_SHELL_LAYOUT: ShellLayoutV1 = { version: 1, panels: [] };

function geometry(value: unknown): ShellGeometry | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const record = value as Record<string, unknown>;
  const numbers = ["width", "height", "x", "y"] as const;
  if (numbers.some((key) => typeof record[key] !== "number" || !Number.isFinite(record[key] as number))) return null;
  if (typeof record.maximized !== "boolean") return null;
  return {
    width: record.width as number,
    height: record.height as number,
    x: record.x as number,
    y: record.y as number,
    maximized: record.maximized,
  };
}

/** Corrupt JSON, an unknown version, or a failed parse restores the empty layout. Quotes are never stored. */
export function parseShellLayout(raw: string | null): ShellLayoutV1 {
  if (!raw) return EMPTY_SHELL_LAYOUT;
  try {
    const parsed = JSON.parse(raw) as unknown;
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return EMPTY_SHELL_LAYOUT;
    const record = parsed as Record<string, unknown>;
    if (record.version !== 1 || !Array.isArray(record.panels)) return EMPTY_SHELL_LAYOUT;
    const panels: ShellPanelRecord[] = [];
    for (const entry of record.panels) {
      if (!entry || typeof entry !== "object" || Array.isArray(entry)) continue;
      const panel = entry as Record<string, unknown>;
      const frame = geometry(panel.geometry);
      if (typeof panel.id !== "string" || panel.id.length === 0 || typeof panel.order !== "number" || !frame) continue;
      if (panel.pin !== null && panel.pin !== undefined && typeof panel.pin !== "string") continue;
      panels.push({ id: panel.id, order: panel.order, geometry: frame, pin: typeof panel.pin === "string" ? panel.pin : null });
    }
    return { version: 1, panels };
  } catch {
    return EMPTY_SHELL_LAYOUT;
  }
}

export function loadShellLayout(storage: Pick<Storage, "getItem"> | null = globalThis.localStorage): ShellLayoutV1 {
  try {
    return parseShellLayout(storage?.getItem(SHELL_LAYOUT_KEY) ?? null);
  } catch {
    return EMPTY_SHELL_LAYOUT;
  }
}

export function saveShellLayout(layout: ShellLayoutV1, storage: Pick<Storage, "setItem"> | null = globalThis.localStorage): void {
  const document: ShellLayoutV1 = {
    version: 1,
    panels: layout.panels.map((panel) => ({
      id: panel.id,
      order: panel.order,
      geometry: panel.geometry,
      pin: panel.pin,
    })),
  };
  storage?.setItem(SHELL_LAYOUT_KEY, JSON.stringify(document));
}
