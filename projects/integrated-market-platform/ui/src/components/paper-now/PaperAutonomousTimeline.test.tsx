import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { PaperAutomationReport, PaperAutomationStatus } from "../../api/paperAutomation";
import { PaperAutonomousTimeline } from "./PaperAutonomousTimeline";

const decision = (action_state: string, decision_id: string, decision_time: string, quantity: number) => ({
  decision_id, instrument_id: "AAPL", action_state, previous_state: action_state === "ENTER" ? null : action_state === "HOLD" ? "ENTER" : "HOLD",
  decision_time, evaluated_at: decision_time, direction: "LONG", rationale: `Recorded ${action_state} rationale.`,
  reason_codes: ["BOUNDED_PROPOSAL_ACCEPTED"], blocker_codes: [], execution_readiness: action_state === "HOLD" ? "NOT_PREVIEWED" : "PREVIEW_ALLOWED",
  risk_decision_ref: null, evidence_snapshot_id: `AS-${action_state}`, opportunity_id: "OPP-1",
  position: { state: quantity ? "LONG" : "FLAT", quantity, source: "PAPER_LEDGER", snapshot_at: decision_time },
  inference: { provider_id: "fixture", model_id: "controlled", runtime: "LOCAL_MODEL", simulated: true,
    error_code: null, error_message: null },
  evidence: { sufficient: true, missing: [], current_market_evidence: [{ capability: "QUOTE", source: "CONTROLLED_FIXTURE",
    freshness_status: "CURRENT", decision_admissibility: "ADMISSIBLE", facts: { price: 150 } }], reference_evidence: [] },
  conditions: [],
});

describe("PaperAutonomousTimeline", () => {
  it("links validated ENTER, HOLD and EXIT records to intents, fills and ledger impact", () => {
    const report = {
      recent_decisions: [decision("ENTER", "AD-1", "2026-11-26T20:10:00Z", 0),
        decision("HOLD", "AD-2", "2026-11-26T20:17:00Z", 6),
        decision("EXIT", "AD-3", "2026-11-26T20:23:00Z", 6)],
      intent_trades: [
        { decision_id: "AD-1", order_id: "O-1", intent_id: "PAI-1", instrument_id: "AAPL", side: "BUY", filled_quantity: 6,
          fill_price_minor: 15000, fill_kind: "SIMULATED_FILL", position_before: 0, position_after: 6,
          position_effect: "OPEN", position_lifecycle: {}, realized_pnl_minor: null, realized_pnl_delta_minor: 0, simulator_version: "phase7" },
        { decision_id: "AD-3", order_id: "O-2", intent_id: "PAI-2", instrument_id: "AAPL", side: "SELL", filled_quantity: 6,
          fill_price_minor: 15300, fill_kind: "SIMULATED_FILL", position_before: 6, position_after: 0,
          position_effect: "CLOSE", position_lifecycle: {}, realized_pnl_minor: 1800, realized_pnl_delta_minor: 1800, simulator_version: "phase7" },
      ],
    } as unknown as PaperAutomationReport;
    const status = { recent_intents: [
      { intent_id: "PAI-1", decision_id: "AD-1", instrument_id: "AAPL", action: "ENTER", state: "SUBMITTED", side: "BUY", quantity: 6,
        order_id: "O-1", order_state: "FILLED", latest_order_state: "FILLED", filled_quantity: 6, fill_price_minor: 15000,
        reason_codes: ["PAPER_ORDER_SUBMITTED_INTERNAL_SIMULATION"], updated_at: "2026-11-26T20:10:00Z" },
      { intent_id: "PAI-2", decision_id: "AD-3", instrument_id: "AAPL", action: "EXIT", state: "SUBMITTED", side: "SELL", quantity: 6,
        order_id: "O-2", order_state: "FILLED", latest_order_state: "FILLED", filled_quantity: 6, fill_price_minor: 15300,
        reason_codes: ["PAPER_ORDER_SUBMITTED_INTERNAL_SIMULATION"], updated_at: "2026-11-26T20:23:00Z" },
    ] } as unknown as PaperAutomationStatus;

    render(<PaperAutonomousTimeline status={status} report={report} reportState="ready" />);
    const timeline = screen.getByRole("list", { name: "Recorded autonomous decision lifecycle" });
    const stages = Array.from(timeline.children) as HTMLElement[];
    expect(stages).toHaveLength(3);
    expect(stages[0]).toHaveTextContent("Enter a position");
    expect(stages[1]).toHaveTextContent("Keep the position open");
    expect(stages[1]).toHaveTextContent("No order intent recorded");
    expect(stages[2]).toHaveTextContent("Exit the position");
    expect(screen.getAllByText("Controlled simulated inference", { exact: true })).toHaveLength(3);
    expect(screen.getByText("$18.00 realized P&L change")).toBeInTheDocument();
    expect(screen.getByText("0 → 6 · OPEN")).toBeInTheDocument();
    expect(screen.getByText("6 → 0 · CLOSE")).toBeInTheDocument();
    expect(screen.getAllByText("Technical details")[0]).not.toBeVisible();
  });

  it("does not infer activity from controller state when records are absent", () => {
    render(<PaperAutonomousTimeline status={{ recent_intents: [] } as unknown as PaperAutomationStatus} report={{} as PaperAutomationReport} reportState="ready" />);
    expect(screen.getByText(/No validated action decisions or order intents/)).toBeInTheDocument();
  });
});
