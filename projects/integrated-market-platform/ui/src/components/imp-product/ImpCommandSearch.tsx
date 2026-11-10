import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { ImpIcon, type ImpIconName } from "../../platform/ImpIcon";
import type { PrimaryNavId } from "../NavShell";

export const IMP_COMMAND_SEARCH_INPUT_ID = "imp-command-search-input";

export type GlobalSearchTarget = PrimaryNavId | "settings" | "diagnostics";

const TICKER_PATTERN = /^[A-Z][A-Z0-9.\-]{0,15}$/;

type Destination = {
  key: string;
  label: string;
  hint: string;
  icon: ImpIconName;
  target?: GlobalSearchTarget;
  path?: string;
};

const PANEL_DESTINATIONS: Destination[] = [
  { key: "screener", label: "Screener", hint: "Focus the permanent Main Screener", icon: "screener", target: "screener" },
  { key: "portfolio", label: "Portfolio", hint: "Open positions, orders and performance", icon: "portfolio", target: "portfolio" },
  { key: "research", label: "Research", hint: "Models, evidence, backtests and Lab", icon: "research", target: "research" },
  { key: "settings", label: "Settings", hint: "Providers, preferences and saved workspaces", icon: "settings", target: "settings" },
  { key: "diagnostics", label: "Diagnostics", hint: "Service health, freshness and logs", icon: "diagnostics", target: "diagnostics" },
];

function normalizeQuery(raw: string): string {
  return raw.trim().toUpperCase();
}

/** Compact global symbol/tool search. It is a utility, never a Command page. */
export function ImpCommandSearch({ onOpenPanel }: { onOpenPanel: (target: GlobalSearchTarget) => void }) {
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [focused, setFocused] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const normalized = normalizeQuery(query);

  const suggestions = useMemo<Destination[]>(() => {
    const panelMatches = PANEL_DESTINATIONS.filter((destination) =>
      destination.label.toLowerCase().includes(normalized.toLowerCase()),
    );
    if (!normalized) return panelMatches;
    const tickerMatches: Destination[] = TICKER_PATTERN.test(normalized)
      ? [
          {
            key: "screen-ticker",
            label: `Screen ${normalized}`,
            hint: "Search this symbol in the Main Screener",
            icon: "screener",
            path: `/screener?q=${encodeURIComponent(normalized)}`,
          },
          {
            key: "workspace-ticker",
            label: `Open ${normalized} workspace`,
            hint: "Instrument panel beside the Screener",
            icon: "chart",
            path: `/workspace/${encodeURIComponent(normalized)}`,
          },
        ]
      : [];
    return [...tickerMatches, ...panelMatches].slice(0, 7);
  }, [normalized]);

  useEffect(() => {
    setActiveIndex(0);
  }, [normalized]);

  function choose(destination: Destination) {
    if (destination.target) onOpenPanel(destination.target);
    else if (destination.path) navigate(destination.path);
    setQuery("");
    setFocused(false);
  }

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!normalized) return;
    const exact = PANEL_DESTINATIONS.find(
      (candidate) => normalizeQuery(candidate.label) === normalized,
    );
    if (exact?.target) {
      choose(exact);
      return;
    }
    if (suggestions[activeIndex]) {
      choose(suggestions[activeIndex]);
      return;
    }
    navigate(`/screener?q=${encodeURIComponent(normalized)}`);
    setFocused(false);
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
        placeholder="Search symbols, ideas, or ask IMP…"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        onFocus={() => {
          setFocused(true);
          setActiveIndex(0);
        }}
        onBlur={() => window.setTimeout(() => setFocused(false), 120)}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown" && suggestions.length > 0) {
            event.preventDefault();
            setActiveIndex((index) => Math.min(index + 1, suggestions.length - 1));
            return;
          }
          if (event.key === "ArrowUp" && suggestions.length > 0) {
            event.preventDefault();
            setActiveIndex((index) => Math.max(index - 1, 0));
            return;
          }
          if (event.key === "Enter" && suggestions[activeIndex]) {
            event.preventDefault();
            choose(suggestions[activeIndex]);
            return;
          }
          if (event.key === "Escape") {
            setFocused(false);
            event.currentTarget.blur();
          }
        }}
        aria-activedescendant={focused && suggestions[activeIndex] ? `imp-search-option-${activeIndex}` : undefined}
        aria-autocomplete="list"
        aria-controls="imp-command-search-menu"
        aria-expanded={focused && suggestions.length > 0}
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
              aria-selected={activeIndex === index}
              className={activeIndex === index ? "is-active" : undefined}
              onMouseEnter={() => setActiveIndex(index)}
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => choose(destination)}
            >
              <ImpIcon name={destination.icon} size={15} />
              <span>{destination.label}</span>
              <small>{destination.hint}</small>
            </button>
          ))}
        </div>
      ) : null}
    </form>
  );
}
