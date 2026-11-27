import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import noData from "../../assets/imp/no-data.svg";
import { SCREENER_SEARCH_INPUT_ID } from "../../platform/shortcuts";
import { usePublishScreenerInstrument } from "../../platform/instrumentSelection";
import type { ScreenerUniverse } from "../../api/screener";
import { workspacePathForInstrument } from "../../api/instrumentIdentity";
import { fetchScreenerHistory, type ScreenerHistoryRow } from "../../api/screenerHistory";
import { priceText, universeText } from "./screenerText";
import { csvFileName, csvText, downloadCsv, type CsvCell } from "./screenerCsv";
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

/** The recorded columns; a replay table can only offer what the recording actually holds. */
type ReplayColumn = "symbol" | "company" | "session" | "last" | "change_pct" | "volume" | "source";
type SortKey = "symbol" | "company" | "session_date" | "last" | "change_pct" | "volume" | "market_session" | "provider";
const COLUMNS: ReadonlyArray<{ key: ReplayColumn; sort: SortKey; label: string; numeric: boolean }> = [
  { key: "symbol", sort: "symbol", label: "Symbol", numeric: false },
  { key: "company", sort: "company", label: "Name", numeric: false },
  { key: "session", sort: "session_date", label: "Session / as of", numeric: false },
  { key: "last", sort: "last", label: "Last", numeric: true },
  { key: "change_pct", sort: "change_pct", label: "Change", numeric: true },
  { key: "volume", sort: "volume", label: "Session volume (cumulative)", numeric: true },
  { key: "source", sort: "provider", label: "Source", numeric: false },
];
const ALL_COLUMNS: ReplayColumn[] = COLUMNS.map((column) => column.key);

function sortValue(row: ScreenerHistoryRow, key: SortKey): string | number | null {
  if (key === "symbol") return row.symbol;
  if (key === "company") return row.company;
  if (key === "session_date") return row.session_date;
  if (key === "last") return row.last;
  if (key === "change_pct") return row.change_pct;
  if (key === "volume") return row.volume;
  if (key === "market_session") return row.market_session;
  return row.source.provider;
}

function cellValue(row: ScreenerHistoryRow, column: ReplayColumn): CsvCell {
  if (column === "symbol") return row.symbol;
  if (column === "company") return row.company;
  if (column === "session") return `${row.session_date} ${row.as_of}`;
  if (column === "last") return row.last;
  if (column === "change_pct") return row.change_pct;
  if (column === "volume") return row.volume;
  return row.source.provider;
}

/** One recorded cell; every value names its basis so a replay figure is never read as a current one. */
function Cell({ row, column }: { row: ScreenerHistoryRow; column: ReplayColumn }) {
  if (column === "symbol") return <span className="screener-replay-symbol">{row.symbol}</span>;
  if (column === "company") return <span title={row.company ? undefined : "Name not in recording"}>{row.company ?? "—"}</span>;
  if (column === "session") {
    return <span className="screener-replay-session"><span>{formatSessionDate(row.session_date)}</span>
      <small title={row.as_of}>{formatAsOf(row.as_of, false)}</small></span>;
  }
  if (column === "last") return <>{row.last == null ? "—" : `$${priceText(row.last)}`}</>;
  if (column === "change_pct") {
    const tone = row.change_pct != null && row.change_pct > 0 ? "screener-replay-positive"
      : row.change_pct != null && row.change_pct < 0 ? "screener-replay-negative" : "";
    return <span className={tone}>{changeText(row.change_pct)}</span>;
  }
  if (column === "volume") return <>{row.volume == null ? "—" : volume.format(row.volume)}</>;
  return <span className="screener-replay-source" title={row.source.id}>{row.source.provider}</span>;
}

/**
 * Replay-safe Main Screener. The current-market `/screener` route stays refused
 * during replay; this surface reads only the separate historical projection
 * backed by admitted bars visible at the replay cursor. It never mounts the live
 * grid or substitutes a current quote for history, so its sorting, filtering,
 * columns, export and row detail work only on the fields the recording holds.
 */
export function ScreenerReplaySurface({ gate, embedded = false }: { gate: ScreenerSessionGate; embedded?: boolean }) {
  const [params, setParams] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const publishInstrument = usePublishScreenerInstrument();
  const universeFromUrl = UNIVERSES.find((item) => item.id === params.get("universe"))?.id;
  const [universe, setUniverse] = useState<ScreenerUniverse>(universeFromUrl ?? "US_EQUITIES");
  const searchFromUrl = params.get("q") ?? "";
  const [search, setSearch] = useState(searchFromUrl);
  // Typing updates the URL immediately but the request waits for a pause, so a word is one request.
  const [querySearch, setQuerySearch] = useState(searchFromUrl);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [sort, setSort] = useState<{ key: SortKey; descending: boolean }>({ key: "symbol", descending: false });
  const [visibleColumns, setVisibleColumns] = useState<Set<ReplayColumn>>(() => new Set(ALL_COLUMNS));
  const [sourceFilter, setSourceFilter] = useState("ALL");
  const [columnsOpen, setColumnsOpen] = useState(false);
  const [pageVisible, setPageVisible] = useState(() => typeof document === "undefined" || document.visibilityState !== "hidden");
  const typeAhead = useRef({ text: "", until: 0 });
  const gridRef = useRef<HTMLTableElement>(null);
  useEffect(() => {
    if (params.has("q") || location.pathname === "/screener") setSearch(searchFromUrl);
    if (universeFromUrl) setUniverse(universeFromUrl);
  }, [location.pathname, params, searchFromUrl, universeFromUrl]);
  useEffect(() => {
    const timer = window.setTimeout(() => setQuerySearch(search.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [search]);
  // A hidden window is not watched: replay polling resumes when the tab is visible again.
  useEffect(() => {
    const update = () => setPageVisible(document.visibilityState !== "hidden");
    document.addEventListener("visibilitychange", update);
    return () => document.removeEventListener("visibilitychange", update);
  }, []);
  const isError = gate.state === "error";
  const badge = isError ? "UNAVAILABLE" : gate.state === "checking" ? "VERIFYING" : "REPLAY";
  const scope = gate.scope?.length ? gate.scope.join(", ") : "No instrument scope reported";
  const history = useQuery({
    queryKey: ["main-screener-history", gate.dataMode ?? "UNKNOWN", universe, querySearch, gate.asOf ?? ""],
    queryFn: ({ signal }) => fetchScreenerHistory(universe, querySearch, signal),
    enabled: gate.state === "replay",
    staleTime: 5_000,
    refetchInterval: gate.state === "replay" && pageVisible ? 5_000 : false,
    retry: 1,
  });
  const projection = gate.state === "replay" ? history.data : undefined;
  const loading = gate.state === "replay" && history.isPending;
  const failed = gate.state === "replay" && history.isError;
  const recorded = failed ? undefined : projection;
  const rows = useMemo(() => recorded?.rows ?? [], [recorded]);
  const emptyReason = recorded?.unavailable_reason;
  const providers = useMemo(() => [...new Set(rows.map((row) => row.source.provider))].sort(), [rows]);
  const shownColumns = useMemo(() => COLUMNS.filter((column) => visibleColumns.has(column.key)), [visibleColumns]);
  const sortedRows = useMemo(() => {
    const list = rows.filter((row) => sourceFilter === "ALL" || row.source.provider === sourceFilter);
    list.sort((left, right) => {
      const a = sortValue(left, sort.key);
      const b = sortValue(right, sort.key);
      // A missing recorded value sorts last whichever way the column is ordered.
      if (a == null && b == null) return 0;
      if (a == null) return 1;
      if (b == null) return -1;
      const base = typeof a === "number" && typeof b === "number" ? a - b
        : String(a).localeCompare(String(b), "en", { numeric: true });
      return sort.descending ? -base : base;
    });
    return list;
  }, [rows, sort, sourceFilter]);
  const selected = sortedRows.find((row) => row.instrument.instrument_id === selectedId) ?? rows.find((row) => row.instrument.instrument_id === selectedId);
  const selectedIndex = sortedRows.findIndex((row) => row.instrument.instrument_id === selectedId);

  function workspaceLocation(row: ScreenerHistoryRow) {
    const next = new URLSearchParams();
    if (search.trim()) next.set("q", search.trim());
    next.set("universe", universe);
    return { pathname: workspacePathForInstrument(row.instrument.instrument_id), search: next.toString() };
  }

  function open(row: ScreenerHistoryRow) {
    setSelectedId(row.instrument.instrument_id);
    publishInstrument(row.instrument.instrument_id);
    navigate(workspaceLocation(row));
  }

  function selectAt(index: number) {
    if (!sortedRows.length) return;
    const target = Math.min(sortedRows.length - 1, Math.max(0, index));
    setSelectedId(sortedRows[target].instrument.instrument_id);
  }

  function sortBy(key: SortKey) {
    setSort((current) => ({ key, descending: current.key === key ? !current.descending : key !== "symbol" }));
  }

  // The same row-navigation keys as the live grid: arrows, pages, boundaries, type-ahead, Enter, Escape.
  function onGridKeyDown(event: KeyboardEvent<HTMLTableElement>) {
    const from = selectedIndex < 0 ? 0 : selectedIndex;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (selectedIndex < 0) { selectAt(0); return; }
      selectAt(from + (event.key === "ArrowDown" ? 1 : -1));
      return;
    }
    if (event.key === "PageDown" || event.key === "PageUp") {
      event.preventDefault();
      selectAt(from + (event.key === "PageDown" ? 10 : -10));
      return;
    }
    if (event.key === "Home" || event.key === "End") {
      event.preventDefault();
      selectAt(event.key === "Home" ? 0 : sortedRows.length - 1);
      return;
    }
    if (event.key === "Escape") { setSelectedId(null); return; }
    if (event.key === "Enter" && selected) { event.preventDefault(); open(selected); return; }
    if (event.key.length === 1 && /\S/.test(event.key) && !event.ctrlKey && !event.metaKey && !event.altKey) {
      const buffer = typeAhead.current.text + event.key;
      typeAhead.current = { text: buffer, until: Date.now() + 700 };
      const needle = buffer.toUpperCase();
      for (let offset = 1; offset <= sortedRows.length; offset += 1) {
        const index = (from + offset) % sortedRows.length;
        if (sortedRows[index]?.symbol.toUpperCase().startsWith(needle)) { selectAt(index); break; }
      }
    }
  }

  function exportRecording() {
    downloadCsv(csvFileName(`REPLAY_${universe}`, new Date(), { rows: sortedRows.length, total: recorded?.row_count }),
      csvText(shownColumns.map((column) => column.label),
        sortedRows.map((row) => shownColumns.map((column) => cellValue(row, column.key)))));
  }

  return (
    <section className="screener-page screener-replay-page" aria-label="Screener" data-session-gate={gate.state}>
      <header className="screener-topline">
        <div className="screener-brand">
          {!embedded ? <>
            <Link to="/screener" aria-label="IMP home">IMP</Link>
            <span className="screener-brand-divider" />
          </> : null}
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
        {!embedded ? <ExitPlatformButton className="screener-control" /> : null}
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
              setSourceFilter("ALL");
            }}
          >
            {UNIVERSES.map((item) => (
              <option key={item.id} value={item.id}>{item.label}</option>
            ))}
          </select>
        </label>
        <label>
          Source{" "}
          <select aria-label="Recorded source" value={sourceFilter} onChange={(event) => setSourceFilter(event.target.value)}>
            <option value="ALL">All recorded sources</option>
            {providers.map((provider) => <option key={provider} value={provider}>{provider}</option>)}
          </select>
        </label>
        <span>Session <strong>{gate.dataMode ?? "UNAVAILABLE"}</strong></span>
        <div className="screener-toolbar-end">
          {history.isFetching && !history.isPending ? <span role="status" className="screener-replay-updating">Updating recorded rows…</span> : null}
          <button type="button" className="screener-control" aria-expanded={columnsOpen} aria-haspopup="dialog"
            onClick={() => setColumnsOpen((open) => !open)}>Columns</button>
          <button type="button" className="screener-control" disabled={!sortedRows.length}
            title={sortedRows.length ? `Export ${sortedRows.length} recorded row${sortedRows.length === 1 ? "" : "s"} and the visible recording columns as CSV` : "No recorded rows to export"}
            onClick={exportRecording}>Export recording</button>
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
        {/* What replay deliberately leaves out, said here rather than discovered by looking for it. */}
        <span><small>Not in replay</small><strong>Saved screens, specialist panels, current-quote preview</strong></span>
      </div>

      {columnsOpen ? <div className="screener-popover screener-replay-columns" role="dialog" aria-label="Recorded columns">
        <h3>Recorded columns</h3>
        {COLUMNS.map((column) => <label key={column.key} className="screener-column-item">
          <input type="checkbox" checked={visibleColumns.has(column.key)} disabled={column.key === "symbol"}
            onChange={(event) => setVisibleColumns((current) => {
              const next = new Set(current);
              if (event.target.checked) next.add(column.key); else next.delete(column.key);
              return next;
            })} />
          {column.label}
        </label>)}
        <p className="screener-popover-note">Only the fields the recording holds are offered.</p>
        <div className="screener-popover-actions">
          <button type="button" onClick={() => setVisibleColumns(new Set(ALL_COLUMNS))}>Show all</button>
          <button type="button" onClick={() => setColumnsOpen(false)}>Done</button>
        </div>
      </div> : null}

      <div className="screener-replay-body">
        <div className="screener-replay-grid">
          <table className="screener-replay-table" role="grid" tabIndex={0} ref={gridRef}
            aria-label="Recorded screener rows" aria-rowcount={sortedRows.length + 1} aria-colcount={shownColumns.length}
            aria-activedescendant={selectedId ? `screener-replay-row-${selectedId}` : undefined}
            aria-busy={history.isFetching} onKeyDown={onGridKeyDown}>
            <caption className="sr-only">
              {sortedRows.length
                ? `Recorded historical Screener rows at ${formatAsOf(recorded?.as_of)}; not current-market data.`
                : "Historical Screener projection; no current-market values are shown."}
            </caption>
            <thead>
              <tr>
                {shownColumns.map((column) => (
                  <th key={column.key} scope="col" aria-sort={sort.key === column.sort ? sort.descending ? "descending" : "ascending" : "none"}
                    className={column.numeric ? undefined : "screener-replay-sortable"}>
                    <button type="button" className="screener-replay-sort" onClick={() => sortBy(column.sort)}
                      title={`Sort by ${column.label}`}>{column.label}
                      <span className="screener-sort" aria-hidden="true">{sort.key === column.sort ? sort.descending ? "▼" : "▲" : ""}</span>
                    </button>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {sortedRows.length ? sortedRows.map((row) => (
                <tr key={row.instrument.instrument_id} id={`screener-replay-row-${row.instrument.instrument_id}`}
                  role="row" tabIndex={0} aria-selected={row.instrument.instrument_id === selectedId}
                  onClick={() => setSelectedId(row.instrument.instrument_id)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter") { event.preventDefault(); open(row); }
                    else if (event.key === " ") { event.preventDefault(); setSelectedId(row.instrument.instrument_id); }
                  }}>
                  {shownColumns.map((column) => (
                    <td key={column.key} role="gridcell" className={`screener-replay-cell${column.numeric ? "" : " screener-replay-left"}`}>
                      <Cell row={row} column={column.key} />
                    </td>
                  ))}
                </tr>
              )) : (
                <tr>
                  <td colSpan={shownColumns.length}>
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
        {selected ? <aside className="screener-replay-detail" aria-label="Recorded row detail">
          <h2>{selected.symbol}</h2>
          <dl>
            <div><dt>Name</dt><dd>{selected.company ?? "Not in recording"}</dd></div>
            <div><dt>Session</dt><dd>{formatSessionDate(selected.session_date)} · {selected.market_session}</dd></div>
            <div><dt>As of</dt><dd>{formatAsOf(selected.as_of)}</dd></div>
            <div><dt>Last</dt><dd>{selected.last == null ? "—" : `$${priceText(selected.last)}`}</dd></div>
            <div><dt>Change</dt><dd>{changeText(selected.change_pct)}</dd></div>
            <div><dt>Volume</dt><dd>{selected.volume == null ? "—" : selected.volume.toLocaleString("en-US")}</dd></div>
            <div><dt>Row basis</dt><dd>{selected.row_basis}</dd></div>
            <div><dt>Change basis</dt><dd>{selected.change_basis}</dd></div>
            <div><dt>Volume basis</dt><dd>{selected.volume_basis}</dd></div>
            <div><dt>Source</dt><dd>{selected.source.provider} · {selected.source.id}</dd></div>
            <div><dt>Event</dt><dd>{selected.provenance.event_id}</dd></div>
            <div><dt>Source record</dt><dd>{selected.provenance.source_record_id}</dd></div>
          </dl>
          <p className="screener-replay-note">Recorded values only; no current quote is substituted.</p>
        </aside> : null}
      </div>
      <footer className="screener-footer">
        <span>{gate.state === "replay" ? "Recorded data" : "No market request issued"}</span>
        <span>{recorded ? `${recorded.row_count} recorded row${recorded.row_count === 1 ? "" : "s"}` : "Current-market rows withheld"}</span>
        <span>{sortedRows.length !== rows.length ? `${sortedRows.length} shown of ${rows.length} loaded` : `${sortedRows.length} shown`}</span>
        <span>Live trading remains off</span>
      </footer>
    </section>
  );
}
