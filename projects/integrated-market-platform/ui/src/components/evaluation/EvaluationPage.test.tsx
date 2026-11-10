import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import EvaluationPage, { EvaluationView } from "./EvaluationPage";
import fixture from "./evaluationFixture.json";
import { EvaluationSummarySchema } from "../../api/prospectiveEvaluation";
import { queryKeys } from "../../api/hooks";

describe("Outcome evaluation", () => {
  it("defaults a fixture session to the Fixture cohort and shows an empty account state", () => {
    const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false } } });
    client.setQueryData(queryKeys.context, { as_of_context: { data_mode: "FIXTURE_REPLAY" } });
    client.setQueryData(queryKeys.demoPortfolio, { account: null });
    render(<QueryClientProvider client={client}><MemoryRouter><EvaluationPage mode="DEMO" /></MemoryRouter></QueryClientProvider>);
    expect(screen.getByRole("link", { name: "Back to Portfolio" })).toHaveAttribute("href", "/portfolio");
    expect(screen.getByRole("combobox", { name: "Evidence cohort" })).toHaveValue("FIXTURE");
    expect(screen.getByRole("option", { name: "Fixture" })).toBeInTheDocument();
    expect(screen.queryByText("Loading evaluation…")).not.toBeInTheDocument();
  });

  it("explains why a fixture account without an experiment has no projection", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false } } });
    client.setQueryData(queryKeys.context, { as_of_context: { data_mode: "FIXTURE_REPLAY" } });
    client.setQueryData(queryKeys.demoPortfolio, { account: { paper_account_id: "fixture-account" } });
    render(<QueryClientProvider client={client}><MemoryRouter><EvaluationPage mode="DEMO" /></MemoryRouter></QueryClientProvider>);
    expect(screen.getByText("This projection requires a Paper experiment.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Refresh projection" })).toBeDisabled();
    await waitFor(() => expect(client.getQueryCache().find({ queryKey: ["evaluation"], exact: false })?.state.fetchStatus).toBe("idle"));
    expect(client.getQueryCache().find({ queryKey: ["evaluation"], exact: false })?.state.status).toBe("pending");
  });
  it("shows class, cutoff, N, costs and low-sample limits", () => {
    render(<MemoryRouter><EvaluationView report={EvaluationSummarySchema.parse(fixture)} records={fixture.inputs.records} onDetail={vi.fn()} /></MemoryRouter>);
    expect(screen.getByText("SOFTWARE_CONTROLLED", {selector:"strong"})).toBeInTheDocument();
    expect(screen.getByText(/Insufficient sample for strong performance conclusions/, {selector:"p"})).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Weekly Paper results" })).toBeInTheDocument();
    expect(screen.getByText("Expectancy / completed trade")).toBeInTheDocument();
    expect(screen.getByText("Explicit costs")).toBeInTheDocument();
    expect(screen.getByText(fixture.cutoff, {selector:"time"})).toBeInTheDocument();
  });
  it("changes segment N and opens a record without execution", () => {
    const detail=vi.fn();
    render(<MemoryRouter><EvaluationView report={EvaluationSummarySchema.parse(fixture)} records={fixture.inputs.records} onDetail={detail} /></MemoryRouter>);
    fireEvent.change(screen.getByLabelText("Group by"),{target:{value:"model"}});
    expect(screen.getByRole("table",{name:"Segment comparison"})).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole("button",{name:/Inspect/})[0]);
    expect(detail).toHaveBeenCalledOnce();
    expect(screen.queryByRole("button",{name:/Submit|Promote|Activate/})).not.toBeInTheDocument();
  });
});
