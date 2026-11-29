import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiRequestError } from "../../api/errors";
import type { PaperOrderPreviewResponse } from "../../api/schemas";
import type { PaperAutomationReport, PaperAutomationStatus } from "../../api/paperAutomation";
import paperNowCss from "../../styles/paper-now.css?raw";
import { PaperNowPage, type PaperNowPageProps } from "./PaperNowPage";
import { attentionItem, paperPortfolio } from "./paperNowTestFixtures";

const mocks = vi.hoisted(() => ({
  previewPaperOrder: vi.fn(),
  automationStatus: { data: undefined as unknown, isLoading: false, isError: false },
  automationReport: { data: undefined as unknown, isLoading: false, isError: false },
}));

vi.mock("../../api/hooks", () => ({
  usePreviewPaperOrderMutation: () => ({ mutateAsync: mocks.previewPaperOrder, isPending: false }),
  usePaperAutomationStatusQuery: () => mocks.automationStatus,
  usePaperAutomationReportQuery: () => mocks.automationReport,
}));

vi.mock("../../api/opportunityClient", () => ({
  useOpportunitiesSummaryQuery: () => ({
    data: { items: [], feed_status: "EMPTY" },
    isLoading: false,
    isError: false,
  }),
  useOpportunityAckMutation: () => ({ mutate: vi.fn(), isPending: false }),
}));

function previewResponse(preview: Partial<PaperOrderPreviewResponse["preview"]> = {}): PaperOrderPreviewResponse {
  return {
    as_of_context: {
      mode: "PAPER",
      data_mode: "FIXTURE_REPLAY",
      execution_mode: "INTERNAL_SIMULATION",
      execution_authority: "PAPER_ONLY",
      as_of_time: "2026-08-31T12:00:00Z",
      timezone: "America/New_York",
    },
    preview: { risk_status: "PASS", decision: "ALLOW", ...preview },
  };
}

function currentPaperPortfolio() {
  const portfolio = paperPortfolio();
  return {
    ...portfolio,
    account: { ...portfolio.account, data_mode: "LIVE_OBSERVATIONAL" },
    as_of_context: { ...portfolio.as_of_context, data_mode: "LIVE_OBSERVATIONAL" },
  };
}

function pageProps(overrides: Partial<PaperNowPageProps> = {}): PaperNowPageProps {
  return {
    items: [
      attentionItem({ attention_id: "attention-macro", priority_rank: 1, instrument_id: undefined, headline: "Macro review" }),
      attentionItem({ attention_id: "attention-biya", priority_rank: 2, instrument_id: "BIYA", headline: "BIYA setup" }),
      attentionItem({ attention_id: "attention-nvda", priority_rank: 3, instrument_id: "NVDA", headline: "NVDA setup" }),
    ],
    attentionState: "ready",
    portfolio: currentPaperPortfolio(),
    portfolioState: "ready",
    paperActionsPermitted: true,
    onWhy: vi.fn(),
    onExplain: vi.fn(),
    onInspect: vi.fn(),
    ...overrides,
  };
}

function renderPage(overrides: Partial<PaperNowPageProps> = {}) {
  const props = pageProps(overrides);
  const result = render(
    <MemoryRouter initialEntries={["/"]}>
      <Routes>
        <Route path="/" element={<PaperNowPage {...props} />} />
        <Route path="/workspace/:symbol" element={<output data-testid="workspace-draft" />} />
      </Routes>
    </MemoryRouter>,
  );
  return { props, ...result };
}

function completeDraft(quantity = "10") {
  fireEvent.click(screen.getByRole("radio", { name: "BUY" }));
  fireEvent.change(screen.getByRole("spinbutton", { name: "Quantity" }), { target: { value: quantity } });
}

describe("PaperNowPage", () => {
  beforeEach(() => {
    mocks.previewPaperOrder.mockReset();
    mocks.automationStatus.data = undefined;
    mocks.automationReport.data = undefined;
    mocks.automationStatus.isError = false;
    mocks.automationReport.isError = false;
  });

  it("composes one Paper Command heading and four named decision regions", () => {
    renderPage();
    expect(screen.getByRole("heading", { level: 1, name: "Paper Command" })).toBeInTheDocument();
    // Account/session identifiers render truncate-middle with the full value preserved.
    const identifiers = screen.getAllByTestId("imp-ui-copyable-id");
    expect(identifiers.map((node) => node.getAttribute("title"))).toEqual([
      "paper-acct",
      "paper-session",
    ]);
    expect(screen.getByRole("region", { name: "Risk summary" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Candidate queue" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Order preview" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Active exceptions" })).toBeInTheDocument();
  });

  it("leads with autonomous trader readiness and precise blockers", () => {
    mocks.automationStatus.data = {
      status: "BLOCKED_BY_AUTHORITY", status_label: "Blocked — Paper authority or account check failed",
      blockers: [{ category: "AUTHORITY", code: "PAPER_EXECUTION_ENVIRONMENT_DISABLED" }],
      authority: { allowed: false, blockers: ["PAPER_EXECUTION_ENVIRONMENT_DISABLED"], execution_mode: "INTERNAL_SIMULATION",
        execution_authority: "BLOCKED", execution_deferred: true, data_mode: "LIVE_OBSERVATIONAL" },
      session: { label: "REGULAR", trading_day: true, session_date: "2026-11-24", minutes_to_close: 96 },
      provider: { state: "CONNECTED_DEGRADED", reasons: [] },
      risk: { valuation_quality: "CURRENT", equity_minor: 10025850, day_pnl_minor: 40, exposure_minor: 1241,
        max_aggregate_exposure_minor: 2500000, open_positions: 0, max_open_positions: 16 },
      engine: { state: "UNAVAILABLE", reason: "LOCAL_RUNTIME_ARCHIVE_NOT_FOUND" },
      armed: true, desired_state: "RUNNING", liveness: { worker_alive: true }, positions: [], universe: null,
    } as unknown as PaperAutomationStatus;
    mocks.automationReport.data = {
      fills: { count: 2 }, outcomes: { realized_pnl_minor: 125 }, portfolio: { total_pnl_minor: 250 },
      generated_at: "2026-11-24T19:30:00Z",
      time_context: { market_event_time_ns: { oldest: 1, newest: 1 }, market_receive_time_ns: { oldest: 2, newest: 2 },
        market_available_time_ns: { oldest: 3, newest: 3 }, portfolio_valuation_time_ns: 4,
        controller_last_cycle_completed_at: "2026-11-24T19:29:00Z", report_generated_at: "2026-11-24T19:30:00Z",
        ui_refresh_time_ns: null, semantics: "TEST" },
    } as unknown as PaperAutomationReport;
    renderPage();
    expect(screen.getByRole("heading", { name: "Trader status" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Stock discovery" })).toHaveAttribute("href", "/screener");
    expect(screen.getAllByText("PAPER_EXECUTION_ENVIRONMENT_DISABLED").length).toBeGreaterThan(0);
    expect(screen.getByText(/Paper execution is disabled in the installed environment/)).toBeInTheDocument();
    expect(screen.getByText("LOCAL_RUNTIME_ARCHIVE_NOT_FOUND")).toBeInTheDocument();
    expect(screen.getByText("The pinned local runtime trust archive is missing.")).toBeInTheDocument();
    expect(screen.getByText("Not authorized")).toBeInTheDocument();
    expect(screen.getByText("No open simulated positions.")).toBeInTheDocument();
  });

  it("shows autonomous activity only from recorded decisions linked to controller intents", () => {
    mocks.automationStatus.data = {
      status: "RUNNING", status_label: "Running", armed: true, desired_state: "RUNNING",
      liveness: { worker_alive: true }, positions: [],
      recent_intents: [{
        intent_id: "i-1", decision_id: "d-1", instrument_id: "AAPL", action: "ENTER", state: "FILLED",
        reason_codes: ["THESIS_ACTIVE"], filled_quantity: 6, fill_price_minor: 15000,
        order_id: "o-1", order_state: "FILLED", latest_order_state: "FILLED", updated_at: "2026-11-24T19:29:00Z",
      }],
    } as unknown as PaperAutomationStatus;
    mocks.automationReport.data = {
      fills: { count: 1 }, outcomes: { realized_pnl_minor: 0 }, portfolio: { total_pnl_minor: 0 },
      generated_at: "2026-11-24T19:29:00Z",
      recent_decisions: [{
        decision_id: "d-1", instrument_id: "AAPL", action_state: "ENTER", previous_state: null,
        decision_time: "2026-11-24T19:29:00Z", evaluated_at: "2026-11-24T19:29:00Z", direction: "LONG",
        rationale: "Recorded entry rationale.", reason_codes: ["BOUNDED_PROPOSAL_ACCEPTED"], blocker_codes: [],
        execution_readiness: "PREVIEW_ALLOWED", risk_decision_ref: null, evidence_snapshot_id: "AS-1", opportunity_id: "OPP-1",
        position: { state: "FLAT", quantity: 0, source: "PAPER_LEDGER", snapshot_at: "2026-11-24T19:29:00Z" },
        inference: { provider_id: "fixture", model_id: "controlled", runtime: "LOCAL_MODEL", simulated: true,
          error_code: null, error_message: null },
        evidence: { sufficient: true, missing: [], current_market_evidence: [], reference_evidence: [] },
        conditions: [],
      }],
      intent_trades: [],
    } as unknown as PaperAutomationReport;
    renderPage();
    expect(screen.getByRole("heading", { name: "Autonomous activity" })).toBeInTheDocument();
    expect(screen.getByText("AAPL", { selector: "strong" })).toBeInTheDocument();
    expect(screen.getByText("Enter a position")).toBeVisible();
    expect(screen.getByText("6 @ $150.00 · simulated fill")).toBeVisible();
    expect(screen.getByText("Thesis active", { exact: true })).not.toBeVisible();
    expect(screen.getByText("d-1")).not.toBeVisible();
  });

  it("does not present retained query data as current after a refetch error", () => {
    mocks.automationStatus.data = { status: "RUNNING", status_label: "Stale running status" } as unknown as PaperAutomationStatus;
    mocks.automationStatus.isError = true;
    mocks.automationReport.data = { generated_at: "2026-11-24T19:30:00Z" } as unknown as PaperAutomationReport;
    mocks.automationReport.isError = true;
    renderPage();
    expect(screen.getAllByRole("alert").map((node) => node.textContent).join(" ")).toContain("Trader status is unavailable");
    expect(screen.queryByText("Stale running status")).not.toBeInTheDocument();
    expect(screen.getByText("Positions unavailable.")).toBeInTheDocument();
    expect(screen.getByText(/Report unavailable/)).toBeInTheDocument();
  });

  it("selects the highest-priority instrument candidate and keeps research-only items available", () => {
    renderPage();
    expect(screen.getByRole("radio", { name: /BIYA candidate/ })).toBeChecked();
    expect(screen.getByText("Macro review").closest("article")).toHaveTextContent("Research only");
    expect(screen.getByRole("button", { name: "Explain Macro review" })).toBeEnabled();
  });

  it("requires an explicit candidate choice for replay portfolios", () => {
    renderPage({ portfolio: paperPortfolio() });
    const candidate = screen.getByRole("radio", { name: /BIYA candidate/ });
    expect(candidate).not.toBeChecked();
    expect(screen.getByRole("heading", { name: "No candidate selected" })).toBeInTheDocument();
    fireEvent.click(candidate);
    expect(candidate).toBeChecked();
    expect(screen.getByRole("heading", { name: "BIYA" })).toBeInTheDocument();
  });

  it("starts with neutral direction, empty quantity, and Preview disabled", () => {
    renderPage();
    expect(screen.getByRole("radio", { name: "BUY" })).not.toBeChecked();
    expect(screen.getByRole("radio", { name: "SELL" })).not.toBeChecked();
    expect(screen.getByRole("spinbutton", { name: "Quantity" })).toHaveValue(null);
    expect(screen.getByRole("button", { name: "Preview order" })).toBeDisabled();
  });

  it("enables Preview only with global permission and current Paper authority", () => {
    const deniedProps = pageProps({ paperActionsPermitted: false });
    const view = render(<MemoryRouter><PaperNowPage {...deniedProps} /></MemoryRouter>);
    completeDraft();
    expect(screen.getByRole("button", { name: "Preview order" })).toBeDisabled();

    const invalidAuthority = pageProps({ portfolio: paperPortfolio({ account: { execution_authority: "NONE" } }) });
    view.rerender(<MemoryRouter><PaperNowPage {...invalidAuthority} /></MemoryRouter>);
    expect(screen.getByRole("button", { name: "Preview order" })).toBeDisabled();

    view.rerender(<MemoryRouter><PaperNowPage {...pageProps()} /></MemoryRouter>);
    expect(screen.getByRole("button", { name: "Preview order" })).toBeEnabled();
  });

  it("previews an explicit MARKET request with a fresh shared attempt key", async () => {
    mocks.previewPaperOrder.mockResolvedValueOnce(previewResponse());
    renderPage();
    completeDraft();
    fireEvent.click(screen.getByRole("button", { name: "Preview order" }));

    await waitFor(() => expect(mocks.previewPaperOrder).toHaveBeenCalledTimes(1));
    const request = mocks.previewPaperOrder.mock.calls[0][0];
    expect(request).toMatchObject({ side: "BUY", quantity: 10, order_type: "MARKET", instrument_id: "BIYA", symbol: "BIYA" });
    expect(request.client_order_id).toMatch(/^paper-now-/);
    expect(request.idempotency_key).toBe(request.client_order_id);
  });

  it("shows PASS evidence and emits only the validated draft for workspace revalidation", async () => {
    mocks.previewPaperOrder.mockResolvedValueOnce(previewResponse({
      current_position_shares: 2,
      projected_position_shares: 12,
      current_gross_exposure_shares: 20,
      estimated_gross_exposure_shares: 30,
      risk_limits: { max_order_shares: 100, max_position_shares: 500, max_open_orders: 5 },
      risk_utilization: { position: "2.4%" },
      quality_state: "CURRENT",
      fill_preview_available: true,
      execution_model: "INTERNAL_FILL",
      execution_model_version: "v1",
    }));
    renderPage();
    completeDraft();
    fireEvent.click(screen.getByRole("button", { name: "Preview order" }));

    expect(await screen.findByText(/Current position/)).toBeInTheDocument();
    expect(screen.getByText(/Projected position/)).toBeInTheDocument();
    expect(screen.getByText(/Limits: order 100/)).toBeInTheDocument();
    expect(screen.getByText("2.4%").closest("li")).toHaveTextContent("position");
    expect(screen.getByText(/Quality CURRENT/)).toBeInTheDocument();
    expect(screen.getByText(/Model INTERNAL_FILL · v1/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Open workspace and revalidate" }));
    expect(await screen.findByTestId("workspace-draft")).toBeInTheDocument();
  });

  it("shows BLOCKED preview reasons while still offering workspace handoff", async () => {
    mocks.previewPaperOrder.mockResolvedValueOnce(previewResponse({ risk_status: "BLOCKED", decision: "BLOCK", reason_codes: ["POSITION_LIMIT"] }));
    renderPage();
    completeDraft();
    expect(screen.getByRole("button", { name: "Open workspace and revalidate" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Preview order" }));
    expect(await screen.findByText(/POSITION_LIMIT/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open workspace and revalidate" })).toBeInTheDocument();
  });

  it("invalidates a PASS immediately when the draft changes", async () => {
    mocks.previewPaperOrder.mockResolvedValueOnce(previewResponse());
    renderPage();
    completeDraft();
    fireEvent.click(screen.getByRole("button", { name: "Preview order" }));
    expect(await screen.findByRole("button", { name: "Open workspace and revalidate" })).toBeInTheDocument();
    fireEvent.change(screen.getByRole("spinbutton", { name: "Quantity" }), { target: { value: "11" } });
    expect(screen.getByRole("button", { name: "Open workspace and revalidate" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Preview result" })).not.toBeInTheDocument();
  });

  it("ignores a stale preview response after a newer draft is confirmed", async () => {
    let resolveFirst!: (value: PaperOrderPreviewResponse) => void;
    let resolveSecond!: (value: PaperOrderPreviewResponse) => void;
    mocks.previewPaperOrder
      .mockReturnValueOnce(new Promise((resolve) => { resolveFirst = resolve; }))
      .mockReturnValueOnce(new Promise((resolve) => { resolveSecond = resolve; }));
    renderPage();
    completeDraft("10");
    fireEvent.click(screen.getByRole("button", { name: "Preview order" }));
    fireEvent.change(screen.getByRole("spinbutton", { name: "Quantity" }), { target: { value: "11" } });
    fireEvent.click(screen.getByRole("button", { name: "Preview order" }));

    await act(async () => { resolveSecond(previewResponse({ projected_position_shares: 11 })); });
    expect(await screen.findByText("11 sh")).toBeInTheDocument();
    await act(async () => { resolveFirst(previewResponse({ projected_position_shares: 10 })); });
    expect(screen.queryByText("10 sh")).not.toBeInTheDocument();
    expect(screen.getByText("11 sh")).toBeInTheDocument();
  });

  it("ignores a stale preview after the draft changes away and back", async () => {
    let resolvePreview!: (value: PaperOrderPreviewResponse) => void;
    mocks.previewPaperOrder.mockReturnValueOnce(new Promise((resolve) => { resolvePreview = resolve; }));
    renderPage();
    completeDraft("10");
    fireEvent.click(screen.getByRole("button", { name: "Preview order" }));
    fireEvent.click(screen.getByRole("radio", { name: /NVDA candidate/ }));
    fireEvent.click(screen.getByRole("radio", { name: /BIYA candidate/ }));

    await act(async () => { resolvePreview(previewResponse({ projected_position_shares: 10 })); });

    expect(screen.queryByRole("heading", { name: "Preview result" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open workspace and revalidate" })).toBeInTheDocument();
  });

  it("withdraws continuation when current Paper authority is revoked after PASS", async () => {
    mocks.previewPaperOrder.mockResolvedValueOnce(previewResponse());
    const props = pageProps();
    const view = render(<MemoryRouter><PaperNowPage {...props} /></MemoryRouter>);
    completeDraft();
    fireEvent.click(screen.getByRole("button", { name: "Preview order" }));
    expect(await screen.findByRole("button", { name: "Open workspace and revalidate" })).toBeInTheDocument();

    view.rerender(<MemoryRouter><PaperNowPage {...props} portfolio={paperPortfolio({ account: { execution_authority: "NONE" } })} /></MemoryRouter>);

    expect(screen.queryByRole("button", { name: "Open workspace and revalidate" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Preview order" })).toBeDisabled();
  });

  it("preserves the draft and offers Retry after preview failure", async () => {
    mocks.previewPaperOrder.mockRejectedValueOnce(new Error("offline"));
    renderPage();
    completeDraft("17");
    fireEvent.click(screen.getByRole("button", { name: "Preview order" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Preview failed");
    expect(screen.getByRole("radio", { name: "BUY" })).toBeChecked();
    expect(screen.getByRole("spinbutton", { name: "Quantity" })).toHaveValue(17);
    expect(screen.getByRole("button", { name: "Retry preview" })).toBeEnabled();
  });

  it("surfaces API error_category on classified preview failure", async () => {
    mocks.previewPaperOrder.mockRejectedValueOnce(
      new ApiRequestError({
        error: "Account is unknown",
        reason_code: "OPERATIONAL_ACCOUNT_UNKNOWN",
        error_category: "ACCOUNT_UNAVAILABLE",
      }),
    );
    renderPage();
    completeDraft("17");
    fireEvent.click(screen.getByRole("button", { name: "Preview order" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "ACCOUNT_UNAVAILABLE: OPERATIONAL_ACCOUNT_UNKNOWN: Account is unknown",
    );
  });

  it("contains no submission, cancellation, or session mutation controls", () => {
    renderPage();
    for (const name of ["Submit", "Cancel order", "Open session", "Close session", "Archive session", "New Paper Session"]) {
      expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
    }
  });
});

describe("Paper Command visual accessibility contract", () => {
  it("defines the Decision Canvas layout and accessibility media rules", () => {
    expect(paperNowCss).toContain("grid-template-columns: minmax(260px, 0.9fr) minmax(340px, 1.35fr) minmax(250px, 0.8fr)");
    expect(paperNowCss).toContain("min-height: 44px");
    expect(paperNowCss).toContain(".paper-now-page a { display: inline-flex");
    expect(paperNowCss).toContain(".paper-preview-result h3:focus { outline: 3px solid var(--paper-accent)");
    expect(paperNowCss).toContain(":focus-visible");
    expect(paperNowCss).toContain("@media (max-width: 1024px)");
    expect(paperNowCss).toContain("@media (max-width: 720px)");
    expect(paperNowCss).toContain("@media (prefers-reduced-motion: reduce)");
    expect(paperNowCss).toContain("@media (forced-colors: active)");
  });
});
