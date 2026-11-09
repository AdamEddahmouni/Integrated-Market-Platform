import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SourceFreshness, sourceAvailability } from "./SourceFreshness";

describe("source freshness", () => {
  it("labels stale, delayed, and unavailable without inventing a price", () => {
    expect(sourceAvailability({ timestamp: "2026-11-09T15:00:00Z", quality: "STALE" })).toBe("stale");
    expect(sourceAvailability({ timestamp: "2026-11-09T15:00:00Z", dataMode: "BROKER_DELAYED" })).toBe("delayed");
    expect(sourceAvailability({ timestamp: null, failed: true })).toBe("unavailable");
    expect(sourceAvailability({})).toBe("unavailable");

    const { rerender } = render(<SourceFreshness source="Moomoo" quality="STALE" timestamp="2026-11-09T15:00:00Z" />);
    expect(screen.getAllByText("Stale").length).toBeGreaterThan(0);
    expect(screen.queryByText(/\$/)).not.toBeInTheDocument();

    rerender(<SourceFreshness source="Broker" dataMode="BROKER_DELAYED" timestamp="2026-11-09T15:00:00Z" />);
    expect(screen.getAllByText("Delayed").length).toBeGreaterThan(0);

    rerender(<SourceFreshness failed timestamp={null} />);
    expect(screen.getAllByText("Unavailable").length).toBeGreaterThan(0);
  });
});
