import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  createDetachedSpec,
  detachedWindowUrl,
  loadUiMode,
  openDetachedWindow,
  parseDetachedSpec,
  publishInstrument,
  restoreDetachedWindows,
  saveUiMode,
  subscribeInstrument,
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

  it("reports how many saved windows the browser blocked on restore", () => {
    const make = (id: string, kind: "portfolio" | "research") =>
      ({ id, kind, path: kind === "portfolio" ? "/portfolio" : "/research", instrument: null, pinned: false, label: kind });
    saveDetachedWindows([make("restore-a", "portfolio"), make("restore-b", "research")]);
    const open = vi.spyOn(window, "open").mockReturnValue(null);
    expect(restoreDetachedWindows()).toEqual({ opened: 0, blocked: 2 });
    expect(open).toHaveBeenCalledTimes(2);
  });

  it("broadcasts a shared instrument to other windows and local subscribers", async () => {
    const seen: Array<string | null> = [];
    const unsubscribe = subscribeInstrument((id) => seen.push(id));
    publishInstrument("NVDA");
    await new Promise((resolve) => setTimeout(resolve, 25));
    unsubscribe();
    expect(seen).toContain("NVDA");
  });

  it("persists only the UI mode and fails back to Demo", () => {
    expect(loadUiMode()).toBe("DEMO");
    saveUiMode("PAPER");
    expect(loadUiMode()).toBe("PAPER");
    localStorage.setItem("imp.platform.ui.mode.v1", "NONSENSE");
    expect(loadUiMode()).toBe("DEMO");
  });
});
