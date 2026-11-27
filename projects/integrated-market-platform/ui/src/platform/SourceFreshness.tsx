import { FreshnessIndicator } from "../components/imp-ui/FreshnessIndicator";
import { StatePill } from "../components/imp-ui/StatePill";
import { isRecordedDataMode } from "../state/semanticState";

export type SourceAvailability = "current" | "recorded" | "delayed" | "stale" | "unavailable";

export function sourceAvailability(input: {
  dataMode?: string | null;
  quality?: string | null;
  timestamp?: string | number | null;
  failed?: boolean;
}): SourceAvailability {
  if (input.failed || input.timestamp == null || input.timestamp === "") return "unavailable";
  if (isRecordedDataMode(input.dataMode)) return "recorded";
  if (input.dataMode === "BROKER_DELAYED") return "delayed";
  if ((input.quality ?? "").toUpperCase().includes("STALE")) return "stale";
  return "current";
}

const LABELS: Record<Exclude<SourceAvailability, "current" | "recorded">, string> = {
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
  controlled?: boolean;
};

/**
 * Source, timestamp, and availability. A missing quote stays unavailable. No
 * price is invented. Recorded data modes show the recording time and never a
 * wall-clock age.
 */
export function SourceFreshness({ source, timestamp, dataMode, quality, failed = false, controlled = false }: Props) {
  if (controlled) {
    return (
      <span className="platform-freshness" title={timestamp ? `Controlled fixture · ${String(timestamp)}` : "Controlled fixture · source time unavailable"}>
        <StatePill tone="replay" label="Controlled fixture" raw="CONTROLLED_FIXTURE" size="sm" />
      </span>
    );
  }
  const availability = sourceAvailability({ dataMode: dataMode ?? source, quality, timestamp, failed });
  const tone = availability === "current" ? "live" : availability === "unavailable" ? "neutral" : "caution";
  return (
    <span className="platform-freshness">
      {source ? (
        <StatePill tone={availability === "recorded" ? "replay" : "neutral"} label={source} raw={source} size="sm" />
      ) : null}
      {availability === "recorded" ? (
        <FreshnessIndicator asOf={timestamp ?? undefined} recorded />
      ) : availability === "current" ? (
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
