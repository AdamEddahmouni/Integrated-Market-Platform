import type { MouseEvent } from "react";
import type { ScreenerUniverse } from "../../api/screener";
import type { ScreenerDensity } from "./screenerDensity";

/** The Screener's top toolbar: universe choice, session state, density and the page actions. */
export type ScreenerToolbarProps = {
  universe: ScreenerUniverse;
  universes: { id: ScreenerUniverse; label: string }[];
  onUniverse: (next: ScreenerUniverse) => void;
  session: string;
  sessionTitle: string;
  selectedName: string;
  changed: boolean;
  persistenceAvailable: boolean;
  screensOpen: boolean;
  onScreens: (event: MouseEvent<HTMLButtonElement>) => void;
  onSave: (event: MouseEvent<HTMLButtonElement>) => void;
  columnsOpen: boolean;
  onColumns: (event: MouseEvent<HTMLButtonElement>) => void;
  onExport: () => void;
  exportDisabled: boolean;
  exportTitle: string;
  previewOpen: boolean;
  onTogglePreview: () => void;
  density: ScreenerDensity;
  onDensity: (next: ScreenerDensity) => void;
  onRowDetail: () => void;
  rowDetailEnabled: boolean;
  onCommands: () => void;
  onHelp: () => void;
  compact?: boolean;
};

export function ScreenerToolbar({
  universe, universes, onUniverse, session, sessionTitle, selectedName, changed, persistenceAvailable,
  screensOpen, onScreens, onSave, columnsOpen, onColumns, onExport, exportDisabled, exportTitle,
  previewOpen, onTogglePreview, density, onDensity, onRowDetail, rowDetailEnabled, onCommands, onHelp, compact = false,
}: ScreenerToolbarProps) {
  return <div className="screener-toolbar">
    <label>Universe <select aria-label="Screener universe" value={universe}
      onChange={(event) => onUniverse(event.target.value as ScreenerUniverse)}>
      {universes.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
    </select></label>
    {!compact ? <span title={sessionTitle}>Session <strong>{session}</strong></span> : null}
    {/* Density is per viewer and survives reload; the grid measures the height it produces. */}
    <label>Rows <select aria-label="Row density" value={density} onChange={(event) => onDensity(event.target.value as ScreenerDensity)}>
      <option value="compact">Compact</option>
      <option value="comfortable">Comfortable</option>
    </select></label>
    <div className="screener-toolbar-end">
      <button type="button" className="screener-control" onClick={onScreens} aria-expanded={screensOpen} aria-haspopup="dialog">{selectedName}{changed ? " *" : ""} ▾</button>
      <button type="button" className="screener-control screener-primary" disabled={!persistenceAvailable} onClick={onSave}>Save</button>
      <button type="button" className="screener-control" onClick={onColumns} aria-expanded={columnsOpen} aria-haspopup="dialog">Columns</button>
      <button type="button" className="screener-control" disabled={!rowDetailEnabled} onClick={onRowDetail}
        title={rowDetailEnabled ? "Show every visible column's value with its source, state and basis" : "Select a row to see its field detail"}>Row detail</button>
      <button type="button" className="screener-control" disabled={exportDisabled} title={exportTitle} onClick={onExport}>Export</button>
      <button type="button" className="screener-control" aria-pressed={previewOpen} onClick={onTogglePreview}>Preview</button>
      <button type="button" className="screener-control" onClick={onCommands} aria-haspopup="dialog" aria-keyshortcuts="Alt+K" title="Command palette (Alt+K)">Commands</button>
      {!compact ? <button type="button" className="screener-control" onClick={onHelp} aria-haspopup="dialog" title="Keyboard shortcuts (?)">Shortcuts</button> : null}
    </div>
  </div>;
}
