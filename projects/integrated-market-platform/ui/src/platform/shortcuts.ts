export const SCREENER_SEARCH_INPUT_ID = "screener-search-input";

/**
 * The Screener's own shortcuts. The in-page help renders this list, so the map and the help cannot drift.
 * The Alt prefixes keep these away from the grid's letter type-ahead.
 */
export type ScreenerShortcut = { keys: string; label: string; description: string };

export const SCREENER_SHORTCUTS: readonly ScreenerShortcut[] = [
  { keys: "/", label: "Search", description: "Focus the instrument search" },
  { keys: "Alt+K", label: "Commands", description: "Open the command palette" },
  { keys: "Alt+F", label: "Filters", description: "Open or close the filter picker" },
  { keys: "Alt+C", label: "Columns", description: "Open or close the columns popover" },
  { keys: "Alt+S", label: "Screens", description: "Open or close the saved screens list" },
  { keys: "Alt+P", label: "Preview", description: "Show or hide the quick preview" },
  { keys: "Alt+O", label: "Panels", description: "Focus the Open Panels row" },
  { keys: "Alt+D", label: "Row detail", description: "Show the selected row's field detail" },
  { keys: "?", label: "Shortcuts", description: "Show or close this list" },
];
