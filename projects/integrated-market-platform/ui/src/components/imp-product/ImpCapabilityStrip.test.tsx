import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ImpCapabilityStrip } from "./ImpCapabilityStrip";

describe("ImpCapabilityStrip", () => {
  it("renders capability chips and opens provider matrix", () => {
    const onOpen = vi.fn();
    render(
      <ImpCapabilityStrip
        capabilityStates={[{ capability_id: "data.ingest", state: "READY" }]}
        onOpenProviderMatrix={onOpen}
      />,
    );
    // QA-020: the chip shows a readable capability name and keeps the raw id in its title.
    const chip = screen.getByTitle("data.ingest");
    expect(chip).not.toHaveTextContent("data.ingest");
    expect(chip.textContent?.trim()).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Provider matrix" }));
    expect(onOpen).toHaveBeenCalled();
  });

  it("separates blocked capabilities from limited capabilities in the summary", () => {
    render(
      <ImpCapabilityStrip
        capabilityStates={[
          { capability_id: "data.ingest", state: "READY" },
          { capability_id: "provider.moomoo", state: "DEGRADED" },
          { capability_id: "provider.tws", state: "UNCONFIGURED" },
        ]}
      />,
    );
    expect(screen.getByText("1 available · 1 limited · 1 blocked")).toBeInTheDocument();
  });
});
