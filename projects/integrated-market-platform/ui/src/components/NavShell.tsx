import { ImpIcon, type ImpIconName } from "../platform/ImpIcon";

export type PrimaryNavId = "screener" | "portfolio" | "research";

const LINKS: ReadonlyArray<{ id: PrimaryNavId; label: string; icon: ImpIconName }> = [
  { id: "screener", label: "Screener", icon: "screener" },
  { id: "portfolio", label: "Portfolio", icon: "portfolio" },
  { id: "research", label: "Research", icon: "research" },
];

type Props = {
  active: PrimaryNavId;
  onSelect: (id: PrimaryNavId) => void;
};

/**
 * Exactly three primary destinations. Portfolio and Research are panel
 * launch/focus controls; they never replace the mounted Main Screener.
 */
export function NavShell({ active, onSelect }: Props) {
  return (
    <nav className="imp-primary-nav" aria-label="Primary">
      {LINKS.map((link) => (
        <button
          key={link.id}
          type="button"
          className="imp-nav-tab"
          aria-pressed={active === link.id}
          onClick={() => onSelect(link.id)}
        >
          <ImpIcon name={link.icon} size={15} />
          <span>{link.label}</span>
        </button>
      ))}
    </nav>
  );
}
