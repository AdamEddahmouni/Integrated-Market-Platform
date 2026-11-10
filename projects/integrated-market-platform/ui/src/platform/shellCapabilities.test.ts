import { describe, expect, it } from "vitest";
import {
  DEFAULT_SHELL_CAPABILITIES,
  DOCK_WIDTH_MAX,
  DOCK_WIDTH_MIN,
  clampDockWidth,
  detachedFallbackPath,
  detachedKindForPanel,
  loadDetachedWindows,
  loadShellCapabilities,
  panelForPath,
  parseDetachedWindows,
  parseShellCapabilities,
  researchViewForPath,
  saveDetachedWindows,
  saveShellCapabilities,
  SHELL_CAPABILITIES_KEY,
  SHELL_WINDOWS_KEY,
} from "./shellCapabilities";

function memoryStorage(initial: Record<string, string> = {}) {
  const data = new Map(Object.entries(initial));
  return {
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => {
      data.set(key, value);
    },
    value: (key: string) => data.get(key) ?? null,
  };
}

describe("shell capabilities persistence", () => {
  it("restores a valid version-2 record", () => {
    expect(
      parseShellCapabilities(
        JSON.stringify({ version: 2, dockWidth: 640, maximized: true, researchView: "lab" }),
      ),
    ).toEqual({ version: 2, dockWidth: 640, maximized: true, researchView: "lab" });
  });

  it("recovers defaults from corrupt, legacy, and out-of-range records", () => {
    expect(parseShellCapabilities("{bad json")).toEqual(DEFAULT_SHELL_CAPABILITIES);
    expect(parseShellCapabilities(JSON.stringify({ version: 1, dockWidth: 500 }))).toEqual(
      DEFAULT_SHELL_CAPABILITIES,
    );
    expect(
      parseShellCapabilities(
        JSON.stringify({ version: 2, dockWidth: 50, maximized: "yes", researchView: "other" }),
      ),
    ).toEqual({ ...DEFAULT_SHELL_CAPABILITIES, dockWidth: DOCK_WIDTH_MIN });
  });

  it("saves only presentation fields and never authority or instrument state", () => {
    const storage = memoryStorage();
    saveShellCapabilities(
      { version: 2, dockWidth: 700, maximized: false, researchView: "research" },
      storage,
    );
    const saved = JSON.parse(storage.value(SHELL_CAPABILITIES_KEY) ?? "{}");
    expect(saved).toEqual({
      version: 2,
      dockWidth: 700,
      maximized: false,
      researchView: "research",
    });
    expect(JSON.stringify(saved)).not.toMatch(/authority|execution|instrument/i);
    expect(loadShellCapabilities(storage)).toEqual({
      version: 2,
      dockWidth: 700,
      maximized: false,
      researchView: "research",
    });
  });

  it("clamps the dock so the Screener keeps a usable minimum width", () => {
    expect(clampDockWidth(9999, 1920)).toBe(DOCK_WIDTH_MAX);
    expect(clampDockWidth(100, 1920)).toBe(DOCK_WIDTH_MIN);
    expect(clampDockWidth(700, 1024)).toBe(604);
    expect(clampDockWidth(Number.NaN, 1440)).toBe(560);
  });

  it("keeps the default responsive without changing a previously saved width", () => {
    const storage = memoryStorage();
    saveShellCapabilities(DEFAULT_SHELL_CAPABILITIES, storage);
    expect(loadShellCapabilities(storage).dockWidth).toBeNull();
    expect(clampDockWidth(null, 1440)).toBe(560);
    expect(clampDockWidth(null, 1920)).toBe(730);
    expect(clampDockWidth(null, 2500)).toBe(820);
    expect(clampDockWidth(560, 1920)).toBe(560);
    expect(clampDockWidth(null, 1100)).toBe(424);
    expect(clampDockWidth(380, 1025)).toBe(349);
  });
});

describe("shell panel routing", () => {
  it("maps capability and legacy paths to one integrated panel", () => {
    expect(panelForPath("/portfolio/evaluation")).toBe("evaluation");
    expect(panelForPath("/portfolio")).toBe("portfolio");
    expect(panelForPath("/lab/validation")).toBe("research");
    expect(panelForPath("/research/evidence")).toBe("research");
    expect(panelForPath("/workspace/BIYA/squeeze")).toBe("workspace");
    expect(panelForPath("/radar")).toBe("radar");
    expect(panelForPath("/live-canary")).toBe("live-canary");
    expect(panelForPath("/signals")).toBeNull();
  });

  it("maps detached panels to safe fallback URLs without leaving the origin", () => {
    expect(detachedKindForPanel("evaluation")).toBe("portfolio");
    expect(detachedKindForPanel("assistant-history")).toBe("research");
    expect(detachedFallbackPath("lab")).toBe("/lab");
    expect(detachedFallbackPath("research")).toBe("/research");
    expect(researchViewForPath("/lab/validation")).toBe("lab");
    expect(researchViewForPath("/research/validation")).toBe("research");
  });
});

describe("detached window persistence", () => {
  it("drops duplicates, invalid kinds, and unsafe paths, and caps the list", () => {
    const raw = JSON.stringify([
      {
        id: "one",
        kind: "portfolio",
        path: "/portfolio",
        instrument: "BIYA",
        pinned: false,
        label: "Portfolio",
      },
      {
        id: "one",
        kind: "research",
        path: "//evil.example",
        instrument: "X",
        pinned: false,
        label: "duplicate",
      },
      {
        id: "two",
        kind: "not-a-panel",
        path: "/research",
        instrument: null,
        pinned: false,
        label: "invalid",
      },
      {
        id: "three",
        kind: "workspace",
        path: "//evil.example",
        instrument: "bad symbol!",
        pinned: true,
        label: "Workspace",
      },
      { id: "four", kind: "lab", path: "/lab/chart-lab" },
    ]);
    const parsed = parseDetachedWindows(raw);
    expect(parsed.map((item) => item.id)).toEqual(["one", "three", "four"]);
    expect(parsed[1].path).toBe("/workspace");
    expect(parsed[1].instrument).toBeNull();
    expect(parsed[2].path).toBe("/lab/chart-lab");
    expect(parsed[2].label).toBe("lab");
  });

  it("round-trips validated windows and tolerates disabled storage", () => {
    const storage = memoryStorage();
    saveDetachedWindows(
      [
        {
          id: "win-1",
          kind: "portfolio",
          path: "/portfolio",
          instrument: "NVDA",
          pinned: true,
          label: "Portfolio",
        },
      ],
      storage,
    );
    expect(JSON.parse(storage.value(SHELL_WINDOWS_KEY) ?? "[]")).toHaveLength(1);
    expect(loadDetachedWindows(storage)).toHaveLength(1);
    expect(loadDetachedWindows(null)).toEqual([]);
    expect(parseDetachedWindows("not-json")).toEqual([]);
  });
});
