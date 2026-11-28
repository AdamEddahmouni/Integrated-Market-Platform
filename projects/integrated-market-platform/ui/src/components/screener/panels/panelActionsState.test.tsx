import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { PanelFrame, SpecialistContext, type SpecialistSelection } from "./shared";

const baseSelection = (): SpecialistSelection => ({
  row: null,
  universe: "US_EQUITIES",
  supportedPanels: new Set(["cvd"] as const) as never,
  settledId: null,
  quote: undefined,
  filters: [],
  screenerScope: { universe: "US_EQUITIES", search: "", sort: "", descending: true, filters: [] },
  openInstrument: vi.fn(),
  demand: null,
  actions: { close: vi.fn(), move: vi.fn(), resize: vi.fn(), maximize: vi.fn(), floatPanel: vi.fn() },
});

describe("screener panel layout controls", () => {
  it("shows a truthful pressed Restore state for a maximized panel", () => {
    const selection = { ...baseSelection(), maximizedIds: new Set(["cvd"]) };
    render(
      <SpecialistContext.Provider value={selection}>
        <PanelFrame id="cvd" state="CURRENT" stateLabel="CVD" instrumentScoped={false}>body</PanelFrame>
      </SpecialistContext.Provider>,
    );
    const restore = screen.getByRole("button", { name: "Restore CVD" });
    expect(restore).toHaveAttribute("aria-pressed", "true");
    expect(restore).toHaveClass("text-action");
    expect(screen.queryByRole("button", { name: "Maximize CVD" })).toBeNull();
  });

  it("shows Maximize with a false pressed state when no panel is maximized", () => {
    render(
      <SpecialistContext.Provider value={baseSelection()}>
        <PanelFrame id="cvd" state="CURRENT" stateLabel="CVD" instrumentScoped={false}>body</PanelFrame>
      </SpecialistContext.Provider>,
    );
    expect(screen.getByRole("button", { name: "Maximize CVD" })).toHaveAttribute("aria-pressed", "false");
  });
});
