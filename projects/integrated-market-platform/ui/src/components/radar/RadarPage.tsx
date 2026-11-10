import { useNavigate, useSearchParams } from "react-router-dom";
import type { AttentionItem } from "../../api/client";
import { useContextQuery, usePaperPortfolioQuery } from "../../api/hooks";
import { workspacePathForInstrument } from "../../api/instrumentIdentity";
import type { OpportunityReviewRow } from "../../api/opportunityClient";
import { PageHeader } from "../shared/PageHeader";
import type { Mode } from "../mode-session/types";
import { createWatchedOpportunityPaperOrderDraft } from "../paper-now/paperOrderDraft";
import { canPreviewOpportunityInPaper } from "../opportunity/opportunityPresentation";
import { RadarOpportunitiesPanel } from "./RadarOpportunitiesPanel";

export type RadarPageProps = {
  mode: Mode;
  /** From `canUsePaperActions` at the shell — authority-gated, not mode-only. */
  paperActionsPermitted?: boolean;
  persistSelection?: boolean;
  onExplain: (item: AttentionItem) => void;
  onInspect: (item: AttentionItem) => void;
  onOpenWorkspace: (item: AttentionItem) => void;
};

const CONTROLLED_REPLAY_ACCOUNT_ID = "controlled-replay-operator";

const MODE_COPY: Record<
  Mode,
  { eyebrow: string; subtitle: string; restriction?: { title: string; body: string } }
> = {
  DEMO: {
    eyebrow: "Demo replay",
    subtitle:
      "Inspect the ranked opportunity queue on recorded data. Everything here is read-only.",
    restriction: {
      title: "Demo is exploration only.",
      body: "Opportunity Watch and Dismiss are unavailable. Switch to Paper mode for learning acks.",
    },
  },
  PAPER: {
    eyebrow: "Paper trading",
    subtitle:
      "Ranked opportunities from the Opportunity Engine. Promote candidates into workspace lanes for paper simulation review.",
  },
  LIVE: {
    eyebrow: "Live observation",
    subtitle:
      "Read-only monitor over the opportunity queue. Live mode has no opportunity engine and no execution authority.",
    restriction: {
      title: "Live is read-only here.",
      body: "Watch and Dismiss are hidden. Use the Main Screener and workspace evidence to investigate instruments.",
    },
  },
};

const CONTROLLED_REPLAY_COPY = {
  eyebrow: "Controlled replay",
  subtitle:
    "Deterministic CONTROLLED_REPLAY scenarios through the real ingest → OE → Radar path. Watch and Dismiss persist learning records; never Live market data or Live trading authority.",
  restriction: {
    title: "CONTROLLED REPLAY · NOT LIVE MARKET DATA",
    body: "Watch/Dismiss exercise DecisionTrace and TradeReview only. No broker order submission. Reset with: python tools/imp.py controlled-replay reset",
  },
};

/**
 * Radar — the canonical discovery queue (find → rank → investigate).
 * Opportunities: ranked OE queue + selected opportunity detail.
 * Mode honesty: Demo read-only, Paper full discovery mutations, Live
 * read-only monitor. Controlled replay (backend flag) enables Watch/Dismiss
 * learning acks without Paper or Live authority. No surface implies real-money action.
 */
export function RadarPage({
  mode,
  paperActionsPermitted = false,
  persistSelection = true,
  onExplain,
  onInspect,
  onOpenWorkspace,
}: RadarPageProps) {
  const navigate = useNavigate();
  const contextQuery = useContextQuery();
  const asOf = contextQuery.data?.as_of_context as
    | { controlled_replay?: boolean; evidence_class?: string }
    | undefined;
  const controlledReplay =
    Boolean(asOf?.controlled_replay) ||
    String(asOf?.evidence_class ?? "").toUpperCase() === "CONTROLLED_REPLAY";
  const copy = controlledReplay ? CONTROLLED_REPLAY_COPY : MODE_COPY[mode];
  const paper = mode === "PAPER";
  const paperActions = (paper && paperActionsPermitted) || controlledReplay;
  const portfolioQuery = usePaperPortfolioQuery("PAPER", paper && paperActionsPermitted);
  const paperAccountId = controlledReplay
    ? CONTROLLED_REPLAY_ACCOUNT_ID
    : paper && paperActionsPermitted
      ? portfolioQuery.data?.account.paper_account_id
      : undefined;
  /** Real Paper authority only — controlled-replay learning acks are not preview authority. */
  const paperPreviewPermitted = Boolean(
    paper && paperActionsPermitted && portfolioQuery.data?.account.paper_account_id,
  );
  const [searchParams, setSearchParams] = useSearchParams();
  // Deep link from the Command signal→opportunity bridge: `/radar?selected=<id>`
  // preselects the ranked row (and opens the detail sheet on narrow layouts).
  const selectedParam = searchParams.get("selected");
  // Controlled replay allows Watch/Dismiss; other Demo/Live surfaces stay read-only.
  const readOnly = controlledReplay ? false : !paper;

  const handlePreviewInPaper = (row: OpportunityReviewRow) => {
    if (!paperPreviewPermitted || !canPreviewOpportunityInPaper(row)) return;
    const draft = createWatchedOpportunityPaperOrderDraft(row);
    if (!draft) return;
    navigate(workspacePathForInstrument(draft.instrumentId), { state: draft });
  };

  return (
    <section
      className="page imp-radar-page"
      data-mode={mode}
      data-controlled-replay={controlledReplay ? "1" : "0"}
    >
      <PageHeader eyebrow={copy.eyebrow} title="Radar" subtitle={copy.subtitle} />

      {copy.restriction ? (
        <aside className="panel mode-restriction-note" role="note">
          <strong>{copy.restriction.title}</strong>
          <p>{copy.restriction.body}</p>
        </aside>
      ) : null}

      <RadarOpportunitiesPanel
        mode={mode}
        readOnly={readOnly}
        paperAccountId={paperAccountId}
        paperActions={paperActions}
        initialSelectedKey={selectedParam}
        onSelectedKey={persistSelection ? (key) => {
          const next = new URLSearchParams(searchParams);
          next.set("selected", key);
          setSearchParams(next, { replace: true });
        } : undefined}
        onExplain={onExplain}
        onInspect={onInspect}
        onOpenWorkspace={onOpenWorkspace}
        onPreviewInPaper={paperPreviewPermitted ? handlePreviewInPaper : undefined}
      />
    </section>
  );
}
