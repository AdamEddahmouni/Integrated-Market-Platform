import { describe, expect, it, vi } from "vitest";
import { floatPanel, floatingBoxFor, resizePanel, toggleMaximize } from "./dockActions";

describe("in-window dock actions", () => {
  it("maximizes and restores through the Dockview panel API", () => {
    let maximized = false;
    const panel = {
      api: {
        isMaximized: () => maximized,
        maximize: () => { maximized = true; },
        exitMaximized: () => { maximized = false; },
      },
    };
    expect(toggleMaximize(panel)).toBe("maximized");
    expect(panel.api.isMaximized()).toBe(true);
    expect(toggleMaximize(panel)).toBe("restored");
    expect(panel.api.isMaximized()).toBe(false);
    expect(toggleMaximize(undefined)).toBe("missing");
  });

  it("floats inside the window and resizes without a popout", () => {
    const panel = { id: "charts" };
    const addFloatingGroup = vi.fn();
    floatPanel({ addFloatingGroup }, panel);
    expect(addFloatingGroup).toHaveBeenCalledWith(panel);
    const setSize = vi.fn();
    resizePanel({ api: { width: 200, setSize } }, -80);
    expect(setSize).toHaveBeenCalledWith({ width: 160 });
  });

  it("keeps a floated panel inside a short recording viewport", () => {
    const host = { clientWidth: 1340, getBoundingClientRect: () => ({ top: 431 }) };
    const box = floatingBoxFor(host, 768);
    expect(box).toEqual({ x: 16, y: 8, width: 960, height: 305 });
    // host top + y + height must not exceed the viewport.
    expect(431 + (box.y ?? 0) + (box.height ?? 0)).toBeLessThanOrEqual(768);
    const narrow = floatingBoxFor({ clientWidth: 500, getBoundingClientRect: () => ({ top: 0 }) }, 700);
    expect(narrow.width).toBe(468);
    expect(narrow.height).toBe(560);
  });
});
