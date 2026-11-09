import { describe, expect, it, vi } from "vitest";
import { floatPanel, resizePanel, toggleMaximize } from "./dockActions";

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
});
