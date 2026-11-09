import { FreshnessIndicator } from "../components/imp-ui/FreshnessIndicator";
import { StatePill } from "../components/imp-ui/StatePill";

export type SourceAvailability = "current" | "delayed" | "stale" | "unavailable";

export function sourceAvailability(input: {
  dataMode?: string | null;
  quality?: string | null;
  timestamp?: string | number | null;
  failed?: boolean;
}): SourceAvailability {
  if (input.failed || input.timestamp == null || input.timestamp === "") return "unavailable";
  if (input.dataMode === "BROKER_DELAYED") return "delayed";
  if ((input.quality ?? "").toUpperCase().includes("STALE")) return "stale";
  return "current";
}

const LABELS: Record<Exclude<SourceAvailability, "current">, string> = {
  delayed: "Delayed",
  stale: "Stale",
  unavailable: "Unavailable",
};

type Props = {
  source?: string | null;
  timestamp?: string | number | null;
  dataMode?: string | null;
  quality?: string | null;
  failed?: boolean;
};

/** Source, timestamp, and availability. A missing quote stays unavailable. No price is invented. */
export function SourceFreshness({ source, timestamp, dataMode, quality, failed = false }: Props) {
  const availability = sourceAvailability({ dataMode: dataMode ?? source, quality, timestamp, failed });
  const tone = availability === "current" ? "live" : availability === "unavailable" ? "neutral" : "caution";
  return (
    <span className="platform-freshness">
      {source ? <StatePill tone="neutral" label={source} raw={source} size="sm" /> : null}
      {availability === "current" ? (
        <FreshnessIndicator asOf={timestamp ?? undefined} />
      ) : (
        <>
          <StatePill tone={tone} label={LABELS[availability]} raw={availability.toUpperCase()} size="sm" />
          <FreshnessIndicator backendLabel={availability.toUpperCase()} asOf={timestamp ?? undefined} />
        </>
      )}
    </span>
  );
}
