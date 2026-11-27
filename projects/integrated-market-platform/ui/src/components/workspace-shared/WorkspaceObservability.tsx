import { useMemo, useState } from "react";
import {
  ADMITTED_REPLAY_INSTRUMENT_ID,
  FROZEN_DEMO_REFERENCE_SYMBOL,
  type WorkspaceEvidenceLane,
  type WorkspaceSqueezeResponse,
} from "../../api/client";
import { useContextQuery, useWorkspaceEvidenceQuery } from "../../api/hooks";
import { WorkspacePriceChart } from "../charts/WorkspacePriceChart";
import { WorkspaceMarketAnalysis } from "./WorkspaceMarketAnalysis";
import {
  mapWorkspaceBarsToImpRecords,
  type WorkspaceCanonicalBar,
} from "../charts/workspaceImpBarFeed";
import { projectWorkspaceEvidenceMarkers } from "../charts/workspaceSemanticMarkers";
import { SqueezeWorkspacePanel } from "../squeeze/SqueezeWorkspacePanel";
import { WhatMattersNowPanel } from "../workspace/WhatMattersNowPanel";
import { WorkspaceEvidenceDrawer } from "../workspace/WorkspaceEvidenceDrawer";
import { formatDataHealthLabel } from "./workspaceHealth";
import { ErrorState } from "../imp-ui/FeedbackStates";

export type WorkspaceBar = WorkspaceCanonicalBar;

export type WorkspaceObservabilityProps = {
  instrumentId: string;
  bars: WorkspaceBar[];
  features: Array<{ feature_id: string; value: string; epistemic_class: string }>;
  squeeze: WorkspaceSqueezeResponse | null;
  squeezeLoading?: boolean;
  squeezeError?: boolean;
  onRetrySqueeze?: () => void;
  replayChartAvailable: boolean;
  onScrub: (index: number) => void;
  onExplain?: (ref: string) => void;
  onInspect?: (ref: string) => void;
  onOpenSqueezeHistory?: (symbol: string) => void;
  cursorIndex: number;
  maxIndex: number;
};

export function useWorkspaceContext(instrumentId: string) {
  const contextQuery = useContextQuery();
  const evidenceQuery = useWorkspaceEvidenceQuery(instrumentId);
  const context = contextQuery.data;
  const evidence = evidenceQuery.data;
  const controlledProjection = Boolean((context as { controlled_projection?: boolean } | undefined)?.controlled_projection);
  const isLive = context?.as_of_context.data_mode === "LIVE_OBSERVATIONAL" && !controlledProjection;
  const dataLabel = formatDataHealthLabel(context?.as_of_context, controlledProjection);
  const healthState = context?.quality_summary.state ?? "UNKNOWN";

  return {
    contextQuery,
    evidenceQuery,
    context,
    evidence,
    isLive,
    controlledProjection,
    dataLabel,
    healthState,
  };
}

export function WorkspaceObservability({
  instrumentId,
  bars,
  features,
  squeeze,
  squeezeLoading = false,
  squeezeError = false,
  onRetrySqueeze,
  replayChartAvailable,
  onScrub,
  onExplain,
  onInspect,
  onOpenSqueezeHistory,
  cursorIndex,
  maxIndex,
}: WorkspaceObservabilityProps) {
  const [selectedLane, setSelectedLane] = useState<WorkspaceEvidenceLane | null>(null);

  const { evidence, evidenceQuery, isLive, controlledProjection, dataLabel } = useWorkspaceContext(instrumentId);

  const impBars = useMemo(
    () => (replayChartAvailable ? mapWorkspaceBarsToImpRecords(instrumentId, bars) : null),
    [bars, instrumentId, replayChartAvailable],
  );

  const chartMarkers = useMemo(() => {
    if (!impBars || !evidence) return [];
    return projectWorkspaceEvidenceMarkers(evidence.what_matters_now, impBars);
  }, [evidence, impBars]);

  // Opening a Workspace is a read. It never persists a layout record: Demo
  // performs no mutations, Live is observational, and a typed or unknown
  // symbol must not become saved state. This surface has no layout control,
  // so there is nothing to save; a future explicit layout change must go
  // through `api/endpoints.ts`, under Paper authority, for a backend-resolved
  // instrument only.

  return (
    <>
      {controlledProjection || isLive ? <WorkspaceMarketAnalysis instrumentId={instrumentId} enabled /> : null}
      {evidenceQuery.isError ? (
        <ErrorState title="Workspace lane evidence could not be loaded" onRetry={() => void evidenceQuery.refetch()} />
      ) : evidence ? (
        <WhatMattersNowPanel
          instrumentId={instrumentId}
          lanes={evidence.what_matters_now}
          mixSummary={evidence.evidence_mix_summary}
          dataLabel={dataLabel}
          onSelectLane={(lane) => setSelectedLane(lane)}
        />
      ) : evidenceQuery.isLoading ? (
        <p className="muted">Loading lane evidence…</p>
      ) : null}

      {replayChartAvailable ? (
        <>
          <div className="replay-controls">
            <label htmlFor="replay-scrub">
              Replay cursor {cursorIndex + 1} / {maxIndex + 1}
            </label>
            <input
              id="replay-scrub"
              type="range"
              min={0}
              max={maxIndex}
              value={cursorIndex}
              onChange={(event) => onScrub(Number(event.target.value))}
            />
          </div>
          <WorkspacePriceChart
            bars={bars}
            impBars={impBars}
            markers={chartMarkers}
            replayChartAvailable={replayChartAvailable}
          />
          <section className="feature-grid">
            <h2>Derived features</h2>
            <ul>
              {features.map((feature) => (
                <li key={feature.feature_id}>
                  <span className="epistemic">{feature.epistemic_class}</span>
                  <strong>{feature.feature_id}</strong> {feature.value}
                </li>
              ))}
            </ul>
          </section>
        </>
      ) : !isLive && !controlledProjection ? (
        <aside className="capability-panel unavailable workspace-replay-unavailable">
          <h2>Price / Replay</h2>
          <p>UNAVAILABLE — no admitted replay fixture for {instrumentId}.</p>
          <p className="workspace-hint">
            Replay chart is only available for {ADMITTED_REPLAY_INSTRUMENT_ID}. Frozen squeeze evidence is
            available for symbols such as {FROZEN_DEMO_REFERENCE_SYMBOL} — open one from EXPLORE.
          </p>
        </aside>
      ) : null}

      <SqueezeWorkspacePanel
        instrumentId={instrumentId}
        squeeze={squeeze}
        loading={squeezeLoading}
        error={squeezeError}
        onRetry={onRetrySqueeze}
        onExplain={onExplain}
        onInspect={onInspect}
        onOpenHistory={onOpenSqueezeHistory}
        compact
      />

      <WorkspaceEvidenceDrawer
        lane={selectedLane}
        onClose={() => setSelectedLane(null)}
        onExplain={onExplain}
      />
    </>
  );
}
