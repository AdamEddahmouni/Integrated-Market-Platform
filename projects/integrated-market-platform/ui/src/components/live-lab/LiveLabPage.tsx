import { CompactModeNote } from "../shared/CompactModeNote";
import { PageHeader } from "../shared/PageHeader";
import { LabSurface } from "../lab-shared/LabSurface";
import type { LabSectionKey } from "../lab-shared/labPresentation";
import "../../styles/lab.css";

type Props = {
  section: LabSectionKey;
};

export function LiveLabPage({ section }: Props) {
  return (
    <section className="page lab-page live-lab-page">
      <PageHeader
        eyebrow="Live · Observational workbench"
        title="Lab"
        subtitle="Live data mode does not imply Live experiment authority. Lab still inspects replay-bound validation and simulation projections."
      />
      <CompactModeNote>Live is observational here. Lab workflows are read-only.</CompactModeNote>
      <LabSurface section={section} />
    </section>
  );
}
