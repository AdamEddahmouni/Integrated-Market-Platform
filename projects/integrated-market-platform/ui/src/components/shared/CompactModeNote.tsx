import { useState } from "react";

export function CompactModeNote({ children }: { children: string }) {
  const [dismissed, setDismissed] = useState(false);
  if (dismissed) return null;
  return (
    <aside className="panel mode-restriction-note imp-compact-mode-note" role="note">
      <span>{children}</span>
      <button type="button" className="imp-text-button" onClick={() => setDismissed(true)}>Dismiss</button>
    </aside>
  );
}
