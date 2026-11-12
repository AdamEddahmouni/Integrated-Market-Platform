import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  clearShellClosing,
  createDetachedSpec,
  detachedWindowUrl,
  loadUiMode,
  markShellClosing,
  notifyDetachedClosed,
  openDetachedWindow,
  parseDetachedSpec,
  pendingDetachedCount,
  publishInstrument,
  removeDetachedWindow,
  restoreDetachedWindows,
  saveUiMode,
  subscribeInstrument,
  subscribeUiMode,
} from "./windowBridge";
import { loadDetachedWindows, saveDetachedWindows } from "./shellCapabilities";

describe("detached window bridge", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("creates a bounded internal spec and encodes it in the URL", () => {
    const spec = createDetachedSpec({
      kind: "workspace",
      path: "/workspace/BIYA/squeeze",
      instrument: "BIYA",
      pinned: true,
      label: "Short Squeeze",
      id: "win-1",
    });
    expect(spec).toEqual({
      id: "win-1",
      kind: "workspace",
      path: "/workspace/BIYA/squeeze",
      instrument: "BIYA",
      pinned: true,
      label: "Short Squeeze",
    });
    const parsed = parseDetachedSpec(new URL(detachedWindowUrl(spec)).search);
    expect(parsed).toEqual(spec);
  });

  it("rejects external paths, invalid instruments, and missing ids", () => {
    const spec = createDetachedSpec({
      kind: "research",
      path: "https://evil.example/",
      instrument: "bad symbol!",
      label: "Research",
      id: "bad id!",
    });
    expect(spec.path).toBe("/research");
    expect(spec.instrument).toBeNull();
    expect(spec.id).not.toBe("bad id!");
    expect(parseDetachedSpec("?impWindow=research&impWindowId=win-1&impWindowPath=%2F%2Fevil")).toEqual({
      id: "win-1",
      kind: "research",
      path: "/research",
      instrument: null,
      pinned: false,
      label: "research",
    });
    expect(parseDetachedSpec("?impWindow=portfolio")).toBeNull();
    expect(parseDetachedSpec("?impWindow=unknown&impWindowId=win-1")).toBeNull();
  });

  it("opens a popup, records it, and reports a blocked popup without recording it", () => {
    const spec = createDetachedSpec({ kind: "portfolio", path: "/portfolio", label: "Portfolio", id: "win-1" });
    const open = vi.spyOn(window, "open").mockReturnValue({ close: vi.fn() } as unknown as Window);
    expect(openDetachedWindow(spec)).not.toBeNull();
    expect(open).toHaveBeenCalledTimes(1);
    expect(loadDetachedWindows().map((item) => item.id)).toEqual(["win-1"]);

    const blocked = createDetachedSpec({ kind: "research", path: "/research", label: "Research", id: "win-2" });
    open.mockReturnValue(null);
    expect(openDetachedWindow(blocked)).toBeNull();
    expect(loadDetachedWindows().map((item) => item.id)).toEqual(["win-1"]);
  });

  it("treats a closed popup placeholder as a blocked popup", () => {
    const spec = createDetachedSpec({ kind: "research", path: "/research", label: "Research", id: "win-closed" });
    vi.spyOn(window, "open").mockReturnValue({ close: vi.fn(), closed: true } as unknown as Window);

    expect(openDetachedWindow(spec)).toBeNull();
    expect(loadDetachedWindows()).toEqual([]);
  });

  it("reports how many saved windows the browser blocked on restore", () => {
    const make = (id: string, kind: "portfolio" | "research") =>
      ({ id, kind, path: kind === "portfolio" ? "/portfolio" : "/research", instrument: null, pinned: false, label: kind });
    saveDetachedWindows([make("restore-a", "portfolio"), make("restore-b", "research")]);
    const open = vi.spyOn(window, "open").mockReturnValue(null);
    expect(restoreDetachedWindows()).toEqual({ opened: 0, blocked: 2 });
    expect(open).toHaveBeenCalledTimes(2);
  });

  it("removes a saved window once and reports whether it was present", () => {
    const spec = createDetachedSpec({ kind: "portfolio", path: "/portfolio", label: "Portfolio", id: "win-race" });
    saveDetachedWindows([spec]);

    expect(removeDetachedWindow("win-race")).toBe(true);
    expect(removeDetachedWindow("win-race")).toBe(false);
    expect(loadDetachedWindows()).toEqual([]);
  });

  it("durably forgets a window that reports its own close", () => {
    const spec = createDetachedSpec({ kind: "portfolio", path: "/portfolio", label: "Portfolio", id: "win-self-close" });
    saveDetachedWindows([spec]);
    expect(pendingDetachedCount()).toBe(1);

    notifyDetachedClosed(spec);
    expect(loadDetachedWindows()).toEqual([]);
    expect(pendingDetachedCount()).toBe(0);
    expect(() => notifyDetachedClosed(spec)).not.toThrow();
  });

  it("preserves saved windows while the main shell is closing", () => {
    const spec = createDetachedSpec({ kind: "portfolio", path: "/portfolio", label: "Portfolio", id: "win-shutdown" });
    saveDetachedWindows([spec]);

    markShellClosing();
    notifyDetachedClosed(spec);
    expect(loadDetachedWindows()).toEqual([spec]);

    clearShellClosing();
    notifyDetachedClosed(spec);
    expect(loadDetachedWindows()).toEqual([]);
  });

  it("counts only saved windows this window is not already showing", () => {
    const spec = createDetachedSpec({ kind: "research", path: "/research", label: "Research", id: "win-pending" });
    saveDetachedWindows([spec]);
    expect(pendingDetachedCount()).toBe(1);

    vi.spyOn(window, "open").mockReturnValue({ close: vi.fn() } as unknown as Window);
    openDetachedWindow(spec);
    expect(pendingDetachedCount()).toBe(0);
  });

  it("broadcasts a shared instrument to other windows and local subscribers", async () => {
    const seen: Array<string | null> = [];
    const unsubscribe = subscribeInstrument((id) => seen.push(id));
    publishInstrument("NVDA");
    await new Promise((resolve) => setTimeout(resolve, 25));
    unsubscribe();
    expect(seen).toContain("NVDA");
  });

  it("delivers UI mode changes to other windows and stops after unsubscribe", async () => {
    const seen: string[] = [];
    const stop = subscribeUiMode((mode) => seen.push(mode));
    saveUiMode("PAPER");
    await new Promise((resolve) => setTimeout(resolve, 25));
    expect(seen).toContain("PAPER");
    // The storage event is the fallback when BroadcastChannel is unavailable.
    window.dispatchEvent(new StorageEvent("storage", { key: "imp.platform.ui.mode.v1", newValue: "LIVE" }));
    expect(seen).toContain("LIVE");
    stop();
    window.dispatchEvent(new StorageEvent("storage", { key: "imp.platform.ui.mode.v1", newValue: "DEMO" }));
    expect(seen).not.toContain("DEMO");
    expect(loadUiMode()).toBe("PAPER");
  });

  it("persists only the UI mode and fails back to Demo", () => {
    expect(loadUiMode()).toBe("DEMO");
    saveUiMode("PAPER");
    expect(loadUiMode()).toBe("PAPER");
    localStorage.setItem("imp.platform.ui.mode.v1", "NONSENSE");
    expect(loadUiMode()).toBe("DEMO");
  });
});
