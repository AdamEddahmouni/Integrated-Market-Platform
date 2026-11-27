import { useDeferredValue, useState, type FormEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { useInstrumentSelectorQuery } from "../../api/hooks";
import { matchesInstrumentIdentity, workspacePathForInstrument } from "../../api/instrumentIdentity";
import { ImpIcon, type ImpIconName } from "../../platform/ImpIcon";
import { usePublishScreenerInstrument } from "../../platform/instrumentSelection";
import type { PrimaryNavId } from "../NavShell";
import type { Mode } from "../mode-session/types";

export const IMP_COMMAND_SEARCH_INPUT_ID = "imp-command-search-input";

export type GlobalSearchTarget = PrimaryNavId | "settings" | "diagnostics";

const TICKER_PATTERN = /^[A-Z][A-Z0-9.\-]{0,15}$/;

type Destination = {
  key: string;
  label: string;
  hint: string;
  icon: ImpIconName;
  target?: GlobalSearchTarget;
  action?: "screen" | "workspace";
  paperOnly?: boolean;
};

const PANEL_DESTINATIONS: Destination[] = [
  { key: "command", label: "Command", hint: "Paper financials, trader status and current activity", icon: "monitor", target: "command", paperOnly: true },
  { key: "screener", label: "Screener", hint: "Focus the permanent Main Screener", icon: "screener", target: "screener" },
  { key: "workspace", label: "Workspace", hint: "Open the selected instrument analysis", icon: "dock", target: "workspace" },
  { key: "activity", label: "Autonomous Activity", hint: "Recorded decisions, intents, fills and refusals", icon: "activity", target: "activity", paperOnly: true },
  { key: "portfolio", label: "Portfolio", hint: "Open positions, orders and performance", icon: "portfolio", target: "portfolio" },
  { key: "research", label: "Research", hint: "Models, evidence, backtests and Lab", icon: "research", target: "research" },
  { key: "settings", label: "Settings", hint: "Providers, preferences and saved workspaces", icon: "settings", target: "settings" },
  { key: "diagnostics", label: "Diagnostics", hint: "Service health, freshness and logs", icon: "diagnostics", target: "diagnostics" },
];

function normalizeQuery(raw: string): string {
  return raw.trim().toUpperCase();
}

/** Compact global symbol/tool search. It is a utility, never a Command page. */
export function ImpCommandSearch({ onOpenPanel, mode }: { onOpenPanel: (target: GlobalSearchTarget) => void; mode: Mode }) {
  const navigate = useNavigate();
  const { search } = useLocation();
  const publishInstrument = usePublishScreenerInstrument();
  const [query, setQuery] = useState("");
  const [focused, setFocused] = useState(false);
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const normalized = normalizeQuery(query);
  const lookupQuery = useDeferredValue(normalized);
  const looksLikeSymbol = TICKER_PATTERN.test(normalized);
  const lookup = useInstrumentSelectorQuery(lookupQuery, focused && TICKER_PATTERN.test(lookupQuery));
  const checking = looksLikeSymbol && (lookupQuery !== normalized || lookup.isLoading);
  const verified = looksLikeSymbol && !checking && !lookup.isError &&
    lookup.data?.results.some((result) => matchesInstrumentIdentity(normalized, result));
  const panelMatches = PANEL_DESTINATIONS.filter((destination) =>
    (!destination.paperOnly || mode === "PAPER") && normalizeQuery(destination.label).includes(normalized));
  const prefixMatches = panelMatches.filter((destination) => normalizeQuery(destination.label).startsWith(normalized));
  const otherPanelMatches = panelMatches.filter((destination) => !prefixMatches.includes(destination));

  const tickerMatches: Destination[] = verified ? [
    { key: "screen-ticker", label: `Screen ${normalized}`, hint: "Search the Main Screener", icon: "screener", action: "screen" },
    { key: "workspace-ticker", label: `Open ${normalized} Workspace`, hint: "Instrument panel beside the Screener", icon: "chart", action: "workspace" },
  ] : [];
  const suggestions = [...prefixMatches, ...tickerMatches, ...otherPanelMatches];
  const activeIndex = Math.max(0, suggestions.findIndex(({ key }) => key === activeKey));

  function choose(destination: Destination) {
    if (destination.target) onOpenPanel(destination.target);
    else if (destination.action) {
      const params = new URLSearchParams();
      const universe = new URLSearchParams(search).get("universe");
      if (universe) params.set("universe", universe);
      if (destination.action === "screen") {
        params.set("q", normalized);
        navigate({ pathname: "/screener", search: params.toString() });
      } else {
        publishInstrument(normalized);
        navigate({ pathname: workspacePathForInstrument(normalized), search: params.toString() });
      }
    }
    setQuery("");
    setFocused(false);
  }

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (focused && suggestions[activeIndex]) choose(suggestions[activeIndex]);
  };

  return (
    <form className="imp-command-search" onSubmit={onSubmit} role="search">
      <ImpIcon name="search" size={15} className="imp-command-search-icon" />
      <label className="sr-only" htmlFor={IMP_COMMAND_SEARCH_INPUT_ID}>
        Search symbols, panels, or tools
      </label>
      <input
        id={IMP_COMMAND_SEARCH_INPUT_ID}
        type="search"
        name="q"
        placeholder="Search symbols or panels"
        value={query}
        onChange={(event) => {
          setQuery(event.target.value);
          setActiveKey(null);
          setFocused(true);
        }}
        onFocus={() => {
          setFocused(true);
          setActiveKey(null);
        }}
        onBlur={() => setFocused(false)}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown" && suggestions.length > 0) {
            event.preventDefault();
            setActiveKey(suggestions[Math.min(activeIndex + 1, suggestions.length - 1)].key);
            return;
          }
          if (event.key === "ArrowUp" && suggestions.length > 0) {
            event.preventDefault();
            setActiveKey(suggestions[Math.max(activeIndex - 1, 0)].key);
            return;
          }
          if (event.key === "Enter" && suggestions[activeIndex]) {
            event.preventDefault();
            choose(suggestions[activeIndex]);
            return;
          }
          if (event.key === "Escape") {
            event.preventDefault();
            setFocused(false);
          }
        }}
        aria-activedescendant={focused && suggestions[activeIndex] ? `imp-search-option-${activeIndex}` : undefined}
        aria-autocomplete="list"
        aria-controls={focused && suggestions.length > 0 ? "imp-command-search-menu" : undefined}
        autoComplete="off"
        spellCheck={false}
      />
      {focused && suggestions.length > 0 ? (
        <div id="imp-command-search-menu" className="imp-command-search-menu" role="listbox" aria-label="Search suggestions">
          {suggestions.map((destination, index) => (
            <button
              key={destination.key}
              id={`imp-search-option-${index}`}
              type="button"
              role="option"
              tabIndex={-1}
              aria-selected={activeIndex === index}
              className={activeIndex === index ? "is-active" : undefined}
              onMouseEnter={() => setActiveKey(destination.key)}
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => choose(destination)}
            >
              <ImpIcon name={destination.icon} size={15} />
              <span>{destination.label}</span>
              <small>{destination.hint}</small>
            </button>
          ))}
        </div>
      ) : focused ? (
        <div className="imp-command-search-menu imp-command-search-status" role="status">
          {checking ? "Checking symbols…" : lookup.isError && looksLikeSymbol ? "Symbol lookup unavailable" : "No matches"}
        </div>
      ) : null}
    </form>
  );
}
