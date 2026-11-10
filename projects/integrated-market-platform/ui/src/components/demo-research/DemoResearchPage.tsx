import { CompactModeNote } from "../shared/CompactModeNote";
import { PageHeader } from "../shared/PageHeader";
import { ResearchSurface } from "../research-shared/ResearchSurface";
import type { ResearchSectionKey } from "../research-shared/researchPresentation";

type Props = {
  section: ResearchSectionKey;
};

export function DemoResearchPage({ section }: Props) {
  return (
    <section className="page research-page demo-research-page">
      <PageHeader
        eyebrow="Demo · Historical research"
        title="Research"
        subtitle="Navigate a claim from source through strategy, evidence, conflict, and implementation. Research never grants trade authority."
        meta={<span className="demo-state-badge">Read-only research</span>}
      />

      <CompactModeNote>Demo is exploration only. Research never grants execution authority.</CompactModeNote>

      <ResearchSurface mode="DEMO" section={section} />
    </section>
  );
}
