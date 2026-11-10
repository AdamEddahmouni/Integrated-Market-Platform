import { z } from "zod";
import { fetchJson } from "./fetchJson";
import { ScreenerUniverseSchema, type ScreenerUniverse } from "./screener";

const HistorySourceSchema = z.object({
  id: z.string(),
  provider: z.string(),
  kind: z.literal("ADMITTED_REPLAY_BARS"),
});

const HistoryRowSchema = z.object({
  instrument: z.object({
    instrument_id: z.string(),
    venue_id: z.string(),
    asset_class: z.string(),
    instrument_kind: z.string(),
  }),
  symbol: z.string(),
  company: z.string().nullable(),
  last: z.number().nullable(),
  change_pct: z.number().nullable(),
  volume: z.number().nullable(),
  market_session: z.string(),
  session_date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
  as_of: z.string(),
  source: HistorySourceSchema,
  row_basis: z.literal("RECORDED_1M_BAR"),
  change_basis: z.literal("PRIOR_SESSION_CLOSE"),
  volume_basis: z.literal("CURRENT_SESSION_CUMULATIVE"),
  provenance: z.object({
    event_id: z.string(),
    source_record_id: z.string(),
  }),
});

export const ScreenerHistorySchema = z.object({
  schema_version: z.literal("screener-history/1.0.0"),
  mode: z.literal("HISTORICAL_REPLAY"),
  universe: ScreenerUniverseSchema,
  replay_session_id: z.string(),
  as_of: z.string(),
  event_index: z.number(),
  event_count: z.number(),
  visible_event_count: z.number(),
  row_count: z.number(),
  source: HistorySourceSchema.nullable(),
  rows: z.array(HistoryRowSchema),
  unavailable_reason: z.string().nullable(),
  execution_authority: z.literal("BLOCKED"),
  not_current_market: z.literal(true),
});

export type ScreenerHistory = z.infer<typeof ScreenerHistorySchema>;
export type ScreenerHistoryRow = z.infer<typeof HistoryRowSchema>;

export async function fetchScreenerHistory(
  universe: ScreenerUniverse,
  search: string,
  signal?: AbortSignal,
): Promise<ScreenerHistory> {
  const query = new URLSearchParams({ universe });
  if (search) query.set("search", search);
  const payload = await fetchJson(`/screener/history?${query}`, ScreenerHistorySchema, { signal });
  if (payload.universe !== universe) throw new Error("SCREENER_HISTORY_IDENTITY_MISMATCH");
  return payload;
}
