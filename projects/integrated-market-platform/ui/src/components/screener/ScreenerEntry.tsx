import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../../api/endpoints";
import { queryKeys } from "../../api/hooks";
import { ScreenerPage } from "./ScreenerPage";
import type { ScreenerSessionGate } from "./ScreenerReplaySurface";

/**
 * The Main Screener is mounted for every admitted session. The live grid is
 * only mounted after `/context` confirms a current data mode; controlled
 * replay, verification, and context failures render the replay-safe Screener
 * shell. No current quote is ever substituted for historical data, and the
 * backend's session policy remains the authority.
 */
export function ScreenerEntry({ shellHandlesConnection = false }: { shellHandlesConnection?: boolean } = {}) {
  const context = useQuery({
    queryKey: queryKeys.context,
    queryFn: api.getContext,
    staleTime: 0,
    refetchOnMount: "always",
    refetchInterval: 5_000,
    retry: false,
  });
  const session = context.data?.as_of_context;
  const modeIsCurrent = (session?.data_mode === "LIVE_OBSERVATIONAL" || session?.data_mode === "BROKER_DELAYED")
    && session.mode !== "REPLAY" && !session.controlled_replay && !session.not_live_market_data
    && !context.data?.controlled_replay && !context.data?.not_live_market_data;
  // `/context` can hand back a cached value while its mount revalidation is
  // still in flight. The grid is only mounted after a successful check in this
  // mount; a later background poll keeps the verified latch (it must not
  // remount the Screener every five seconds), while replay or an error clears
  // it immediately.
  const [verified, setVerified] = useState(false);
  useEffect(() => {
    if (context.isError || !context.data || !modeIsCurrent) setVerified(false);
    else if (context.isSuccess && !context.isFetching) setVerified(true);
  }, [context.data, context.isError, context.isFetching, context.isSuccess, modeIsCurrent]);

  const scope = context.data?.scope_symbols ?? [];
  // Errors and replay take priority over any retained success payload. Current
  // rows require a current payload verified in this mount; otherwise the
  // replay-safe shell is shown.
  const gate: ScreenerSessionGate | undefined = context.isError
    ? {
          state: "error",
          title: "Session check unavailable",
          detail:
            "The authoritative session could not be verified. The Screener stays open, but current-market rows are withheld until the check succeeds.",
          hideBanner: shellHandlesConnection,
          onRetry: shellHandlesConnection ? undefined : () => { void context.refetch(); },
        }
    : !modeIsCurrent && context.data
      ? {
          state: "replay",
          title: "Replay session · Screener boundary",
          detail:
            "This is a historical or controlled-replay context. Current-market quotes, live order entry, and panel-demand effects are unavailable. Only rows recorded in the active replay source are shown; nothing current is substituted.",
          dataMode: session?.data_mode ?? null,
          asOf: session?.as_of_time ?? null,
          scope,
        }
      : verified && modeIsCurrent
        ? undefined
        : {
            state: "checking",
            title: "Verifying authoritative session",
            detail:
              "The Screener is open. Current-market rows stay withheld until the backend confirms a current data mode and execution authority.",
            dataMode: session?.data_mode ?? null,
            asOf: session?.as_of_time ?? null,
            scope,
          };

  return (
    <div
      className="imp-screener-entry"
      data-screener-session={gate ? gate.state : "current"}
    >
      <ScreenerPage sessionGate={gate} />
    </div>
  );
}
