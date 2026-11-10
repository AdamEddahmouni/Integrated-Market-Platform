import type { Mode } from "../mode-session/types";
import { canUsePaperActions } from "../mode-session/modeAuthority";
import type { OperatorActionDescriptor } from "../../state/operatorAction";

/** Operator mutations (watchlist, captures) are permitted only in Paper mode. */
export function canMutateOperatorSettings(mode: Mode, context: Parameters<typeof canUsePaperActions>[2]): boolean {
  return canUsePaperActions(mode, true, context);
}

export function settingsPaperAction(id: string, title: string, enabled: boolean): OperatorActionDescriptor {
  return {
    id, title, domain: "operator.settings", consequence: "operator_record",
    availability: enabled ? "AVAILABLE" : "BLOCKED",
    reason: enabled ? undefined : { code: "PAPER_AUTHORITY_UNAVAILABLE", detail: "Paper authority is unavailable for this session." },
  };
}

export function operatorSettingsRestrictionNote(mode: Mode): string | null {
  if (mode === "DEMO") {
    return "Demo is exploration only. Operator mutations are disabled — switch to Paper mode to manage watchlists and captures.";
  }
  if (mode === "LIVE") {
    return "Live is read-only here. Operator mutations are disabled — use Paper mode for simulation housekeeping.";
  }
  return null;
}
