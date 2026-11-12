/**
 * Cross-window presentation bridge for detached IMP capability windows.
 *
 * Windows share a selected instrument and a "reattach/closed" notice. They do
 * not share or restore authentication, execution authority, order state, or
 * controller processes. Browser popup policy is respected: callers handle a
 * null window by keeping the docked panel visible.
 */

import {
  detachedFallbackPath,
  isDetachedKind,
  loadDetachedWindows,
  saveDetachedWindows,
  SHELL_UI_MODE_KEY,
  SHELL_WINDOWS_KEY,
  type DetachedKind,
  type DetachedWindowSpec,
} from "./shellCapabilities";

export const WINDOW_QUERY_KEY = "impWindow";
export const WINDOW_ID_QUERY_KEY = "impWindowId";
export const INSTRUMENT_CHANNEL = "imp.platform.instrument.v2";
export const UI_MODE_CHANNEL = "imp.platform.ui-mode.v1";
export const WINDOW_CHANNEL = "imp.platform.windows.v2";
export const INSTRUMENT_STORAGE_KEY = "imp.platform.instrument.v2";
export const SHELL_CLOSING_KEY = "imp.platform.shell.closing.v1";
const DETACHED_EVENT = "imp:detached-windows-changed";

const INSTRUMENT_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,31}$/;

function channel(name: string): BroadcastChannel | null {
  try {
    return typeof BroadcastChannel === "function" ? new BroadcastChannel(name) : null;
  } catch {
    return null;
  }
}

function safeInternalPath(value: string | null, kind: DetachedKind): string {
  const fallback = detachedFallbackPath(kind);
  if (!value || value.length > 300) return fallback;
  if (!value.startsWith("/") || value.startsWith("//") || value.includes("\\")) return fallback;
  return value;
}

function safeInstrument(value: string | null): string | null {
  if (!value) return null;
  const trimmed = value.trim();
  return INSTRUMENT_PATTERN.test(trimmed) ? trimmed : null;
}

function safeId(value: string | null): string | null {
  return value && /^[A-Za-z0-9_-]{1,64}$/.test(value) ? value : null;
}

export function createDetachedSpec(input: {
  kind: DetachedKind;
  path: string;
  instrument?: string | null;
  pinned?: boolean;
  label: string;
  id?: string;
}): DetachedWindowSpec {
  const id = safeId(input.id ?? null) ?? (
    typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
      ? crypto.randomUUID()
      : `w${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`
  );
  return {
    id,
    kind: input.kind,
    path: safeInternalPath(input.path, input.kind),
    instrument: safeInstrument(input.instrument ?? null),
    pinned: input.pinned === true,
    label: input.label.slice(0, 80),
  };
}

export function detachedWindowUrl(spec: DetachedWindowSpec): string {
  const params = new URLSearchParams();
  params.set(WINDOW_QUERY_KEY, spec.kind);
  params.set(WINDOW_ID_QUERY_KEY, spec.id);
  params.set("impWindowPath", spec.path);
  params.set("impWindowLabel", spec.label);
  if (spec.instrument) params.set("impSymbol", spec.instrument);
  if (spec.pinned) params.set("impPinned", "1");
  return `${window.location.origin}/?${params.toString()}`;
}

export function parseDetachedSpec(search: string): DetachedWindowSpec | null {
  const raw = search.startsWith("?") ? search.slice(1) : search;
  if (!raw) return null;
  const params = new URLSearchParams(raw);
  const kind = params.get(WINDOW_QUERY_KEY);
  if (!isDetachedKind(kind)) return null;
  const id = safeId(params.get(WINDOW_ID_QUERY_KEY));
  if (!id) return null;
  const label = (params.get("impWindowLabel") ?? kind).slice(0, 80);
  return {
    id,
    kind,
    path: safeInternalPath(params.get("impWindowPath"), kind),
    instrument: safeInstrument(params.get("impSymbol")),
    pinned: params.get("impPinned") === "1",
    label,
  };
}

const openWindows = new Map<string, Window>();

function emitDetachedChanged(): void {
  try {
    window.dispatchEvent(new CustomEvent(DETACHED_EVENT, { detail: loadDetachedWindows().length }));
  } catch {
    // A non-browser test host has no event target; state is still in storage.
  }
}

/**
 * Saved windows that this presentation window is not currently displaying.
 * Those are the only ones a restore prompt should offer.
 */
export function pendingDetachedCount(): number {
  return loadDetachedWindows().filter((spec) => !openWindows.has(spec.id)).length;
}

export function trackedDetachedSpecs(): DetachedWindowSpec[] {
  return loadDetachedWindows().filter((spec) => openWindows.has(spec.id));
}

export function focusDetachedWindow(id: string): void {
  openWindows.get(id)?.focus();
}

export function reattachTrackedWindow(id: string): void {
  const handle = openWindows.get(id);
  removeDetachedWindow(id);
  handle?.close();
}

export function subscribeDetachedCount(handler: (count: number) => void): () => void {
  const update = () => handler(pendingDetachedCount());
  const onStorage = (event: StorageEvent) => {
    if (event.key === SHELL_WINDOWS_KEY) update();
  };
  window.addEventListener(DETACHED_EVENT, update);
  window.addEventListener("storage", onStorage);
  return () => {
    window.removeEventListener(DETACHED_EVENT, update);
    window.removeEventListener("storage", onStorage);
  };
}

export function detachedCount(): number {
  return loadDetachedWindows().length;
}

export function openDetachedWindow(spec: DetachedWindowSpec): Window | null {
  if (typeof window === "undefined" || typeof window.open !== "function") return null;
  const url = detachedWindowUrl(spec);
  const offset = openWindows.size * 36;
  const width = 1180;
  const height = 760;
  const left = Math.max(0, Math.round((window.screen?.availWidth ?? 1600) / 2 - width / 2) + offset);
  const top = Math.max(0, Math.round((window.screen?.availHeight ?? 900) / 2 - height / 2) + offset);
  let handle: Window | null = null;
  try {
    handle = window.open(url, `imp-${spec.kind}-${spec.id}`, `popup=yes,width=${width},height=${height},left=${left},top=${top}`);
  } catch {
    handle = null;
  }
  if (!handle) return null;
  try {
    // Some popup policies return a closed placeholder instead of null.
    if (handle.closed) return null;
  } catch {
    // Access to the handle is best-effort; proceed only when it did not say closed.
  }
  openWindows.set(spec.id, handle);
  const saved = loadDetachedWindows().filter((item) => item.id !== spec.id);
  saveDetachedWindows([...saved, spec]);
  emitDetachedChanged();
  broadcastWindow({ type: "opened", spec });
  return handle;
}

export function restoreDetachedWindows(): { opened: number; blocked: number } {
  let opened = 0;
  let blocked = 0;
  for (const spec of loadDetachedWindows()) {
    if (openWindows.has(spec.id)) continue;
    if (openDetachedWindow(spec)) opened += 1;
    else blocked += 1;
  }
  return { opened, blocked };
}

export function dismissDetachedWindows(): void {
  saveDetachedWindows([]);
  emitDetachedChanged();
}

export function closeDetachedWindows(): void {
  for (const handle of openWindows.values()) {
    try {
      handle.close();
    } catch {
      // The browser may already have closed it.
    }
  }
  openWindows.clear();
}

export function removeDetachedWindow(id: string): boolean {
  openWindows.delete(id);
  const saved = loadDetachedWindows();
  const remaining = saved.filter((spec) => spec.id !== id);
  if (remaining.length !== saved.length) saveDetachedWindows(remaining);
  emitDetachedChanged();
  return remaining.length !== saved.length;
}

type WindowMessage =
  | { type: "opened" | "closed" | "reattach"; spec: DetachedWindowSpec; removed?: boolean }
  | { type: "close-main" };

function broadcastWindow(message: WindowMessage): void {
  const chan = channel(WINDOW_CHANNEL);
  chan?.postMessage(message);
  chan?.close();
}

export function subscribeWindowMessages(
  handler: (message: WindowMessage) => void,
): () => void {
  const chan = channel(WINDOW_CHANNEL);
  if (!chan) return () => undefined;
  const listener = (event: MessageEvent<WindowMessage>) => {
    const data = event.data;
    if (!data || typeof data !== "object" || !("type" in data)) return;
    if (data.type === "closed" || data.type === "reattach") {
      // A reattach can race the detached page's pagehide close notice. A close
      // notice that explicitly preserved the record (main shell shutting down)
      // must not be undone here.
      if (data.type === "closed" && data.removed === false) {
        handler(data);
        return;
      }
      const removedHere = removeDetachedWindow(data.spec.id);
      handler({ ...data, removed: removedHere || data.removed === true });
      return;
    }
    handler(data);
  };
  chan.addEventListener("message", listener as EventListener);
  return () => {
    chan.removeEventListener("message", listener as EventListener);
    chan.close();
  };
}

export function notifyDetachedClosed(spec: DetachedWindowSpec): void {
  // The popup's pagehide is the last chance to update shared state: a
  // BroadcastChannel message posted while the window tears down is not
  // guaranteed to be delivered. Remove the record synchronously instead, but
  // only when the main shell is not itself closing and closing its popups for
  // later restoration.
  let shellClosing = false;
  try {
    // Shared storage survives the opener's teardown better than reading a
    // property across windows during pagehide.
    shellClosing =
      localStorage.getItem(SHELL_CLOSING_KEY) === "1" ||
      Boolean((window.opener as (Window & { __impShellClosing?: boolean }) | null)?.__impShellClosing);
  } catch {
    shellClosing = false;
  }
  const removed = shellClosing ? false : removeDetachedWindow(spec.id);
  broadcastWindow({ type: "closed", spec, removed });
}

/** Marks the main shell as shutting down so popups keep their saved records. */
export function markShellClosing(): void {
  try {
    localStorage.setItem(SHELL_CLOSING_KEY, "1");
  } catch {
    // Presentation-only state; closing still proceeds.
  }
  try {
    (window as Window & { __impShellClosing?: boolean }).__impShellClosing = true;
  } catch {
    // Presentation-only state; closing still proceeds.
  }
}

/** Clears a shutdown marker left by an interrupted or completed close. */
export function clearShellClosing(): void {
  try {
    localStorage.removeItem(SHELL_CLOSING_KEY);
  } catch {
    // Presentation-only state.
  }
  try {
    delete (window as Window & { __impShellClosing?: boolean }).__impShellClosing;
  } catch {
    // Presentation-only state.
  }
}

export function notifyReattach(spec: DetachedWindowSpec): void {
  broadcastWindow({ type: "reattach", spec });
}

export function publishInstrument(instrumentId: string | null): void {
  const payload = { id: instrumentId, at: Date.now() };
  try {
    localStorage.setItem(INSTRUMENT_STORAGE_KEY, JSON.stringify(payload));
  } catch {
    // Storage may be disabled; the channel below still reaches open windows.
  }
  const chan = channel(INSTRUMENT_CHANNEL);
  chan?.postMessage({ type: "instrument", id: instrumentId });
  chan?.close();
}

type InstrumentMessage = { type: "instrument"; id: string | null };

export function currentInstrumentId(): string | null {
  try {
    const parsed = JSON.parse(localStorage.getItem(INSTRUMENT_STORAGE_KEY) ?? "null") as unknown;
    if (!parsed || typeof parsed !== "object") return null;
    const value = (parsed as Record<string, unknown>).id;
    return typeof value === "string" && INSTRUMENT_PATTERN.test(value) ? value : null;
  } catch {
    return null;
  }
}

export function subscribeInstrument(handler: (id: string | null) => void): () => void {
  const chan = channel(INSTRUMENT_CHANNEL);
  const onMessage = (event: MessageEvent<InstrumentMessage>) => {
    if (event.data?.type !== "instrument") return;
    handler(typeof event.data.id === "string" ? event.data.id : null);
  };
  const onStorage = (event: StorageEvent) => {
    if (event.key !== INSTRUMENT_STORAGE_KEY) return;
    try {
      const parsed = JSON.parse(event.newValue ?? "null") as { id?: unknown } | null;
      handler(typeof parsed?.id === "string" ? parsed.id : null);
    } catch {
      handler(null);
    }
  };
  chan?.addEventListener("message", onMessage as EventListener);
  window.addEventListener("storage", onStorage);
  return () => {
    chan?.removeEventListener("message", onMessage as EventListener);
    chan?.close();
    window.removeEventListener("storage", onStorage);
  };
}

export type UiMode = "DEMO" | "PAPER" | "LIVE";

export function loadUiMode(): UiMode {
  try {
    const value = localStorage.getItem(SHELL_UI_MODE_KEY);
    return value === "PAPER" || value === "LIVE" ? value : "DEMO";
  } catch {
    return "DEMO";
  }
}

/** Persists the mode and tells every other open IMP window, so a detached panel follows the main window. */
export function saveUiMode(mode: UiMode): void {
  try {
    localStorage.setItem(SHELL_UI_MODE_KEY, mode);
  } catch {
    // Presentation-only persistence.
  }
  const chan = channel(UI_MODE_CHANNEL);
  chan?.postMessage({ type: "ui-mode", mode });
  chan?.close();
}

type UiModeMessage = { type: "ui-mode"; mode: unknown };

function knownUiMode(value: unknown): UiMode | null {
  return value === "PAPER" || value === "LIVE" || value === "DEMO" ? value : null;
}

/** Mode changes from any other IMP window: the broadcast channel, or the storage event as a fallback. */
export function subscribeUiMode(handler: (mode: UiMode) => void): () => void {
  const chan = channel(UI_MODE_CHANNEL);
  const onMessage = (event: MessageEvent<UiModeMessage>) => {
    if (event.data?.type !== "ui-mode") return;
    const mode = knownUiMode(event.data.mode);
    if (mode) handler(mode);
  };
  const onStorage = (event: StorageEvent) => {
    if (event.key !== SHELL_UI_MODE_KEY) return;
    const mode = knownUiMode(event.newValue);
    if (mode) handler(mode);
  };
  chan?.addEventListener("message", onMessage as EventListener);
  window.addEventListener("storage", onStorage);
  return () => {
    chan?.removeEventListener("message", onMessage as EventListener);
    chan?.close();
    window.removeEventListener("storage", onStorage);
  };
}

/** Test seam: the tracked popup handles without relying on the real browser. */
export function trackedWindowCount(): number {
  return openWindows.size;
}

export type { WindowMessage };
