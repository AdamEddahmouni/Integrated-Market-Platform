import { lazy, Suspense, useMemo, useState } from "react";
import { useContextQuery } from "../../api/hooks";
import { useScreenerChartQuery, useScreenerCvdQuery, useScreenerDepthQuery, useScreenerOrderFlowQuery } from "../../api/screenerPanelHooks";
import { classifyZones } from "../screener/srClassify";
import { CvdBody } from "../screener/panels/CvdPanel";
import { OrderFlowSummary, OrderFlowTape } from "../screener/panels/OrderFlowPanel";
import { Level2Imbalance, Level2Ladder } from "../screener/panels/Level2Panel";
import FlowHistory from "../screener/panels/FlowHistory";
import { Age, marketClock, marketPrice, marketSize, marketVolume, providerLabel, reasonText, signedMarketVolume } from "../screener/panels/shared";
import "../screener/panels/dock.css";
import "./workspace-market-analysis.css";

const ExpandedChart = lazy(() => import("../screener/panels/ExpandedChart"));
const TIMEFRAMES = ["1m", "5m", "15m"] as const;
const SCOPES = [{ id: "EXTENDED", label: "Extended" }, { id: "RTH", label: "RTH" }] as const;
const UNIVERSE = "US_EQUITIES" as const;
const BLOCKED = new Set(["UNAVAILABLE", "NOT_ENTITLED", "DISCONNECTED", "CONNECTING", "SUBSCRIPTION_BUSY", "INVALID"]);

const money = (value: number) => `$${marketPrice(Math.abs(value), null, UNIVERSE)}`;
const signedMoney = (value: number) => `${value > 0 ? "+" : value < 0 ? "−" : ""}${money(value)}`;
const percent = (value: number) => `${value > 0 ? "+" : ""}${value.toFixed(2)}%`;

function PanelState({ state, reason }: { state?: string; reason?: string | null }) {
  if (!state) return <span className="workspace-market-state">Unavailable</span>;
  const tone = state === "CURRENT" || state === "AVAILABLE" ? "current" : state === "STALE" || state === "PARTIAL" ? "warning" : "unavailable";
  return <span className={`workspace-market-state ${tone}`} title={reason ?? undefined}>{state.replace(/_/g, " ")}</span>;
}

/** Primary stock-analysis surface: production chart and specialist contracts, never an isolated preview. */
export function WorkspaceMarketAnalysis({ instrumentId, enabled }: { instrumentId: string; enabled: boolean }) {
  const [timeframe, setTimeframe] = useState<(typeof TIMEFRAMES)[number]>("5m");
  const [scope, setScope] = useState<"EXTENDED" | "RTH">("EXTENDED");
  const context = useContextQuery();
  const controlled = Boolean(context.data?.controlled_projection);
  const chartQuery = useScreenerChartQuery(instrumentId, UNIVERSE, timeframe, scope, enabled);
  const cvdQuery = useScreenerCvdQuery(instrumentId, UNIVERSE, enabled);
  const flowQuery = useScreenerOrderFlowQuery(instrumentId, UNIVERSE, enabled);
  const depthQuery = useScreenerDepthQuery(instrumentId, UNIVERSE, enabled);
  const chart = chartQuery.data?.instrument.instrument_id === instrumentId ? chartQuery.data : undefined;
  const cvd = cvdQuery.data?.instrument_id === instrumentId ? cvdQuery.data : undefined;
  const flow = flowQuery.data?.instrument_id === instrumentId ? flowQuery.data : undefined;
  const depth = depthQuery.data?.instrument_id === instrumentId ? depthQuery.data : undefined;
  const bars = chart?.bars.bars ?? [];
  const first = bars[0];
  const last = bars[bars.length - 1];
  const move = first && last ? last.close - first.open : null;
  const movePct = first && last && first.open ? (move! / first.open) * 100 : null;
  const classified = useMemo(() => chart ? classifyZones(chart.levels.zones, last?.close ?? chart.levels.price?.value ?? null, chart.levels.min_strength) : null, [chart, last?.close]);
  const source = controlled || chart?.bars.provider === "CONTROLLED_FIXTURE" ? "Controlled fixture" : providerLabel(chart?.bars.provider);
  const market = marketClock(UNIVERSE);
  const chartLabel = chart && last
    ? `${instrumentId} ${timeframe} ${scope === "RTH" ? "RTH" : "Extended"} candlestick and volume chart, ${bars.length} completed bars. Last close ${money(last.close)}. ${source}.`
    : `${instrumentId} chart unavailable.`;

  if (!enabled) return null;

  return (
    <section className="workspace-market-analysis" aria-labelledby="workspace-market-heading">
      <header className="workspace-market-header">
        <div>
          <span className="workspace-market-kicker">Instrument analysis · {source}</span>
          <h2 id="workspace-market-heading">{instrumentId} market structure</h2>
          <p>
            {controlled
              ? "Controlled synthetic observations through production chart, CVD, order-flow and depth contracts. Not live market data."
              : "Observational market data through the production chart, CVD, order-flow and depth contracts. No execution authority is granted by this panel."}
          </p>
        </div>
        <dl className="workspace-market-quotes" aria-label="Displayed price summary">
          <div><dt>Last close</dt><dd>{last ? money(last.close) : "Unavailable"}</dd></div>
          <div><dt>Displayed move</dt><dd className={move != null && move < 0 ? "negative" : move != null && move > 0 ? "positive" : ""}>{move == null || movePct == null ? "Unavailable" : `${signedMoney(move)} (${percent(movePct)})`}</dd></div>
          <div><dt>Basis</dt><dd>First open → last close</dd></div>
        </dl>
      </header>

      <div className="workspace-chart-controls">
        <div role="group" aria-label="Chart timeframe" className="screener-segment">
          {TIMEFRAMES.map((item) => <button key={item} type="button" aria-pressed={timeframe === item} onClick={() => setTimeframe(item)}>{item}</button>)}
        </div>
        <div role="group" aria-label="Session scope" className="screener-segment">
          {SCOPES.map((item) => <button key={item.id} type="button" aria-pressed={scope === item.id} onClick={() => setScope(item.id)}>{item.label}</button>)}
        </div>
        <span className="workspace-chart-clock">{chart?.bars.received_at ? <>bars received <Age iso={chart.bars.received_at} staleMs={45_000} /> ago</> : "bar time unavailable"}</span>
      </div>

      <div className="workspace-chart-frame">
        {chartQuery.isError && !chart ? <p role="alert">Chart request failed. {chartQuery.error instanceof Error ? chartQuery.error.message : "Retry when the data service is available."}</p>
          : !chart ? <p role="status">Loading {instrumentId} chart…</p>
            : bars.length ? <Suspense fallback={<div className="screener-expanded-chart" aria-label="Loading chart" />}>
              <ExpandedChart bars={bars} forming={chart.bars.forming} support={classified?.support ?? null} resistance={classified?.resistance ?? null} livePrice={null} label={chartLabel} precision={2} />
            </Suspense>
              : <p>Chart unavailable · {reasonText(chart.bars.provider_reason ?? chart.bars.reason) || "no completed bars"}.</p>}
        {chart ? <div className="workspace-chart-facts">
          <PanelState state={chart.bars.state} reason={chart.bars.reason} />
          <span>{bars.length} completed bars · volume in shares · prices in USD</span>
          <span>{chart.bars.latest_complete_bar_end ? `last bar ${market.day(chart.bars.latest_complete_bar_end)}` : "last bar unavailable"}</span>
          {classified?.support ? <span>support {money(classified.support.lower)}–{money(classified.support.upper)}</span> : null}
          {classified?.resistance ? <span>resistance {money(classified.resistance.lower)}–{money(classified.resistance.upper)}</span> : null}
        </div> : null}
      </div>

      <div className="workspace-flow-grid">
        <section className="panel workspace-cvd-panel" aria-labelledby="workspace-cvd-heading">
          <header><div><span className="workspace-market-kicker">Derived · {providerLabel(cvd?.provider)}</span><h3 id="workspace-cvd-heading">CVD</h3></div><PanelState state={cvd?.state} reason={cvd?.reason} /></header>
          {cvdQuery.isError && !cvd ? <p role="alert">CVD request failed.</p>
            : !cvd ? <p role="status">Loading CVD…</p>
              : BLOCKED.has(cvd.state) ? <p>{reasonText(cvd.reason) || cvd.state}</p>
                : cvd.summary && cvd.summary.trade_count > 0 ? <CvdBody data={cvd} clock={market.clock} unit="shares" zone={market.zone} universe={UNIVERSE} />
                  : <p>No classified trades captured.</p>}
          {cvd && !BLOCKED.has(cvd.state) ? <FlowHistory key={`${UNIVERSE}:${instrumentId}`} instrument={instrumentId} universe={UNIVERSE} visible mode="cvd" /> : null}
        </section>

        <section className="panel workspace-order-flow-panel" aria-labelledby="workspace-order-flow-heading">
          <header><div><span className="workspace-market-kicker">Trades · {providerLabel(flow?.provider)}</span><h3 id="workspace-order-flow-heading">Order flow</h3></div><PanelState state={flow?.state} reason={flow?.reason} /></header>
          {flowQuery.isError && !flow ? <p role="alert">Order-flow request failed.</p>
            : !flow ? <p role="status">Loading order flow…</p>
              : BLOCKED.has(flow.state) ? <p>{reasonText(flow.reason) || flow.state}</p>
                : <>
                  {flow.summary && flow.summary.trade_count > 0 ? <OrderFlowSummary data={flow} market={{ universe: UNIVERSE, row: null }} /> : <p>No trades captured.</p>}
                  <OrderFlowTape data={flow} market={{ universe: UNIVERSE, row: null }} limit={8} />
                  {flow.summary ? <p className="workspace-flow-volume">Buy {marketVolume(flow.summary.buy_volume, UNIVERSE)} · Sell {marketVolume(flow.summary.sell_volume, UNIVERSE)} · Unknown {marketVolume(flow.summary.unknown_volume, UNIVERSE)} · Net {signedMarketVolume(flow.summary.net_signed_volume, UNIVERSE)} shares</p> : null}
                </>}
        </section>

        <section className="panel workspace-level2-panel" aria-labelledby="workspace-level2-heading">
          <header><div><span className="workspace-market-kicker">MBP · {providerLabel(depth?.provider)}</span><h3 id="workspace-level2-heading">Level 2</h3></div><PanelState state={depth?.state} reason={depth?.reason} /></header>
          {depthQuery.isError && !depth ? <p role="alert">Level 2 request failed.</p>
            : !depth ? <p role="status">Loading depth…</p>
              : BLOCKED.has(depth.state) || (!depth.bids.length && !depth.asks.length) ? <p>{reasonText(depth.reason) || depth.state}</p>
                : <>
                  <Level2Ladder data={depth} label={instrumentId} money={money} size={(value) => marketSize(value, UNIVERSE)} />
                  <Level2Imbalance data={depth} />
                  {depth.freshness ? <p className="workspace-depth-freshness">Freshness {depth.freshness.status} · TTL {depth.freshness.ttl_ms / 1000}s · {depth.latest_received_at ? <>received <Age iso={depth.latest_received_at} staleMs={depth.freshness.ttl_ms} /> ago</> : "receive time unavailable"}</p> : null}
                </>}
        </section>
      </div>

      <details className="workspace-market-contract">
        <summary>Evidence contract and limitations</summary>
        <p>CVD is derived from classified trades; unknown aggressor volume is excluded from signed flow. Level 2 is displayed resting liquidity, not executed flow or the full consolidated market. Controlled fixtures do not establish provider entitlement, live market quality or strategy performance.</p>
        <dl>
          <div><dt>Chart source</dt><dd>{chart?.bars.source_id ?? "Unavailable"}</dd></div>
          <div><dt>Inference</dt><dd>None in this panel</dd></div>
          <div><dt>Execution authority</dt><dd>None granted</dd></div>
        </dl>
      </details>
    </section>
  );
}
