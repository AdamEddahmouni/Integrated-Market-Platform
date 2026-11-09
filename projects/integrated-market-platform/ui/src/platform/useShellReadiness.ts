import { useEffect, useState } from "react";
import { defaultReadinessTask, type ReadinessTask } from "../components/mode-session/types";

export type ShellReadiness = {
  state: "STARTING" | "READY" | "ERROR";
  retry: () => void;
};

/** Runs the existing readiness check without unmounting the shell. */
export function useShellReadiness(task: ReadinessTask = defaultReadinessTask): ShellReadiness {
  const [state, setState] = useState<ShellReadiness["state"]>("STARTING");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    setState("STARTING");
    void task().then(
      () => { if (active) setState("READY"); },
      () => { if (active) setState("ERROR"); },
    );
    return () => { active = false; };
  }, [attempt, task]);
  return { state, retry: () => setAttempt((value) => value + 1) };
}
