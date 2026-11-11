import type { ScreenerFilter } from "../../api/screener";

/**
 * An empty result that says what produced it and offers the two actions that can recover it.
 * The message names the filters and the search independently, so "no match" is never ambiguous.
 */
export function ScreenerEmptyState({ search, filters, describe, onClearFilters, onClearSearch }: {
  search: string;
  filters: ScreenerFilter[];
  describe: (rule: ScreenerFilter) => string;
  onClearFilters: () => void;
  onClearSearch: () => void;
}) {
  const active = search.trim();
  const what = filters.length && active ? "these filters and this search" : filters.length ? "these filters" : "this search";
  return <div className="screener-message screener-empty">
    <p>No instruments match {what}.</p>
    {filters.length > 0 && <ul className="screener-empty-rules" aria-label="Active filters">
      {filters.map((rule) => <li key={rule.id}>{describe(rule)}</li>)}
    </ul>}
    <div className="screener-popover-actions">
      {filters.length > 0 && <button type="button" onClick={onClearFilters}>Clear filters</button>}
      {active && <button type="button" onClick={onClearSearch}>Clear search</button>}
    </div>
  </div>;
}
