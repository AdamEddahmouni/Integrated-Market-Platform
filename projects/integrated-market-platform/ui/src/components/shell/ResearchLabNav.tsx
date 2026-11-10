import { LinkTabs } from "../imp-ui/LinkTabs";

/**
 * One navigation for the consolidated Research capability. The existing
 * Research sections and the existing Lab workbench routes are both reachable
 * here, inside the same dock. `/lab` is retained only as a compatibility URL:
 * there is no separate Lab application, header, or primary destination.
 */
const RESEARCH_LAB_ITEMS = [
  { to: "/research", label: "Overview", end: true },
  { to: "/research/evidence", label: "Evidence" },
  { to: "/research/validation", label: "Validation" },
  { to: "/research/simulation", label: "Simulation" },
  { to: "/lab", label: "Workbench", end: true },
  { to: "/lab/validation", label: "Lab validation" },
  { to: "/lab/simulation", label: "Lab simulation" },
  { to: "/lab/chart-lab", label: "Chart Lab" },
];

export function ResearchLabNav() {
  return (
    <LinkTabs
      label="Research and Lab sections"
      items={RESEARCH_LAB_ITEMS}
      className="imp-research-lab-nav"
    />
  );
}
