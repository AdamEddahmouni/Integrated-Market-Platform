import { useState } from "react";
import { Link } from "react-router-dom";
import noData from "../../assets/imp/no-data.svg";
import { SCREENER_SEARCH_INPUT_ID } from "../../platform/shortcuts";
import type { ScreenerUniverse } from "../../api/screener";

export type ScreenerSessionGate = {
  state: "checking" | "replay" | "error";
  title: string;
  detail: string;
  dataMode?: string | null;
  asOf?: string | null;
  scope?: readonly string[];
  onRetry?: () => void;
};

const UNIVERSES: ReadonlyArray<{ id: ScreenerUniverse; label: string; short: string }> = [
  { id: "US_EQUITIES", label: "Stocks", short: "US equities" },
  { id: "US_ETFS", label: "ETFs", short: "US funds" },
  { id: "FUTURES", label: "Futures", short: "Contracts" },
  { id: "BONDS", label: "Bonds", short: "Fixed income" },
  { id: "CRYPTO", label: "Crypto", short: "Pairs" },
];

function formatAsOf(value: string | null | undefined): string {
  if (!value) return "Unavailable";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York",
    month: "short",
    day: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(date) + " ET";
}

/**
 * Replay-safe Main Screener. The backend refuses current-market `/screener`
 * during controlled replay and exposes no historical screener projection, so
 * this surface never mounts the live grid or issues a market query. It keeps
 * the Screener's navigation, universe scope, search, and the exact limitation
 * visible; no current quote is substituted for history.
 */
export function ScreenerReplaySurface({ gate }: { gate: ScreenerSessionGate }) {
  const [universe, setUniverse] = useState<ScreenerUniverse>("US_EQUITIES");
  const [search, setSearch] = useState("");
  const isError = gate.state === "error";
  const badge = isError ? "UNAVAILABLE" : gate.state === "checking" ? "VERIFYING" : "REPLAY";
  const scope = gate.scope?.length ? gate.scope.join(", ") : "No instrument scope reported";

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
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search is retained until a historical source exists /"
            autoComplete="off"
          />
        </label>
        <span className="screener-market-badge" data-tone={gate.state}>{badge}</span>
      </header>

      <div className="screener-toolbar">
        <label>
          Universe{" "}
          <select
            aria-label="Screener universe"
            value={universe}
            onChange={(event) => setUniverse(event.target.value as ScreenerUniverse)}
          >
            {UNIVERSES.map((item) => (
              <option key={item.id} value={item.id}>{item.label}</option>
            ))}
          </select>
        </label>
        <span>Session <strong>{gate.dataMode ?? "UNAVAILABLE"}</strong></span>
        <div className="screener-toolbar-end">
          <span className="screener-replay-readonly">Read-only replay boundary</span>
        </div>
      </div>

      <div className="screener-replay-banner" role="status" data-tone={gate.state}>
        <div>
          <strong>{gate.title}</strong>
          <p>{gate.detail}</p>
        </div>
        {gate.onRetry ? (
          <button type="button" className="screener-control screener-primary" onClick={gate.onRetry}>
            Retry session check
          </button>
        ) : null}
      </div>

      <div className="screener-replay-scope" aria-label="Replay session facts">
        <span><small>Data mode</small><strong>{gate.dataMode ?? "UNAVAILABLE"}</strong></span>
        <span><small>As of</small><strong>{formatAsOf(gate.asOf)}</strong></span>
        <span><small>Scope</small><strong>{scope}</strong></span>
        <span><small>Search</small><strong>{search.trim() ? search.trim() : "Not applied"}</strong></span>
      </div>

      <div className="screener-replay-grid">
        <table className="screener-replay-table">
          <caption className="sr-only">
            Historical Screener rows are unavailable; no values are shown.
          </caption>
          <thead>
            <tr>
              <th scope="col">Symbol</th>
              <th scope="col">Name</th>
              <th scope="col">Last</th>
              <th scope="col">Change</th>
              <th scope="col">Volume</th>
              <th scope="col">Source</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td colSpan={6}>
                <div className="screener-replay-empty">
                  <img src={noData} alt="" aria-hidden="true" />
                  <div>
                    <strong>No historical Screener rows in this session</strong>
                    <p>
                      Current-market quotes are withheld. The installed contract refuses
                      <code> /screener </code>
                      during controlled replay and does not expose a historical screener projection.
                      Nothing is substituted for it.
                    </p>
                    <ul aria-label="Universe availability">
                      {UNIVERSES.map((item) => (
                        <li key={item.id} data-selected={item.id === universe}>
                          <span>{item.label}</span>
                          <small>{item.short}</small>
                          <strong>Unavailable</strong>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <footer className="screener-footer">
        <span>No market request issued</span>
        <span>Historical projection unavailable</span>
        <span>Live trading remains off</span>
      </footer>
    </section>
  );
}
