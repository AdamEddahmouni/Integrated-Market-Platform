import type { ScreenerUniverse } from "../../api/screener";

/** Structural types: the page owns the real config types and passes richer objects. */
type ElementRef = { current: HTMLDivElement | null };
type CatalogEntry = { label: string; type: string; operators: string[] };
type FilterChoice = { field: string; label: string; category: string };
type SavedScreen = { id: string; name: string; universe: ScreenerUniverse };
type Preset = { id: string; name: string; universe?: ScreenerUniverse | null; status: string; reason?: string | null };
type ConfigView = { saved: SavedScreen[]; presets: Preset[]; universes: { id: string; label: string }[] };
export type SaveMode = "save" | "save-as" | "rename" | null;

const OPERATOR_LABELS: Record<string, string> = { eq: "Equals", ne: "Not equals", gt: "Greater than", gte: "At least", lt: "Less than", lte: "At most", between: "Between", in: "In", not_in: "Not in", contains: "Contains" };

/** The Add/Edit filter picker: a catalogue search, then the rule's operator and value. */
export function FilterPopover({ popoverRef, entry, draftField, draftOperator, draftValue, draftSecond, draftProblem, filterSearch, choices, onSearch, onBegin, onOperator, onValue, onSecond, onBack, onApply, onClose }: {
  popoverRef: ElementRef; entry: CatalogEntry | undefined; draftField: string; draftOperator: string; draftValue: string;
  draftSecond: string; draftProblem: string; filterSearch: string; choices: FilterChoice[];
  onSearch: (value: string) => void; onBegin: (field: string) => void; onOperator: (value: string) => void;
  onValue: (value: string) => void; onSecond: (value: string) => void; onBack: () => void; onApply: () => void; onClose: () => void;
}) {
  const categories = [...new Set(choices.map((item) => item.category))];
  return <div ref={popoverRef} className="screener-popover screener-filter-popover" role="dialog" aria-label={draftField ? "Edit filter" : "Add filter"}>
    <button type="button" className="screener-popover-close" onClick={onClose} aria-label="Close filter picker">×</button>
    {!draftField ? <><input autoFocus aria-label="Search filters" placeholder="Search filters..." value={filterSearch} onChange={(event) => onSearch(event.target.value)} />
      <p className="screener-popover-note">Rules combine with AND. OR groups need a server-side filter change.</p>
      <div className="screener-picker-list">{categories.map((category) => <div key={category}><h3>{category}</h3>{choices.filter((item) => item.category === category && item.label.toLowerCase().includes(filterSearch.toLowerCase())).map((item) => <button key={item.field} type="button" onClick={() => onBegin(item.field)}>{item.label}</button>)}</div>)}</div></> : <>
      <h3>{entry?.label}</h3>
      <label>Operator <select aria-label="Filter operator" value={draftOperator} onChange={(event) => onOperator(event.target.value)}>{entry?.operators.map((operator) => <option key={operator} value={operator}>{OPERATOR_LABELS[operator]}</option>)}</select></label>
      <label>Value <input autoFocus aria-label="Filter value" type={entry?.type === "number" ? "number" : "text"} value={draftValue}
        aria-invalid={Boolean(draftProblem)} aria-describedby={draftProblem ? "screener-filter-value-error" : undefined}
        onChange={(event) => onValue(event.target.value)} /></label>
      {draftOperator === "between" && <label>Maximum <input aria-label="Filter maximum" type="number" value={draftSecond}
        aria-invalid={Boolean(draftProblem)} aria-describedby={draftProblem ? "screener-filter-value-error" : undefined}
        onChange={(event) => onSecond(event.target.value)} /></label>}
      {draftProblem && <p className="screener-field-error" id="screener-filter-value-error" role="alert">{draftProblem}</p>}
      <div className="screener-popover-actions"><button type="button" onClick={onBack}>Back</button><button type="button" className="screener-primary" onClick={onApply} disabled={!draftValue.trim() || (draftOperator === "between" && !draftSecond.trim())}>Apply Filter</button></div></>}
  </div>;
}

/** Saved screens, built-in presets, and the actions for the selected screen. */
export function ScreensPopover({ popoverRef, config, screenSearch, onSearch, selectedSaved, selectedPreset, changed, configError, confirmDelete, deleting, duplicating, onOpenSaved, onOpenPreset, onDuplicate, onRename, onAskDelete, onKeepScreen, onDelete, onResetPreset, onClose }: {
  popoverRef: ElementRef; config: ConfigView | undefined; screenSearch: string; onSearch: (value: string) => void;
  selectedSaved: SavedScreen | undefined; selectedPreset: Preset | undefined; changed: boolean; configError: string;
  confirmDelete: boolean; deleting: boolean; duplicating: boolean;
  onOpenSaved: (item: SavedScreen) => void; onOpenPreset: (item: Preset) => void; onDuplicate: () => void; onRename: () => void;
  onAskDelete: () => void; onKeepScreen: () => void; onDelete: () => void; onResetPreset: () => void; onClose: () => void;
}) {
  const matches = (name: string) => name.toLowerCase().includes(screenSearch.trim().toLowerCase());
  const saved = config?.saved ?? [];
  const presets = config?.presets ?? [];
  return <div ref={popoverRef} className="screener-popover screener-screen-popover" role="dialog" aria-label="Saved screens">
    <button type="button" className="screener-popover-close" onClick={onClose} aria-label="Close saved screens">×</button>
    <input autoFocus aria-label="Search screens" placeholder="Search screens..." value={screenSearch} onChange={(event) => onSearch(event.target.value)} />
    <h3>My Screens</h3>{saved.filter((item) => matches(item.name)).length ? saved.filter((item) => matches(item.name)).map((item) => <button key={item.id} type="button" onClick={() => onOpenSaved(item)}>{item.name} · {config?.universes.find((spec) => spec.id === item.universe)?.label ?? item.universe}</button>) : <span className="screener-popover-note">{screenSearch.trim() ? "No screens match this search" : "No personal screens"}</span>}
    <h3>Built-in</h3>{presets.filter((item) => item.status === "SUPPORTED" && matches(item.name)).map((item) => <button key={item.id} type="button" onClick={() => onOpenPreset(item)}>{item.name}</button>)}
    {/* Screens that cannot run yet say why in the list itself, not only on hover; no setting turns them on. */}
    {presets.some((item) => item.status !== "SUPPORTED") && <><h3>Not available yet</h3>
      {presets.filter((item) => item.status !== "SUPPORTED" && matches(item.name)).map((item) => <div key={item.id} className="screener-preset-unavailable">
        <button type="button" disabled aria-describedby={`screener-preset-reason-${item.id}`}>{item.name}</button>
        <small id={`screener-preset-reason-${item.id}`}>{item.reason ?? "Its condition needs data the universe snapshot does not carry."}</small></div>)}</>}
    {configError && <p className="screener-field-error" role="alert">{configError}</p>}
    {selectedSaved && (confirmDelete
      ? <div className="screener-confirm-delete" role="group" aria-label={`Delete ${selectedSaved.name}`}>
          <p>Delete “{selectedSaved.name}”? Its filters, columns and widths are removed. This cannot be undone.</p>
          <div className="screener-popover-actions">
            <button type="button" onClick={onKeepScreen}>Keep screen</button>
            <button type="button" className="screener-danger" disabled={deleting} aria-busy={deleting || undefined}
              onClick={onDelete}>{deleting ? "Deleting…" : "Delete screen"}</button>
          </div>
        </div>
      : <div className="screener-popover-actions"><button type="button" disabled={duplicating} aria-busy={duplicating || undefined}
          onClick={onDuplicate}>{duplicating ? "Duplicating…" : "Duplicate"}</button><button type="button" onClick={onRename}>Rename</button><button type="button" onClick={onAskDelete}>Delete</button></div>)}
    {selectedPreset && changed && <button type="button" onClick={onResetPreset}>Reset preset</button>}
  </div>;
}

/** Column visibility, order and pinning, plus the user's saved column views. */
export function ColumnsPopover({ popoverRef, columnOrder, availableKeys, columnLabel, columnVisibility, columnSearch, pinning, savedViews, viewName, editingViewId, viewBusy, viewError, onSearch, onModify, onMove, onPin, onResetView, onChooseView, onViewName, onSaveView, onCancelEdit, onRenameView, onDeleteView, onClose }: {
  popoverRef: ElementRef; columnOrder: string[]; availableKeys: string[]; columnLabel: (key: string) => string;
  columnVisibility: Record<string, boolean>; columnSearch: string; pinning: { left?: string[]; right?: string[] };
  savedViews: { id: string; name: string }[]; viewName: string; editingViewId: string | null; viewBusy: boolean; viewError: string;
  onSearch: (value: string) => void; onModify: (key: string, visible: boolean) => void; onMove: (key: string, direction: number) => void;
  onPin: (key: string) => void; onResetView: () => void; onChooseView: (name: string) => void; onViewName: (value: string) => void;
  onSaveView: () => void; onCancelEdit: () => void; onRenameView: (item: { id: string; name: string }) => void;
  onDeleteView: (id: string) => void; onClose: () => void;
}) {
  return <div ref={popoverRef} className="screener-popover screener-column-popover" role="dialog" aria-label="Configure columns">
    <button type="button" className="screener-popover-close" onClick={onClose} aria-label="Close columns">×</button>
    <input autoFocus aria-label="Search columns" placeholder="Search columns..." value={columnSearch} onChange={(event) => onSearch(event.target.value)} />
    <div className="screener-column-list">{columnOrder.filter((key) => availableKeys.includes(key) && columnLabel(key).toLowerCase().includes(columnSearch.toLowerCase())).map((key) => <div className="screener-column-item" key={key}>
      <label><input type="checkbox" checked={columnVisibility[key] !== false} disabled={key === "symbol"} onChange={(event) => onModify(key, event.target.checked)} />{columnLabel(key)}</label>
      <button type="button" onClick={() => onMove(key, -1)} aria-label={`Move ${columnLabel(key)} up`}>↑</button><button type="button" onClick={() => onMove(key, 1)} aria-label={`Move ${columnLabel(key)} down`}>↓</button>
      <button type="button" onClick={() => onPin(key)} aria-label={`${pinning.left?.includes(key) ? "Unpin" : "Pin"} ${columnLabel(key)}`}>{pinning.left?.includes(key) ? "●" : "○"}</button>
    </div>)}</div><button type="button" onClick={onResetView}>Reset to view default</button>
    <div className="screener-view-save">
      <h3>My views</h3>
      <label>View name <input aria-label="View name" maxLength={40} placeholder="Name these columns"
        value={viewName} onChange={(event) => onViewName(event.target.value)} /></label>
      <div className="screener-popover-actions">
        <button type="button" className="screener-primary" disabled={!viewName.trim() || viewBusy}
          onClick={onSaveView}>{viewBusy ? "Saving…" : editingViewId ? "Save new name" : "Save view"}</button>
        {editingViewId && <button type="button" onClick={onCancelEdit}>Cancel</button>}
      </div>
      {savedViews.length > 0 && <ul className="screener-view-list">{savedViews.map((item) => <li key={item.id}>
        <button type="button" onClick={() => onChooseView(item.name)}>{item.name}</button>
        <button type="button" aria-label={`Rename view ${item.name}`} onClick={() => onRenameView(item)}>Rename</button>
        <button type="button" aria-label={`Delete view ${item.name}`} onClick={() => onDeleteView(item.id)}>×</button>
      </li>)}</ul>}
      {viewError && <p className="screener-field-error" role="alert">{viewError}</p>}
    </div>
  </div>;
}

/** The modal Save / Save As / Rename dialog. */
export function SaveScreenDialog({ dialogRef, mode, name, error, canSaveAs, onName, onSave, onCancel, onSaveAs }: {
  dialogRef: ElementRef; mode: Exclude<SaveMode, null>; name: string; error: string; canSaveAs: boolean;
  onName: (value: string) => void; onSave: () => void; onCancel: () => void; onSaveAs: () => void;
}) {
  return <div className="screener-modal-backdrop"
    // A press outside the dialog cancels; the press target must be the backdrop itself, not a child.
    onPointerDown={(event) => { if (event.target === event.currentTarget) onCancel(); }}>
    <div className="screener-save-dialog" ref={dialogRef} role="dialog" aria-modal="true" aria-label="Save screen" onKeyDown={(event) => { if (event.key === "Escape") { event.stopPropagation(); onCancel(); } }}>
    <h2>{mode === "rename" ? "Rename Screen" : mode === "save-as" ? "Save As" : "Save Screen"}</h2>
    <label>Screen name <input aria-label="Screen name" value={name} onChange={(event) => onName(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") onSave(); }} /></label>
    {error && <p role="alert">{error}</p>}
    <div className="screener-popover-actions"><button type="button" onClick={onCancel}>Cancel</button><button type="button" className="screener-primary" disabled={!name.trim()} onClick={onSave}>Save</button></div>
    {canSaveAs && <button type="button" onClick={onSaveAs}>Save As</button>}
    </div></div>;
}
