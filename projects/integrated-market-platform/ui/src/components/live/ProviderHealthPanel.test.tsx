import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ProviderHealthPanel } from "./ProviderHealthPanel";

const healthMock = vi.hoisted(() => ({
  isLoading: false,
  isError: false,
  data: undefined as Record<string, unknown> | undefined,
  refetch: vi.fn(),
}));
const contextMock = vi.hoisted(() => ({ data: undefined as Record<string, unknown> | undefined, isError: false }));
const paperMock = vi.hoisted(() => vi.fn());

vi.mock("../../api/hooks", () => ({
  useProviderHealthQuery: () => healthMock,
  useContextQuery: () => contextMock,
  usePaperAutomationStatusQuery: paperMock,
  useReplaySessionQuery: (enabled: boolean) => ({
    data: enabled ? { instrument_id: "BIYA", cursor_index: 2, event_count: 5 } : undefined,
    isError: false,
  }),
}));

const connectedHealth = {
  available: true,
  lifecycle: {
    connection_state: "CONNECTED",
    provider_role: "MARKET_DATA",
    entitlement_state: "PROBE_VERIFIED",
    reconnect_count: 1,
    execution_use: "DISPLAY_ONLY",
    sdk_version: "10.10.7008",
    provider_generation_id: 2,
  },
  quota: { active_count: 2, max_quota: 100 },
  metrics: { events_admitted: 42 },
  provider_summary: {
    provider: "MOOMOO",
    quote_entitlement: true,
    event_lag_ms_p50: 12,
    event_lag_ms_p95: 45,
    dropped: 0,
  },
};

function renderPanel() {
  const client = new QueryClient();
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <ProviderHealthPanel />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("ProviderHealthPanel", () => {
  beforeEach(() => {
    healthMock.isLoading = false;
    healthMock.isError = false;
    healthMock.data = connectedHealth;
    healthMock.refetch.mockReset();
    contextMock.data = undefined;
    paperMock.mockReset();
    paperMock.mockReturnValue({ isPending: false, isError: false });
  });

  it("shows live provider diagnostics", () => {
    renderPanel();
    expect(screen.getByText(/MOOMOO · CONNECTED/)).toBeInTheDocument();
    expect(screen.getByText(/DISPLAY_ONLY/)).toBeInTheDocument();
    expect(screen.getByText(/Generation/)).toBeInTheDocument();
    expect(paperMock).toHaveBeenCalledWith(false);
  });

  it("shows the controller's quote subscriptions and refusals in Paper Diagnostics", () => {
    contextMock.data = { as_of_context: { execution_authority: "PAPER_ONLY", execution_mode: "INTERNAL_SIMULATION" } };
    paperMock.mockReturnValue({ isPending: false, isError: false, data: { candidate_quotes: [
      { universe: "US_EQUITIES", instrument_id: "SPY", state: "SUBSCRIBED", role: "FEED_REFERENCE" },
      { universe: "CRYPTO", state: "REFUSED", reason: "CRYPTO_RUNTIME_UNAVAILABLE" },
    ] } });
    renderPanel();
    expect(paperMock).toHaveBeenCalledWith(true);
    expect(screen.getByText("US Equities · SPY · Feed reference · Subscribed")).toBeInTheDocument();
    expect(screen.getByText("Crypto · Refused · CRYPTO_RUNTIME_UNAVAILABLE")).toBeInTheDocument();
  });

  it("shows a loading status instead of treating an in-flight request as Live disabled", () => {
    healthMock.isLoading = true;
    healthMock.data = undefined;
    renderPanel();
    expect(screen.getByRole("status")).toHaveTextContent(/loading provider diagnostics/i);
    expect(screen.queryByText(/live observational mode disabled/i)).not.toBeInTheDocument();
  });

  it("shows a retryable error when the health request fails", () => {
    healthMock.isError = true;
    healthMock.data = undefined;
    renderPanel();
    expect(screen.getByRole("alert")).toHaveTextContent(/could not be loaded/i);
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });

  it("states Live observational disabled only after a successful unavailable payload", () => {
    healthMock.data = { available: false, reason: "IMP_LIVE_OBSERVATIONAL not enabled" };
    renderPanel();
    expect(screen.getByRole("heading", { name: "Provider diagnostics" })).toBeInTheDocument();
    expect(screen.getByText("IMP_LIVE_OBSERVATIONAL not enabled")).toBeInTheDocument();
  });

  it("shows replay-store facts and marks live provider checks as unprobed", () => {
    healthMock.data = { available: false, data_mode: "FIXTURE_REPLAY", reason: "Replay does not probe live providers" };
    renderPanel();
    expect(screen.getByText("Loaded · BIYA")).toBeInTheDocument();
    expect(screen.getByText("Event 3 of 5")).toBeInTheDocument();
    expect(screen.getAllByText("Not probed in replay")).toHaveLength(2);
  });

  it("surfaces reconnecting state, generation, last error, and reconnect count", () => {
    healthMock.data = {
      available: true,
      lifecycle: {
        connection_state: "RECONNECTING",
        provider_role: "MARKET_DATA",
        execution_use: "DISPLAY_ONLY",
        reconnect_count: 4,
        provider_generation_id: 9,
        last_error: "OPEND_UNAVAILABLE",
      },
      quota: { active_count: 0, max_quota: 100 },
      provider_summary: { provider: "MOOMOO" },
    };
    renderPanel();
    expect(screen.getByText(/MOOMOO · RECONNECTING/)).toBeInTheDocument();
    expect(screen.getByText("4")).toBeInTheDocument();
    expect(screen.getByText("9")).toBeInTheDocument();
    expect(screen.getByText("OPEND_UNAVAILABLE")).toBeInTheDocument();
    expect(screen.queryByText(/live observational mode disabled/i)).not.toBeInTheDocument();
  });
});
