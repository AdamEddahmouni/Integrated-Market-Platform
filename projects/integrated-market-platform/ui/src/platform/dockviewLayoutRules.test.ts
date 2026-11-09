import { describe, expect, it } from "vitest";
import { PANEL_IDS } from "../api/screener";
import { SPECIALIST_PANEL_IDS, layoutForPost } from "./dockviewLayoutRules";

const docked = {
  version: 1,
  open_panels: ["charts"],
  active_panel: "charts",
  dock_height: 300,
  dockview_layout: {
    grid: { root: { type: "leaf", data: { views: ["charts"], activeView: "charts", id: "1" } } },
    panels: { charts: { id: "charts", contentComponent: "charts", title: "Charts", params: { price: 1 }, nested: { bid: 1 } } },
    popoutGroups: [{ id: "pop" }],
    floatingGroups: [{ data: { views: ["charts"] } }],
  },
};

describe("specialist layout post", () => {
  it("uses the same 14 specialist ids the screener client posts", () => {
    expect([...SPECIALIST_PANEL_IDS].sort()).toEqual([...PANEL_IDS].sort());
  });

  it("drops popout groups and params and still posts the docked arrangement", () => {
    const posted = layoutForPost(docked);
    expect(posted).not.toBeNull();
    expect(posted?.dockview_layout).not.toHaveProperty("popoutGroups");
    expect(posted?.dockview_layout).toHaveProperty("floatingGroups");
    const panels = (posted?.dockview_layout as { panels: Record<string, Record<string, unknown>> }).panels;
    expect(panels.charts).not.toHaveProperty("params");
    expect(panels.charts).not.toHaveProperty("nested");
    expect(panels.charts).toMatchObject({ id: "charts", contentComponent: "charts", title: "Charts" });
  });

  it("does not throw or post a bad version", () => {
    expect(layoutForPost({ ...docked, version: 2 })).toBeNull();
    expect(layoutForPost(null)).toBeNull();
    expect(layoutForPost({ version: 1, open_panels: ["not-a-panel"], active_panel: null, dock_height: 300, dockview_layout: null })).toBeNull();
  });
});
