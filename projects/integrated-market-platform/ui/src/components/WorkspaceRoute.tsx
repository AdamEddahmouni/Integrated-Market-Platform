import { useEffect, useRef } from "react";
import { Navigate, useLocation, useNavigate, useNavigationType, useParams } from "react-router-dom";
import { ADMITTED_REPLAY_INSTRUMENT_ID } from "../api/client";
import { decodeInstrumentRouteParam, matchesInstrumentIdentity } from "../api/instrumentIdentity";
import { useContextQuery, useInstrumentQuery, useInstrumentSelectorQuery, useWorkspaceEvidenceQuery, useWorkspaceSqueezeQuery } from "../api/hooks";
import { ModeWorkspacePage } from "./ModeWorkspacePage";
import { EmptyState, ErrorState } from "./imp-ui/FeedbackStates";
import type { Mode } from "./mode-session/types";
import { parsePaperOrderDraft, type PaperOrderDraft } from "./paper-now/paperOrderDraft";
import { LoadingState } from "./shared/LoadingState";
import { InvestigationPanel } from "./workspace/InvestigationPanel";

type Props = {
  mode: Mode;
  paperActionsPermitted: boolean;
  onScrub: (index: number) => void;
  onExplain: (ref: string) => void;
  onInspect: (ref: string) => void;
  onOpenSqueezeHistory?: (symbol: string) => void;
  cursorIndex: number;
  maxIndex: number;
};

export function WorkspaceRoute({
  mode,
  paperActionsPermitted,
  onScrub,
  onExplain,
  onInspect,
  onOpenSqueezeHistory,
  cursorIndex,
  maxIndex,
}: Props) {
  const { symbol } = useParams<{ symbol: string }>();
  const instrumentId = symbol ? decodeInstrumentRouteParam(symbol) : "";
  const location = useLocation();
  const navigate = useNavigate();
  const navigationType = useNavigationType();
  const handoff = useRef<{ instrumentId: string; token: string; draft?: PaperOrderDraft } | null>(null);
  if (
    handoff.current?.instrumentId !== instrumentId ||
    (navigationType === "PUSH" && handoff.current?.token !== location.key)
  ) {
    handoff.current = {
      instrumentId,
      token: location.key,
      draft: navigationType === "PUSH" ? parsePaperOrderDraft(location.state, instrumentId) : undefined,
    };
  }
  const initialPaperOrderDraft = handoff.current.draft;
  const replayChartAvailable = instrumentId === ADMITTED_REPLAY_INSTRUMENT_ID;

  useEffect(() => {
    if (location.state !== null) navigate(location.pathname, { replace: true, state: null });
  }, [location.pathname, location.state, navigate]);

  const context = useContextQuery();
  const symbolKey = instrumentId.toUpperCase();
  const inScope = !context.isError && context.data?.scope_symbols?.some((item) => item.toUpperCase() === symbolKey);
  const lookup = useInstrumentSelectorQuery(instrumentId, !inScope);
  const catalogMatch = !lookup.isError && lookup.data?.results.some((item) => matchesInstrumentIdentity(instrumentId, item));
  const evidence = useWorkspaceEvidenceQuery(instrumentId, !inScope && !catalogMatch && !lookup.isLoading && !lookup.isError);
  // The projection has placeholder lanes for every requested string. Only a
  // sourced, timestamped observation about this instrument can establish identity.
  const observation = !evidence.isError && evidence.data?.instrument.toUpperCase() === symbolKey &&
    evidence.data.lanes.some((lane) => lane.instrument.toUpperCase() === symbolKey &&
      (lane.quality === "PASS" || lane.quality === "GOOD") &&
      Boolean(lane.as_of && lane.sources?.length));
  const resolved = Boolean(inScope || catalogMatch || observation);
  const instrumentQuery = useInstrumentQuery(instrumentId, resolved && replayChartAvailable);
  const squeezeQuery = useWorkspaceSqueezeQuery(instrumentId, "frozen", resolved);

  if (!instrumentId) return <Navigate to="/workspace" replace />;

  if (!resolved) {
    if (context.isLoading || lookup.isLoading || evidence.isLoading) return <LoadingState label="Checking instrument…" />;
    if (lookup.isError || evidence.isError || context.isError) {
      return <ErrorState title="Instrument could not be verified" onRetry={() => {
        if (context.isError) void context.refetch();
        if (lookup.isError) void lookup.refetch();
        if (evidence.isError) void evidence.refetch();
      }} />;
    }
    return <EmptyState title="No instrument in this source" reason={`The backend did not resolve ${instrumentId}.`} className="workspace-unknown-instrument" />;
  }

  if (replayChartAvailable && instrumentQuery.isLoading) {
    return <LoadingState label="Loading instrument…" />;
  }
  if (replayChartAvailable && (instrumentQuery.error || !instrumentQuery.data)) {
    return (
      <ErrorState title={`Instrument overview unavailable for ${instrumentId}`} onRetry={() => void instrumentQuery.refetch()} />
    );
  }

  return (
    <>
    <InvestigationPanel instrumentId={instrumentId} mode={mode} />
    <ModeWorkspacePage
      key={`${instrumentId}:${handoff.current.token}`}
      mode={mode}
      paperActionsPermitted={paperActionsPermitted}
      initialPaperOrderDraft={initialPaperOrderDraft}
      instrumentId={instrumentId}
      bars={instrumentQuery.data?.bars ?? []}
      features={instrumentQuery.data?.features ?? []}
      squeeze={squeezeQuery.data ?? null}
      squeezeLoading={squeezeQuery.isLoading}
      squeezeError={squeezeQuery.isError}
      onRetrySqueeze={() => void squeezeQuery.refetch()}
      replayChartAvailable={replayChartAvailable}
      cursorIndex={cursorIndex}
      maxIndex={
        replayChartAvailable && instrumentQuery.data
          ? Math.max(maxIndex, instrumentQuery.data.bars.length - 1)
          : maxIndex
      }
      onScrub={onScrub}
      onExplain={onExplain}
      onInspect={onInspect}
      onOpenSqueezeHistory={onOpenSqueezeHistory}
    />
    </>
  );
}
