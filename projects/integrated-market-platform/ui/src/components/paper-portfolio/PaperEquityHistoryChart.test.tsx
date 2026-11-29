import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PaperEquityHistoryChart } from "./PaperEquityHistoryChart";

describe("PaperEquityHistoryChart", () => {
  it("charts only persisted snapshots and exposes a text alternative", () => {
    render(<PaperEquityHistoryChart currency="USD" snapshots={[
      { snapshot_id: 1, captured_at_ns: 1_000_000_000, trigger: "SESSION_ACTIVATED", quality: "CURRENT", cash_minor: 10_000_000,
        equity_minor: 10_000_000, realized_pnl_minor: 0, unrealized_pnl_minor: 0, total_pnl_minor: 0 },
      { snapshot_id: 2, captured_at_ns: 2_000_000_000, trigger: "FILL", quality: "CURRENT", cash_minor: 10_000_800,
        equity_minor: 10_000_800, realized_pnl_minor: 800, unrealized_pnl_minor: 0, total_pnl_minor: 800 },
    ]} />);
    expect(screen.getByRole("img", { name: /Recorded Paper equity from \$100,000.00 to \$100,008.00 across 2 snapshots/ })).toBeInTheDocument();
    expect(screen.getByText("2 recorded values of 2 snapshots · ordered by capture")).toBeInTheDocument();
  });

  it("does not invent a series from one snapshot", () => {
    const { container } = render(<PaperEquityHistoryChart currency="USD" snapshots={[
      { snapshot_id: 1, captured_at_ns: 1_000_000_000, trigger: "SESSION_ACTIVATED", quality: "CURRENT", cash_minor: 10_000_000,
        equity_minor: 10_000_000, realized_pnl_minor: 0, unrealized_pnl_minor: 0, total_pnl_minor: 0 },
    ]} />);
    expect(container).toBeEmptyDOMElement();
  });
});
