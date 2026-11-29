import { useEffect, useRef, useState } from "react";
import type { PaperEquityHistoryResponse } from "../../api/schemas";
import { formatMoney } from "./paperExperimentPresentation";

const stamp = (ns: number) => new Date(ns / 1_000_000).toLocaleString("en-US", { timeZone: "America/New_York", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });

/** Data-derived equity history only; no interpolation is presented as a recorded state. */
export function PaperEquityHistoryChart({ snapshots, currency }: {
  snapshots: PaperEquityHistoryResponse["snapshots"];
  currency: string;
}) {
  const figure = useRef<HTMLElement>(null);
  const [width, setWidth] = useState(900);
  const points = snapshots.filter((row) => row.equity_minor != null).sort((left, right) => left.captured_at_ns - right.captured_at_ns);
  const hasSeries = points.length >= 2;
  useEffect(() => {
    const element = figure.current;
    if (!element || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => {
      if (entry.contentRect.width > 0) setWidth(Math.max(240, Math.min(1200, Math.round(entry.contentRect.width))));
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, [hasSeries]);
  if (points.length < 2) return null;
  const values = points.map((row) => row.equity_minor!);
  const rawMin = Math.min(...values);
  const rawMax = Math.max(...values);
  const padding = Math.max(100, (rawMax - rawMin) * 0.12);
  const min = rawMin - padding;
  const max = rawMax + padding;
  const height = width < 520 ? 190 : 240;
  const left = 92;
  const right = 18;
  const top = 18;
  const bottom = 34;
  const plotWidth = width - left - right;
  const plotHeight = height - top - bottom;
  const x = (index: number) => left + index / (points.length - 1) * plotWidth;
  const y = (value: number) => top + (max - value) / (max - min) * plotHeight;
  const line = points.map((row, index) => `${x(index)},${y(row.equity_minor!)}`).join(" ");
  const area = `${left},${top + plotHeight} ${line} ${x(points.length - 1)},${top + plotHeight}`;
  const format = (value: number) => formatMoney(value, currency);
  const label = `Recorded Paper equity from ${format(values[0])} to ${format(values[values.length - 1])} across ${points.length} snapshots.`;

  return (
    <figure ref={figure} className="paper-equity-chart">
      <figcaption>
        <strong>Recorded equity history</strong>
        <span>{points.length} recorded values of {snapshots.length} snapshots · ordered by capture</span>
      </figcaption>
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
        <title>{label}</title>
        <desc>Each point is a persisted equity snapshot with a non-null equity value, ordered oldest first. Horizontal spacing shows record order, not elapsed time.</desc>
        {[0, 0.5, 1].map((ratio) => {
          const value = max - ratio * (max - min);
          const py = top + ratio * plotHeight;
          return <g key={ratio}>
            <line x1={left} x2={width - right} y1={py} y2={py} className="paper-equity-grid" />
            <text x={left - 8} y={py + 4} textAnchor="end" className="paper-equity-axis">{format(value)}</text>
          </g>;
        })}
        <polygon points={area} className="paper-equity-area" />
        <polyline points={line} className="paper-equity-line" />
        {points.map((row, index) => <circle key={row.snapshot_id} cx={x(index)} cy={y(row.equity_minor!)} r="3" className="paper-equity-point">
          <title>{stamp(row.captured_at_ns)} ET · {format(row.equity_minor!)} · {row.trigger.replace(/_/g, " ")}</title>
        </circle>)}
        <text x={left} y={height - 8} className="paper-equity-axis">First snapshot</text>
        <text x={width - right} y={height - 8} textAnchor="end" className="paper-equity-axis">Latest snapshot</text>
      </svg>
    </figure>
  );
}
