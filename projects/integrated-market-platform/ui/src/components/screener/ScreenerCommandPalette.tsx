/**
 * The Screener command palette (SUX-27). Presentational: the page owns the actions and the open state, so a command
 * runs exactly the handler its toolbar button or shortcut already uses.
 */
import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type RefObject } from "react";
import { useFocusTrap } from "../../lib/useFocusTrap";

export type ScreenerCommand = {
  id: string;
  label: string;
  /** The shortcut or context shown on the right of the row. */
  hint?: string;
  /** Extra words the search matches, beyond the label and hint. */
  keywords?: string;
  disabled?: boolean;
  run: () => void;
};

const normalize = (value: string) => value.toLowerCase().replace(/\s+/g, " ").trim();

/** Every query term must appear somewhere in the command, so "col" and "columns panel" both narrow the list. */
export function matchingCommands(commands: readonly ScreenerCommand[], query: string): ScreenerCommand[] {
  const terms = normalize(query).split(" ").filter(Boolean);
  if (!terms.length) return [...commands];
  return commands.filter((command) => {
    const haystack = normalize(`${command.label} ${command.hint ?? ""} ${command.keywords ?? ""}`);
    return terms.every((term) => haystack.includes(term));
  });
}

export function ScreenerCommandPalette({ commands, onClose, dialogRef }: {
  commands: readonly ScreenerCommand[];
  onClose: () => void;
  dialogRef: RefObject<HTMLDivElement>;
}) {
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const filtered = useMemo(() => matchingCommands(commands, query), [commands, query]);
  useFocusTrap(true, dialogRef);
  useEffect(() => { inputRef.current?.focus(); }, []);
  useEffect(() => { setActive(0); }, [query]);
  // The palette closes before the command runs, so the command's own dialog or panel opens without this one
  // holding the focus trap.
  const run = (command?: ScreenerCommand) => { if (!command || command.disabled) return; onClose(); command.run(); };
  const onInputKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (!filtered.length) return;
      setActive((current) => (current + (event.key === "ArrowDown" ? 1 : filtered.length - 1)) % filtered.length);
      return;
    }
    if (event.key === "Home") { event.preventDefault(); setActive(0); return; }
    if (event.key === "End") { event.preventDefault(); setActive(Math.max(0, filtered.length - 1)); return; }
    if (event.key === "Enter") { event.preventDefault(); run(filtered[active]); return; }
    if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); onClose(); }
  };
  const activeId = filtered[active] ? `screener-command-${filtered[active].id}` : undefined;
  return <div className="screener-modal-backdrop" role="presentation"
    onPointerDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
    <div className="screener-save-dialog screener-command" ref={dialogRef} role="dialog" aria-modal="true"
      aria-labelledby="screener-command-title"
      onKeyDown={(event) => { if (event.key === "Escape") { event.stopPropagation(); onClose(); } }}>
      <h2 id="screener-command-title">Screener commands</h2>
      <input ref={inputRef} className="screener-command-input" role="combobox" aria-label="Search commands"
        aria-autocomplete="list" aria-expanded="true" aria-controls="screener-command-list" aria-activedescendant={activeId}
        placeholder="Type to find a command" value={query}
        onChange={(event) => setQuery(event.target.value)} onKeyDown={onInputKeyDown} />
      <ul className="screener-command-list" id="screener-command-list" role="listbox" aria-label="Commands">
        {filtered.map((command, index) => <li key={command.id} id={`screener-command-${command.id}`} role="option"
          aria-selected={index === active} aria-disabled={command.disabled || undefined}
          onPointerMove={() => setActive(index)} onClick={() => run(command)}>
          <span>{command.label}</span>{command.hint ? <span className="screener-command-hint">{command.hint}</span> : null}
        </li>)}
      </ul>
      {filtered.length === 0 ? <p className="screener-command-empty" role="status">No commands match “{query}”.</p> : null}
      <div className="screener-popover-actions"><button type="button" onClick={onClose}>Close</button></div>
    </div>
  </div>;
}
