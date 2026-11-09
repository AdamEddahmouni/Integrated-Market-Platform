/**
 * @vitest-environment jsdom
 */
import { DockviewComponent } from "dockview-core";
import { describe, expect, it, vi } from "vitest";
import { SPECIALIST_PANEL_IDS as PANEL_IDS } from "./dockviewLayoutRules";
import { PERSIST_FLOATING_GROUPS, judgeFloatingSample, layoutViews, sanitizeDockviewJson } from "./dockviewLayoutRules";

class Host {
  readonly element = document.createElement("div");
  init(): void {}
}

describe("Dockview 8 floating layout fixture", () => {
  it("judges a real toJSON() sample, including a floated panel, against the server rules", () => {
    if (!("ResizeObserver" in window)) {
      class ResizeObserverStub {
        observe(): void {}
        unobserve(): void {}
        disconnect(): void {}
      }
      vi.stubGlobal("ResizeObserver", ResizeObserverStub);
    }
    const host = document.createElement("div");
    host.style.width = "1200px";
    host.style.height = "640px";
    document.body.appendChild(host);
    const dock = new DockviewComponent(host, {
      createComponent: () => new Host(),
      disableFloatingGroups: false,
    });
    const created = PANEL_IDS.map((id) => dock.addPanel({ id, component: id, title: id }));
    const floated = created[0];
    if (!floated) throw new Error("Dockview did not register the panel to float");
    dock.addFloatingGroup(floated);
    const sample = dock.toJSON() as unknown as Record<string, unknown>;
    expect(sample.floatingGroups, "fixture must be a real floated Dockview document, not a hand-trimmed object").toBeTruthy();
    expect(sample.popoutGroups).toBeUndefined();

    const verdict = judgeFloatingSample(sample);
    const kept = sanitizeDockviewJson(sample, { keepFloating: true });
    const panelIds = Object.keys((kept?.panels ?? {}) as Record<string, unknown>);
    const missingFromGrid = panelIds.filter((id) => !layoutViews(kept?.grid).includes(id));
    // Floating removes the panel from the grid and keeps it in `panels` plus
    // `floatingGroups`. The server allows grid views to be a subset of the open
    // set, and this sample passes. Popout groups are still never posted.
    expect(verdict).toEqual({ passes: true, code: null });
    expect(missingFromGrid).toEqual([PANEL_IDS[0]]);
    expect(PERSIST_FLOATING_GROUPS).toBe(true);
    const persisted = sanitizeDockviewJson(sample);
    expect(persisted).toHaveProperty("floatingGroups");
    expect(persisted).not.toHaveProperty("popoutGroups");
    dock.dispose();
    host.remove();
  });
});
