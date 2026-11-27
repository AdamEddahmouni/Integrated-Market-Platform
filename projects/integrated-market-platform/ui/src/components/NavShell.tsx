import { ImpIcon, type ImpIconName } from "../platform/ImpIcon";
import type { Mode } from "./mode-session/types";

export type PrimaryNavId = "command" | "screener" | "workspace" | "activity" | "portfolio" | "research";

type NavLink = { id: PrimaryNavId; label: string; icon: ImpIconName };

const LINKS: ReadonlyArray<NavLink> = [
  { id: "screener", label: "Screener", icon: "screener" },
  { id: "workspace", label: "Workspace", icon: "dock" },
  { id: "portfolio", label: "Portfolio", icon: "portfolio" },
  { id: "research", label: "Research", icon: "research" },
];

const PAPER_LINKS: ReadonlyArray<NavLink> = [
  { id: "command", label: "Command", icon: "monitor" },
  { id: "activity", label: "Activity", icon: "activity" },
];

type Props = {
  active: PrimaryNavId;
  onSelect: (id: PrimaryNavId) => void;
  mode: Mode;
};

/**
 * One compact primary hierarchy. Paper adds Command and Autonomous Activity
 * around the shared discovery -> workspace -> portfolio -> research workflow.
 * Secondary utilities stay in the header; no competing navigation framework.
 */
export function NavShell({ active, onSelect, mode }: Props) {
  const links: ReadonlyArray<NavLink> = mode === "PAPER"
    ? [
        PAPER_LINKS[0],
        LINKS[0],
        LINKS[1],
        PAPER_LINKS[1],
        LINKS[2],
        LINKS[3],
      ]
    : LINKS;
  return (
    <nav className="imp-primary-nav" aria-label="Primary">
      {links.map((link) => (
        <button
          key={link.id}
          type="button"
          className="imp-nav-tab"
          aria-label={link.label}
          aria-pressed={active === link.id}
          title={link.label}
          onClick={() => onSelect(link.id)}
        >
          <ImpIcon name={link.icon} size={15} />
          <span>{link.label}</span>
        </button>
      ))}
    </nav>
  );
}
