import type { MouseEvent } from "react";
import type { ScreenerUniverse } from "../../api/screener";

/** The Screener's top toolbar: universe choice, session state and the five page actions. */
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
};

export function ScreenerToolbar({
  universe, universes, onUniverse, session, sessionTitle, selectedName, changed, persistenceAvailable,
  screensOpen, onScreens, onSave, columnsOpen, onColumns, onExport, exportDisabled, exportTitle,
  previewOpen, onTogglePreview,
}: ScreenerToolbarProps) {
  return <div className="screener-toolbar">
    <label>Universe <select aria-label="Screener universe" value={universe}
      onChange={(event) => onUniverse(event.target.value as ScreenerUniverse)}>
      {universes.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
    </select></label>
    <span title={sessionTitle}>Session <strong>{session}</strong></span>
    <div className="screener-toolbar-end">
      <button type="button" className="screener-control" onClick={onScreens} aria-expanded={screensOpen} aria-haspopup="dialog">{selectedName}{changed ? " *" : ""} ▾</button>
      <button type="button" className="screener-control screener-primary" disabled={!persistenceAvailable} onClick={onSave}>Save</button>
      <button type="button" className="screener-control" onClick={onColumns} aria-expanded={columnsOpen} aria-haspopup="dialog">Columns</button>
      <button type="button" className="screener-control" disabled={exportDisabled} title={exportTitle} onClick={onExport}>Export</button>
      <button type="button" className="screener-control" aria-pressed={previewOpen} onClick={onTogglePreview}>Preview</button>
    </div>
  </div>;
}
