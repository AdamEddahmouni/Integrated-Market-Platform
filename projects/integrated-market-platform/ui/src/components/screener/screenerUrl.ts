import type { ScreenerFilter } from "../../api/screener";

/**
 * Shareable Screener state in the URL. Filters and the selected instrument live in
 * query parameters so a link reproduces the table someone else is looking at.
 */
export const FILTERS_PARAM = "f";
export const SELECTION_PARAM = "sel";

/** A value the server accepts: a number, a string, or a non-empty list of one of those. */
function isFilterValue(value: unknown): value is ScreenerFilter["value"] {
  if (typeof value === "number") return Number.isFinite(value);
  if (typeof value === "string") return value.length > 0;
  if (!Array.isArray(value) || !value.length) return false;
  const kinds = new Set(value.map((item) => typeof item));
  return kinds.size === 1 && (kinds.has("number") || kinds.has("string"));
}

/**
 * Filters from `?f=`, or null when the parameter is absent or unusable. A hand-edited
 * or truncated link yields null rather than throwing or half-applying a rule set.
 */
export function readFiltersParam(search: string): ScreenerFilter[] | null {
  const raw = new URLSearchParams(search).get(FILTERS_PARAM);
  if (raw === null) return null;
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!Array.isArray(parsed)) return null;
  const filters: ScreenerFilter[] = [];
  for (const item of parsed) {
    if (!item || typeof item !== "object") return null;
    const { id, field, operator, value } = item as Record<string, unknown>;
    if (typeof id !== "string" || !id || typeof field !== "string" || !field ||
      typeof operator !== "string" || !operator || !isFilterValue(value)) return null;
    filters.push({ id, field, operator, value });
  }
  return filters;
}

/** The `?f=` value for these filters: null when there are none, so the parameter disappears. */
export function writeFiltersParam(filters: ScreenerFilter[]): string | null {
  return filters.length ? JSON.stringify(filters) : null;
}

/** The selected instrument id from `?sel=`, or null. */
export function readSelectionParam(search: string): string | null {
  const raw = new URLSearchParams(search).get(SELECTION_PARAM);
  return raw && raw.trim() ? raw : null;
}
