import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../../api/hooks", () => ({
  useContextQuery: () => ({
    data: {
      as_of_context: { data_mode: "FIXTURE_REPLAY", data_provider: "INTERNAL" },
      quality_summary: { state: "GOOD" },
    },
  }),
  useWorkspaceEvidenceQuery: () => ({ data: undefined, isLoading: false }),
}));
vi.mock("../charts/WorkspacePriceChart", () => ({ WorkspacePriceChart: () => null }));
vi.mock("../squeeze/SqueezeWorkspacePanel", () => ({
  SqueezeWorkspacePanel: () => <div data-testid="squeeze-panel" />,
}));
vi.mock("../live/LiveMarketPanel", () => ({ LiveMarketPanel: () => null }));
vi.mock("../workspace/WhatMattersNowPanel", () => ({ WhatMattersNowPanel: () => null }));
vi.mock("../workspace/WorkspaceEvidenceDrawer", () => ({ WorkspaceEvidenceDrawer: () => null }));

import { WorkspaceObservability } from "./WorkspaceObservability";

function renderWorkspace(instrumentId: string) {
  return render(
    <MemoryRouter>
      <WorkspaceObservability
        instrumentId={instrumentId}
        bars={[]}
        features={[]}
        squeeze={null}
        replayChartAvailable={false}
        onScrub={() => undefined}
        cursorIndex={0}
        maxIndex={0}
      />
    </MemoryRouter>,
  );
}

describe("WorkspaceObservability (QA-007)", () => {
  const fetchSpy = vi.fn(async () => new Response("{}", { status: 200 }));

  beforeEach(() => {
    fetchSpy.mockClear();
    vi.stubGlobal("fetch", fetchSpy);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("never issues a mutating request when a Workspace mounts or its instrument changes", () => {
    const view = renderWorkspace("BIYA");
    expect(screen.getByTestId("squeeze-panel")).toBeInTheDocument();
    view.rerender(
      <MemoryRouter>
        <WorkspaceObservability
          instrumentId="ZZZNOTREAL"
          bars={[]}
          features={[]}
          squeeze={null}
          replayChartAvailable={false}
          onScrub={() => undefined}
          cursorIndex={0}
          maxIndex={0}
        />
      </MemoryRouter>,
    );
    const mutating = fetchSpy.mock.calls.filter(([, init]) => {
      const method = String((init as RequestInit | undefined)?.method ?? "GET").toUpperCase();
      return method !== "GET";
    });
    expect(mutating).toEqual([]);
    expect(fetchSpy.mock.calls.some(([url]) => String(url).includes("/operator/workspace"))).toBe(false);
  });
});
