import { useCallback, useEffect, useState } from "react";
import { defaultReadinessTask, type ReadinessTask } from "../components/mode-session/types";

export type ShellReadiness = {
  state: "STARTING" | "READY" | "ERROR";
  retry: () => void;
};

/** Runs the existing readiness check without unmounting the shell. */
export function useShellReadiness(task: ReadinessTask = defaultReadinessTask): ShellReadiness {
  const [state, setState] = useState<ShellReadiness["state"]>("STARTING");
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => setAttempt((value) => value + 1), []);
  useEffect(() => {
    let active = true;
    void task().then(
      () => { if (active) setState("READY"); },
      () => { if (active) setState("ERROR"); },
    );
    return () => { active = false; };
  }, [attempt, task]);
  useEffect(() => {
    if (state !== "ERROR") return;
    const timeout = window.setTimeout(retry, 5_000);
    return () => window.clearTimeout(timeout);
  }, [attempt, retry, state]);
  return { state, retry };
}
