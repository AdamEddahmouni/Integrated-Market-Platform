import { CompactModeNote } from "../shared/CompactModeNote";
import { Link } from "react-router-dom";
import { PageHeader } from "../shared/PageHeader";
import { ResearchSurface } from "../research-shared/ResearchSurface";
import type { ResearchSectionKey } from "../research-shared/researchPresentation";

type Props = {
  section: ResearchSectionKey;
};

export function LiveResearchPage({ section }: Props) {
  return (
    <section className="page research-page live-research-page">
      <PageHeader
        eyebrow="Live · Read-only observational"
        title="Research"
        subtitle="Research projections remain replay-bound even in Live mode. Follow the claim graph; forward-test and FTEP status stay NOT_EXPOSED here. No trade authority."
        actions={<Link to="/live-canary">Open live canary</Link>}
      />

      <CompactModeNote>Live is read-only here. Research projections use recorded evidence.</CompactModeNote>

      <ResearchSurface mode="LIVE" section={section} />
    </section>
  );
}
