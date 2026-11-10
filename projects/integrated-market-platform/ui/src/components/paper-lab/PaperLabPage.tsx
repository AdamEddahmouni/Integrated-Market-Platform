import { PageHeader } from "../shared/PageHeader";
import { CompactModeNote } from "../shared/CompactModeNote";
import { LabSurface } from "../lab-shared/LabSurface";
import type { LabSectionKey } from "../lab-shared/labPresentation";
import "../../styles/lab.css";

type Props = {
  section: LabSectionKey;
};

export function PaperLabPage({ section }: Props) {
  return (
    <section className="page lab-page paper-lab-page">
      <PageHeader
        eyebrow="Paper · Experimental workbench"
        title="Lab"
        subtitle="Inspect validation and simulation snapshots that inform Paper review. Order submit stays in Workspace — Lab does not gain mutations because Paper mode is on."
      />
      <CompactModeNote>Lab workflows are read-only. Paper execution stays in Workspace.</CompactModeNote>
      <LabSurface section={section} />
    </section>
  );
}
