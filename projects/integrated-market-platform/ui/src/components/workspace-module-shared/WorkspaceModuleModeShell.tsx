import { CompactModeNote } from "../shared/CompactModeNote";
import { PageTitle } from "../shared/PageTitle";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { workspacePathForInstrument } from "../../api/instrumentIdentity";
import { useContextQuery } from "../../api/hooks";
import type { Mode } from "../mode-session/types";
import {
  WorkspaceModuleNav,
  type WorkspaceModuleId,
} from "../WorkspaceModuleNav";

export type WorkspaceModuleModeShellProps = {
  mode: Mode;
  instrumentId: string;
  active: WorkspaceModuleId;
  pageClassName: string;
  moduleTitle: string;
  description: ReactNode;
  headerExtra?: ReactNode;
  squeezeQuery?: string;
  children: ReactNode;
};

function modePageClass(mode: Mode): string {
  if (mode === "DEMO") return "demo-workspace-module-page";
  if (mode === "PAPER") return "paper-workspace-module-page";
  return "live-workspace-module-page";
}

function DemoModuleHeader({
  instrumentId,
  moduleTitle,
  description,
  headerExtra,
}: Pick<
  WorkspaceModuleModeShellProps,
  "instrumentId" | "moduleTitle" | "description" | "headerExtra"
>) {
  return (
    <header className="demo-workspace-module-header">
      <div>
        <span className="demo-eyebrow">Demo · Historical research</span>
        <PageTitle>
          {instrumentId} — {moduleTitle}
        </PageTitle>
        <p className="workspace-module-description">{description}</p>
        {headerExtra}
      </div>
      <span className="demo-state-badge">Observational module</span>
    </header>
  );
}

function PaperModuleHeader({
  instrumentId,
  moduleTitle,
  description,
  headerExtra,
}: {
  instrumentId: string;
  moduleId: WorkspaceModuleId;
  moduleTitle: string;
  description: ReactNode;
  headerExtra?: ReactNode;
}) {
  return (
    <header className="paper-workspace-module-header">
      <div>
        <span className="paper-eyebrow">Paper · Simulation context</span>
        <PageTitle>
          {instrumentId} — {moduleTitle}
        </PageTitle>
        <p className="workspace-module-description">{description}</p>
        {headerExtra}
      </div>
      <div className="workspace-module-paper-links">
        <Link to={workspacePathForInstrument(instrumentId)}>Open workspace overview</Link>
        <Link to="/portfolio">Open paper portfolio</Link>
      </div>
    </header>
  );
}

function LiveModuleHeader({
  instrumentId,
  moduleTitle,
  description,
  headerExtra,
  controlledProjection,
}: Pick<
  WorkspaceModuleModeShellProps,
  "instrumentId" | "moduleTitle" | "description" | "headerExtra"
> & { controlledProjection: boolean }) {
  return (
    <header className="live-workspace-module-header">
      <div>
        <span className="live-eyebrow">{controlledProjection ? "Controlled fixture · read-only analysis" : "Live · Read-only observational"}</span>
        <PageTitle>
          {instrumentId} — {moduleTitle}
        </PageTitle>
        <p className="workspace-module-description">{description}</p>
        {headerExtra}
      </div>
      <Link to="/live-canary">Open live canary</Link>
    </header>
  );
}

const modeRestriction: Record<Mode, string> = {
  DEMO: "Demo is exploration only. Lane evidence is read-only.",
  PAPER: "Paper simulation context. Review lane evidence before drafting in Workspace.",
  LIVE: "Live is read-only here. Use Live Canary for operational review.",
};

export function WorkspaceModuleModeShell({
  mode,
  instrumentId,
  active,
  pageClassName,
  moduleTitle,
  description,
  headerExtra,
  squeezeQuery,
  children,
}: WorkspaceModuleModeShellProps) {
  const context = useContextQuery();
  const controlledProjection = Boolean((context.data as { controlled_projection?: boolean } | undefined)?.controlled_projection);
  const headerProps = { instrumentId, moduleTitle, description, headerExtra };
  const restriction = mode === "LIVE" && controlledProjection
    ? "Controlled fixture · read-only analysis. These observations are synthetic fixtures, not broker market data."
    : modeRestriction[mode];

  return (
    <section className={`page workspace-module-page ${pageClassName} ${modePageClass(mode)}`}>
      {mode === "DEMO" ? <DemoModuleHeader {...headerProps} /> : null}
      {mode === "PAPER" ? <PaperModuleHeader {...headerProps} moduleId={active} /> : null}
      {mode === "LIVE" ? <LiveModuleHeader {...headerProps} controlledProjection={controlledProjection} /> : null}

      <WorkspaceModuleNav instrumentId={instrumentId} active={active} squeezeQuery={squeezeQuery} />

      <CompactModeNote key={mode} testId="workspace-mode-restriction-note">{restriction}</CompactModeNote>

      {children}
    </section>
  );
}
