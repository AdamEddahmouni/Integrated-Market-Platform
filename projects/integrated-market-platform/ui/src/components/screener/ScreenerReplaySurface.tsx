import { useDeferredValue, useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import noData from "../../assets/imp/no-data.svg";
import { SCREENER_SEARCH_INPUT_ID } from "../../platform/shortcuts";
import { usePublishScreenerInstrument } from "../../platform/instrumentSelection";
import type { ScreenerUniverse } from "../../api/screener";
import { workspacePathForInstrument } from "../../api/instrumentIdentity";
import { fetchScreenerHistory, type ScreenerHistoryRow } from "../../api/screenerHistory";
import { priceText, universeText } from "./screenerText";
import { ExitPlatformButton } from "../shared/ExitPlatformButton";

export type ScreenerSessionGate = {
  state: "checking" | "replay" | "error";
  title: string;
  detail: string;
  dataMode?: string | null;
  asOf?: string | null;
  scope?: readonly string[];
  hideBanner?: boolean;
  onRetry?: () => void;
};

const UNIVERSES: ReadonlyArray<{ id: ScreenerUniverse; label: string }> = [
  { id: "US_EQUITIES", label: universeText("US_EQUITIES") },
  { id: "US_ETFS", label: "ETFs" },
  { id: "FUTURES", label: "Futures" },
  { id: "BONDS", label: "Bonds" },
  { id: "CRYPTO", label: "Crypto" },
];

const EMPTY_REASON: Record<string, string> = {
  NO_BARS_AT_REPLAY_CURSOR: "No admitted bars are visible at this replay cursor.",
  REPLAY_UNIVERSE_NOT_ADMITTED: "The active replay source has no admitted rows for this universe.",
  NO_MATCHING_REPLAY_INSTRUMENT: "No recorded instrument in the active replay source matches this search.",
};

const volume = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 2 });

function formatAsOf(value: string | null | undefined, withDate = true): string {
  if (!value) return "Unavailable";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York",
    ...(withDate ? { month: "short", day: "2-digit", year: "numeric" } : {}),
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(date) + " ET";
}

function formatSessionDate(value: string): string {
  const date = new Date(`${value}T12:00:00Z`);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York",
    month: "short",
    day: "2-digit",
    year: "numeric",
  }).format(date);
}

function changeText(value: number | null): string {
  if (value == null) return "—";
  return `${value > 0 ? "+" : ""}${value.toFixed(2)}%`;
}

function Row({ row, selected, onSelect, onOpen }: {
  row: ScreenerHistoryRow;
  selected: boolean;
  onSelect: () => void;
  onOpen: () => void;
}) {
  return (
    <tr tabIndex={0} aria-selected={selected} onClick={onSelect} onKeyDown={(event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        onOpen();
      } else if (event.key === " ") {
        event.preventDefault();
        onSelect();
      }
    }}>
      <td className="screener-replay-cell screener-replay-symbol">{row.symbol}</td>
      <td className="screener-replay-cell" title={row.company ? undefined : "Name not in recording"}>{row.company ?? "—"}</td>
      <td className="screener-replay-cell screener-replay-session">
        <span>{formatSessionDate(row.session_date)}</span>
        <small title={row.as_of}>{formatAsOf(row.as_of, false)}</small>
      </td>
      <td className="screener-replay-cell">{row.last == null ? "—" : `$${priceText(row.last)}`}</td>
      <td className={`screener-replay-cell ${row.change_pct != null && row.change_pct > 0 ? "screener-replay-positive"
        : row.change_pct != null && row.change_pct < 0 ? "screener-replay-negative" : ""}`}>
        {changeText(row.change_pct)}
      </td>
      <td className="screener-replay-cell">{row.volume == null ? "—" : volume.format(row.volume)}</td>
      <td className="screener-replay-cell screener-replay-source" title={row.source.id}>{row.source.provider}</td>
    </tr>
  );
}

/**
 * Replay-safe Main Screener. The current-market `/screener` route stays refused
 * during replay; this surface reads only the separate historical projection
 * backed by admitted bars visible at the replay cursor. It never mounts the live
 * grid or substitutes a current quote for history.
 */
export function ScreenerReplaySurface({ gate }: { gate: ScreenerSessionGate }) {
  const [params, setParams] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const publishInstrument = usePublishScreenerInstrument();
  const universeFromUrl = UNIVERSES.find((item) => item.id === params.get("universe"))?.id;
  const [universe, setUniverse] = useState<ScreenerUniverse>(universeFromUrl ?? "US_EQUITIES");
  const searchFromUrl = params.get("q") ?? "";
  const [search, setSearch] = useState(searchFromUrl);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  useEffect(() => {
    if (params.has("q") || location.pathname === "/screener") setSearch(searchFromUrl);
    if (universeFromUrl) setUniverse(universeFromUrl);
  }, [location.pathname, params, searchFromUrl, universeFromUrl]);
  const deferredSearch = useDeferredValue(search.trim());
  const isError = gate.state === "error";
  const badge = isError ? "UNAVAILABLE" : gate.state === "checking" ? "VERIFYING" : "REPLAY";
  const scope = gate.scope?.length ? gate.scope.join(", ") : "No instrument scope reported";
  const history = useQuery({
    queryKey: ["main-screener-history", gate.dataMode ?? "UNKNOWN", universe, deferredSearch, gate.asOf ?? ""],
    queryFn: ({ signal }) => fetchScreenerHistory(universe, deferredSearch, signal),
    enabled: gate.state === "replay",
    staleTime: 5_000,
    refetchInterval: gate.state === "replay" ? 5_000 : false,
    retry: 1,
  });
  const projection = gate.state === "replay" ? history.data : undefined;
  const loading = gate.state === "replay" && history.isPending;
  const failed = gate.state === "replay" && history.isError;
  const recorded = failed ? undefined : projection;
  const rows = recorded?.rows ?? [];
  const emptyReason = recorded?.unavailable_reason;
  const selected = rows.find((row) => row.instrument.instrument_id === selectedId);

  function workspaceLocation(row: ScreenerHistoryRow) {
    const next = new URLSearchParams();
    if (search.trim()) next.set("q", search.trim());
    next.set("universe", universe);
    return { pathname: workspacePathForInstrument(row.instrument.instrument_id), search: next.toString() };
  }

  return (
    <section className="screener-page screener-replay-page" aria-label="Screener" data-session-gate={gate.state}>
      <header className="screener-topline">
        <div className="screener-brand">
          <Link to="/screener" aria-label="IMP home">IMP</Link>
          <span className="screener-brand-divider" />
          <h1>Screener</h1>
        </div>
        <label className="screener-search">
          <span className="sr-only">Search instruments</span>
          <input
            id={SCREENER_SEARCH_INPUT_ID}
            value={search}
            onChange={(event) => {
              const value = event.target.value;
              const next = new URLSearchParams(params);
              if (value) next.set("q", value);
              else next.delete("q");
              setParams(next, { replace: true, state: location.state });
              setSearch(value);
              setSelectedId(null);
            }}
            placeholder="Search recorded rows"
            autoComplete="off"
          />
          <kbd aria-hidden="true">/</kbd>
        </label>
        <span className="screener-market-badge" data-tone={gate.state}>{badge}</span>
        <ExitPlatformButton className="screener-control" />
      </header>

      <div className="screener-toolbar">
        <label>
          Universe{" "}
          <select
            aria-label="Screener universe"
            value={universe}
            onChange={(event) => {
              const next = new URLSearchParams(params);
              const target = UNIVERSES.find((item) => item.id === event.target.value);
              if (!target) return;
              next.set("universe", target.id);
              setParams(next, { replace: true, state: location.state });
              setUniverse(target.id);
              setSelectedId(null);
            }}
          >
            {UNIVERSES.map((item) => (
              <option key={item.id} value={item.id}>{item.label}</option>
            ))}
          </select>
        </label>
        <span>Session <strong>{gate.dataMode ?? "UNAVAILABLE"}</strong></span>
        <div className="screener-toolbar-end">
          {selected ? (
            <Link className="screener-replay-workspace-link" to={workspaceLocation(selected)}
              onClick={() => publishInstrument(selected.instrument.instrument_id)}>Open Workspace</Link>
          ) : null}
          <span className="screener-replay-readonly">Read-only replay boundary</span>
        </div>
      </div>

      {!gate.hideBanner ? <div className="screener-replay-banner" role="status" data-tone={gate.state}>
        <div>
          <strong>{gate.title}</strong>
          <p>{gate.detail}</p>
        </div>
        {gate.onRetry ? (
          <button type="button" className="screener-control screener-primary" onClick={gate.onRetry}>
            Retry session check
          </button>
        ) : null}
      </div> : null}

      <div className="screener-replay-scope" aria-label="Replay session facts">
        <span><small>Data mode</small><strong>{gate.dataMode ?? "UNAVAILABLE"}</strong></span>
        <span><small>Recorded as of</small><strong>{formatAsOf(recorded?.as_of ?? gate.asOf)}</strong></span>
        <span><small>Scope</small><strong>{scope}</strong></span>
        <span><small>Search</small><strong>{search.trim() ? search.trim() : "Not applied"}</strong></span>
        <span><small>Source</small><strong title={recorded?.source?.id}>{recorded?.source?.id ?? "Unavailable"}</strong></span>
      </div>

      <div className="screener-replay-grid">
        <table className="screener-replay-table">
          <caption className="sr-only">
            {rows.length
              ? `Recorded historical Screener rows at ${formatAsOf(recorded?.as_of)}; not current-market data.`
              : "Historical Screener projection; no current-market values are shown."}
          </caption>
          <thead>
            <tr>
              <th scope="col">Symbol</th>
              <th scope="col">Name</th>
              <th scope="col">Session / as of</th>
              <th scope="col">Last</th>
              <th scope="col">Change</th>
              <th scope="col">Session volume (cumulative)</th>
              <th scope="col">Source</th>
            </tr>
          </thead>
          <tbody>
            {rows.length ? rows.map((row) => (
              <Row key={row.instrument.instrument_id} row={row} selected={row === selected}
                onSelect={() => setSelectedId(row.instrument.instrument_id)}
                onOpen={() => {
                  setSelectedId(row.instrument.instrument_id);
                  publishInstrument(row.instrument.instrument_id);
                  navigate(workspaceLocation(row));
                }} />
            )) : (
              <tr>
                <td colSpan={7}>
                  <div className="screener-replay-empty">
                    <img src={noData} alt="" aria-hidden="true" />
                    <div>
                      {loading ? (
                        <>
                          <strong>Loading recorded replay rows</strong>
                          <p>The Screener is reading the admitted historical projection at the current replay cursor.</p>
                        </>
                      ) : failed ? (
                        <>
                          <strong>Historical projection unavailable</strong>
                          <p>
                            The replay backend did not return a historical projection. Current-market rows remain
                            withheld; nothing is substituted.
                          </p>
                          <button type="button" className="screener-control" onClick={() => { void history.refetch(); }}>
                            Retry historical rows
                          </button>
                        </>
                      ) : gate.state !== "replay" ? (
                        <>
                          <strong>{isError ? "Historical projection withheld" : "Historical projection pending"}</strong>
                          <p>
                            {isError
                              ? "The session check failed, so no historical rows are requested."
                              : "Rows are requested only after the backend confirms a replay session."}
                          </p>
                        </>
                      ) : (
                        <>
                          <strong>No recorded Screener rows at this cursor</strong>
                          <p>
                            {EMPTY_REASON[emptyReason ?? ""] ?? "The active replay source has no matching admitted rows."}
                            {" "}Current-market quotes are withheld and nothing is substituted.
                          </p>
                        </>
                      )}
                    </div>
                  </div>
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <footer className="screener-footer">
        <span>{gate.state === "replay" ? "Recorded data" : "No market request issued"}</span>
        <span>{recorded ? `${recorded.row_count} recorded row${recorded.row_count === 1 ? "" : "s"}` : "Current-market rows withheld"}</span>
        <span>Live trading remains off</span>
      </footer>
    </section>
  );
}
