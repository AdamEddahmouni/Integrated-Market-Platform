import { useId, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { ImpIcon } from "../../platform/ImpIcon";
import { useFocusTrap } from "../../lib/useFocusTrap";

type Props = {
  open: "settings" | "diagnostics" | "providers" | null;
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: ReactNode;
};

/**
 * Settings and Diagnostics are compact header utilities, not navigation pages.
 * Both reuse the existing operator surfaces without giving them a second shell.
 */
export function UtilityDrawer({ open, title, subtitle, onClose, children }: Props) {
  const panelRef = useRef<HTMLElement | null>(null);
  const titleId = useId();
  const isOpen = open !== null;
  useFocusTrap(isOpen, panelRef);

  if (!isOpen) return null;

  return createPortal(
    <div className="imp-utility-layer">
      <button
        type="button"
        className="imp-utility-backdrop"
        aria-hidden="true"
        tabIndex={-1}
        onClick={onClose}
      />
      <aside
        ref={panelRef}
        className="imp-utility-drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        data-utility={open}
        onKeyDown={(event) => {
          if (event.key !== "Escape") return;
          event.preventDefault();
          event.stopPropagation();
          onClose();
        }}
      >
        <header className="imp-utility-header">
          <div>
            <p className="imp-eyebrow">{open === "settings" ? "SYSTEM" : "MONITORING"}</p>
            <h2 id={titleId}>{title}</h2>
            {subtitle ? <p className="imp-utility-subtitle">{subtitle}</p> : null}
          </div>
          <button
            type="button"
            className="imp-icon-button"
            aria-label={`Close ${title}`}
            onClick={onClose}
          >
            <ImpIcon name="close" size={16} />
          </button>
        </header>
        <div className="imp-utility-body">{children}</div>
      </aside>
    </div>, document.body,
  );
}
