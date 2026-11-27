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

  it("renders a controlled source once without a duplicate freshness pill", () => {
    render(<SourceFreshness source="LIVE_OBSERVATIONAL" dataMode="LIVE_OBSERVATIONAL" controlled timestamp="2026-11-26T21:00:00Z" />);
    expect(screen.getAllByText("Controlled fixture")).toHaveLength(1);
    expect(screen.queryByText("LIVE_OBSERVATIONAL")).not.toBeInTheDocument();
    expect(screen.queryByTestId("imp-ui-freshness")).not.toBeInTheDocument();
  });

  it("labels recorded data with its recording time, never a wall-clock age (QA-038)", () => {
    expect(sourceAvailability({ timestamp: "2026-07-21T21:01:09Z", dataMode: "FIXTURE_REPLAY" })).toBe("recorded");
    expect(sourceAvailability({ timestamp: "2026-07-21T21:01:09Z", dataMode: "HISTORICAL_CAPTURE" })).toBe("recorded");
    render(<SourceFreshness source="FIXTURE_REPLAY" dataMode="FIXTURE_REPLAY" timestamp="2026-07-21T21:01:09Z" />);
    const freshness = screen.getByTestId("imp-ui-freshness");
    expect(freshness).toHaveTextContent(/Recorded Jul 21, 2026/);
    expect(freshness).toHaveAttribute("data-tone", "replay");
    expect(freshness).not.toHaveTextContent(/ago|delayed|updated|just now/);
    expect(screen.getByText("FIXTURE_REPLAY")).toBeInTheDocument();
  });
});
