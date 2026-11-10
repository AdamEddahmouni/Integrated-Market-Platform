/**
 * One Eastern-time format for shell and dock timestamps: "Jul 21, 2026, 17:01 ET".
 * Accepts ISO strings, epoch milliseconds, and epoch nanoseconds (backend `*_ns`).
 */

const etDateTime = new Intl.DateTimeFormat("en-US", {
  timeZone: "America/New_York",
  month: "short",
  day: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

const etDateTimeSeconds = new Intl.DateTimeFormat("en-US", {
  timeZone: "America/New_York",
  month: "short",
  day: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hour12: false,
});

/** Epoch nanoseconds are ~1e18 and microseconds ~1e15; milliseconds are ~1e12. */
export function toEpochMs(value: string | number | null | undefined): number | null {
  if (value == null || value === "") return null;
  if (typeof value === "number") {
    if (!Number.isFinite(value) || value <= 0) return null;
    if (value > 1e17) return value / 1_000_000;
    if (value > 1e14) return value / 1_000;
    return value;
  }
  if (/^\d{16,}$/.test(value.trim())) return toEpochMs(Number(value));
  const parsed = Date.parse(value);
  return Number.isNaN(parsed) ? null : parsed;
}

/** "Jul 21, 2026, 17:01 ET", or `fallback` when the value is not a time. */
export function formatEt(
  value: string | number | null | undefined,
  options: { seconds?: boolean; fallback?: string } = {},
): string {
  const ms = toEpochMs(value);
  if (ms == null) return options.fallback ?? "Unavailable";
  const formatter = options.seconds ? etDateTimeSeconds : etDateTime;
  return `${formatter.format(new Date(ms))} ET`;
}
