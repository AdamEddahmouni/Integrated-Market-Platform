import { describe, expect, it } from "vitest";
import { SHELL_LAYOUT_KEY, loadShellLayout, parseShellLayout, saveShellLayout } from "./shellLayout";

const geometry = { width: 480, height: 320, x: 12, y: 24, maximized: false };

describe("browser-local shell layout", () => {
  it("restores capability identity, order, geometry, and pins", () => {
    const raw = JSON.stringify({
      version: 1,
      panels: [{ id: "research", order: 1, geometry, pin: "AAPL", quote: 188.2 }],
    });
    const layout = parseShellLayout(raw);
    expect(layout.panels).toEqual([{ id: "research", order: 1, geometry, pin: "AAPL" }]);
    expect(JSON.stringify(layout)).not.toContain("188.2");
  });

  it("opens the default layout when the document is corrupt or an unknown version", () => {
    expect(parseShellLayout("{")).toEqual({ version: 1, panels: [] });
    expect(parseShellLayout(JSON.stringify({ version: 2, panels: [{ id: "research" }] }))).toEqual({ version: 1, panels: [] });
    expect(parseShellLayout("null")).toEqual({ version: 1, panels: [] });
  });

  it("round-trips through storage without screener config keys", () => {
    const memory = new Map<string, string>();
    const storage = {
      getItem: (key: string) => memory.get(key) ?? null,
      setItem: (key: string, value: string) => { memory.set(key, value); },
    };
    saveShellLayout({ version: 1, panels: [{ id: "portfolio", order: 0, geometry, pin: null }] }, storage);
    expect(memory.has(SHELL_LAYOUT_KEY)).toBe(true);
    expect(loadShellLayout(storage).panels[0]).toMatchObject({ id: "portfolio", pin: null });
    expect(memory.get(SHELL_LAYOUT_KEY)).not.toContain("open_panels");
    expect(memory.get(SHELL_LAYOUT_KEY)).not.toContain("dockview_layout");
  });
});
