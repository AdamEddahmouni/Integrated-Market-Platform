import { Link } from "react-router-dom";
import {
  WORKSPACE_LANE_REGISTRY,
  workspaceLanePath,
  type LaneRegistryEntry,
  type WorkspaceModuleId,
} from "./workspace-module-shared/laneRegistry";

export type { WorkspaceModuleId };

type Props = {
  instrumentId: string;
  active: WorkspaceModuleId;
  squeezeQuery?: string;
  compact?: boolean;
};

const PRIMARY_LANES = new Set<WorkspaceModuleId>([
  "overview",
  "squeeze",
  "order-flow",
  "order-book",
  "catalyst",
  "large-transactions",
]);

function LaneLink({ instrumentId, active, link, squeezeQuery }: {
  instrumentId: string;
  active: WorkspaceModuleId;
  link: LaneRegistryEntry;
  squeezeQuery: string;
}) {
  const isActive = active === link.id;
  return (
    <Link
      className={isActive ? "active" : undefined}
      aria-current={isActive ? "page" : undefined}
      to={workspaceLanePath(instrumentId, link.id, link.id === "squeeze" ? squeezeQuery : "")}
    >
      {link.label}
    </Link>
  );
}

export function WorkspaceModuleNav({ instrumentId, active, squeezeQuery = "", compact = true }: Props) {
  const links = [...WORKSPACE_LANE_REGISTRY].sort((left, right) => left.navOrder - right.navOrder);
  const primary = links.filter((link) => PRIMARY_LANES.has(link.id));
  const advanced = links.filter((link) => !PRIMARY_LANES.has(link.id));
  return (
    <div className="workspace-module-nav-sticky">
      <nav className="workspace-module-nav" aria-label="Workspace modules">
        {primary.map((link) => <LaneLink key={link.id} instrumentId={instrumentId} active={active} link={link} squeezeQuery={squeezeQuery} />)}
        {compact ? <details className="workspace-module-more" open={advanced.some((link) => link.id === active) ? true : undefined}>
          <summary>More research</summary>
          <div className="workspace-module-more-links">
            {advanced.map((link) => <LaneLink key={link.id} instrumentId={instrumentId} active={active} link={link} squeezeQuery={squeezeQuery} />)}
          </div>
        </details> : advanced.map((link) => <LaneLink key={link.id} instrumentId={instrumentId} active={active} link={link} squeezeQuery={squeezeQuery} />)}
      </nav>
    </div>
  );
}
