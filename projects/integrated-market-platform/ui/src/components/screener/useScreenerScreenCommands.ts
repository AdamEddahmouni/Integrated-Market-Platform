import { useState } from "react";
import { deleteScreenerScreen, deleteScreenerView, saveScreenerScreen, saveScreenerView } from "../../api/screener";
import type { ScreenerUniverse } from "../../api/screener";

type ScreenPayload = Parameters<typeof saveScreenerScreen>[0];
type Snapshot = Omit<ScreenPayload, "name" | "universe" | "id" | "version">;
type SavedViewList = Awaited<ReturnType<typeof saveScreenerView>>["views"];
export type SaveMode = "save" | "save-as" | "rename" | null;

/** The definition a saved screen carries; the config's richer objects are assignable. */
type SavedDefinition = { id: string } & Pick<ScreenPayload, "name" | "universe" | "filters" | "view" | "sort" | "columns">;

export type ScreenCommandParams<S extends Snapshot> = {
  universe: ScreenerUniverse;
  saveMode: SaveMode;
  saveName: string;
  selectedSaved: SavedDefinition | undefined;
  viewName: string;
  editingViewId: string | null;
  columnOrder: string[];
  columnVisibility: Record<string, boolean>;
  availableKeys: string[];
  snapshot: () => S;
  onSaved: (response: Awaited<ReturnType<typeof saveScreenerScreen>>) => void;
  onDeleted: (response: Awaited<ReturnType<typeof deleteScreenerScreen>>) => void;
  onDuplicated: (response: Awaited<ReturnType<typeof saveScreenerScreen>>) => void;
  onViewsSaved: (views: SavedViewList) => void;
  onViewRemoved: (id: string) => void;
  resetViewDraft: () => void;
  describeScreenError: (error: unknown, action: "save" | "rename" | "delete") => string;
  describeViewError: (error: unknown) => string;
  setConfigError: (message: string) => void;
  setViewError: (message: string) => void;
};

/**
 * Screen and view persistence: save, rename, duplicate and delete, plus the busy flags.
 * The page keeps ownership of its state, cache updates and URL, and receives the responses.
 */
export function useScreenerScreenCommands<S extends Snapshot>({
  universe, saveMode, saveName, selectedSaved, viewName, editingViewId, columnOrder, columnVisibility, availableKeys,
  snapshot, onSaved, onDeleted, onDuplicated, onViewsSaved, onViewRemoved, resetViewDraft,
  describeScreenError, describeViewError, setConfigError, setViewError,
}: ScreenCommandParams<S>) {
  const [deleting, setDeleting] = useState(false);
  const [duplicating, setDuplicating] = useState(false);
  const [viewBusy, setViewBusy] = useState(false);

  const saveCurrent = async () => {
    const name = saveName.trim();
    if (!name) return;
    try {
      // Save and Rename update the selected screen in place; Save As always creates a new one.
      const screen = { ...(saveMode === "save" || saveMode === "rename" ? { id: selectedSaved?.id, version: 2 } : {}),
        name, universe, ...snapshot() };
      onSaved(await saveScreenerScreen(screen));
    } catch (error) { setConfigError(describeScreenError(error, saveMode === "rename" ? "rename" : "save")); }
  };

  const removeSaved = async () => {
    if (!selectedSaved) return;
    setDeleting(true);
    try {
      onDeleted(await deleteScreenerScreen(selectedSaved.id));
    } catch (error) {
      // The confirmation stays open so the reason is visible beside the button that failed.
      setConfigError(describeScreenError(error, "delete"));
    } finally { setDeleting(false); }
  };

  const saveView = async () => {
    const name = viewName.trim();
    if (!name) return;
    const columns = columnOrder.filter((key) => availableKeys.includes(key) && columnVisibility[key] !== false);
    if (!columns.length) { setViewError("Show at least one column before saving a view."); return; }
    setViewBusy(true);
    try {
      const response = await saveScreenerView({ ...(editingViewId ? { id: editingViewId } : {}), name, universe, columns });
      onViewsSaved(response.views);
      resetViewDraft();
    } catch (error) { setViewError(describeViewError(error)); }
    finally { setViewBusy(false); }
  };

  const removeView = async (id: string) => {
    try {
      const response = await deleteScreenerView(id);
      onViewsSaved(response.views);
      onViewRemoved(id);
    } catch (error) { setViewError(describeViewError(error)); }
  };

  // Duplicate copies the saved screen's own definition, not whatever the grid shows now.
  const duplicateSaved = async () => {
    if (!selectedSaved) return;
    setDuplicating(true);
    try {
      onDuplicated(await saveScreenerScreen({ name: `${selectedSaved.name} copy`.slice(0, 80),
        universe: selectedSaved.universe, filters: selectedSaved.filters, view: selectedSaved.view,
        sort: selectedSaved.sort, columns: selectedSaved.columns }));
    } catch (error) { setConfigError(describeScreenError(error, "save")); }
    finally { setDuplicating(false); }
  };

  return { saveCurrent, removeSaved, saveView, removeView, duplicateSaved, deleting, duplicating, viewBusy };
}
