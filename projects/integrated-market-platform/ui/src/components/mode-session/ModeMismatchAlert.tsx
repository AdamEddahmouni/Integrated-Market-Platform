import type { AsOfContext } from "../../api/client";
import { AttentionBanner } from "../imp-ui/AttentionBanner";
import { evaluateModeContext } from "./modeAuthority";
import type { Mode } from "./types";

type Props = {
  mode: Mode;
  /** Backend `as_of_context`; undefined renders nothing (unknown is not a mismatch). */
  asOf: AsOfContext | undefined;
};

/**
 * The one UI-mode/backend mismatch alert, shared by the main status ribbon and
 * detached windows. It names the backend facts and the only safe remedy:
 * change the UI mode. It never suggests restarting the backend.
 */
export function ModeMismatchAlert({ mode, asOf }: Props) {
  const evaluation = evaluateModeContext(mode, asOf);
  if (evaluation.status !== "mismatch") return null;
  return (
    <AttentionBanner tone="critical" affects="UI mode selection does not change backend authority.">
      Selected {mode}; backend reports {evaluation.actualSummary}. Switch the UI mode to match the
      backend session.
    </AttentionBanner>
  );
}
