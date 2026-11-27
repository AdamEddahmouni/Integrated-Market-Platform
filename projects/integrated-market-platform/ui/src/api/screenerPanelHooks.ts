import { useQuery } from "@tanstack/react-query";
import { fetchChart, fetchCvd, fetchDepth, fetchOrderFlow } from "./screenerPanels";
import type { ScreenerUniverse } from "./screener";

/** Shared specialist-panel query semantics for docked Screener panels and Workspace. */
export function useScreenerChartQuery(
  instrumentId: string | null,
  universe: ScreenerUniverse,
  timeframe: string,
  scope: string,
  enabled = true,
) {
  return useQuery({
    queryKey: ["screener-chart", universe, instrumentId, timeframe, scope],
    queryFn: ({ signal }) => universe === "US_EQUITIES"
      ? fetchChart(instrumentId!, timeframe, scope, signal)
      : fetchChart(instrumentId!, timeframe, scope, signal, universe),
    enabled: Boolean(instrumentId) && enabled,
    staleTime: 10_000,
    retry: 1,
    refetchInterval: (current) => !enabled ? false
      : current.state.data?.bars.provider_reason === "MOOMOO_SUBSCRIPTION_BUSY" ? 5_000 : 15_000,
    placeholderData: (previous) => previous && previous.instrument.instrument_id === instrumentId ? previous : undefined,
  });
}

export function useScreenerCvdQuery(instrumentId: string | null, universe: ScreenerUniverse, enabled = true) {
  return useQuery({
    queryKey: ["screener-cvd", universe, instrumentId],
    queryFn: ({ signal }) => universe === "US_EQUITIES"
      ? fetchCvd(instrumentId!, signal)
      : fetchCvd(instrumentId!, signal, universe),
    enabled: Boolean(instrumentId) && enabled,
    refetchInterval: (current) => enabled ? (current.state.data?.state === "CURRENT" ? 1_000 : 3_000) : false,
    retry: 1,
  });
}

export function useScreenerOrderFlowQuery(instrumentId: string | null, universe: ScreenerUniverse, enabled = true) {
  return useQuery({
    queryKey: ["screener-order-flow", universe, instrumentId],
    queryFn: ({ signal }) => universe === "US_EQUITIES"
      ? fetchOrderFlow(instrumentId!, signal)
      : fetchOrderFlow(instrumentId!, signal, universe),
    enabled: Boolean(instrumentId) && enabled,
    refetchInterval: (current) => enabled ? (current.state.data?.state === "CURRENT" ? 1_000 : 3_000) : false,
    retry: 1,
  });
}

export function useScreenerDepthQuery(instrumentId: string | null, universe: ScreenerUniverse, enabled = true) {
  return useQuery({
    queryKey: ["screener-depth", universe, instrumentId],
    queryFn: ({ signal }) => universe === "US_EQUITIES"
      ? fetchDepth(instrumentId!, signal)
      : fetchDepth(instrumentId!, signal, universe),
    enabled: Boolean(instrumentId) && enabled,
    refetchInterval: (current) => enabled
      ? (["CURRENT", "PARTIAL", "STALE"].includes(current.state.data?.state ?? "") ? 1_000 : 3_000)
      : false,
    retry: 1,
  });
}
