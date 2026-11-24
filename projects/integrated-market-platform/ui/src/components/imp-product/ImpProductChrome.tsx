import { useEffect, useRef, useState, type ReactNode } from "react";
import { ImpBullMark } from "./ImpBullMark";
import { ImpCommandSearch, IMP_COMMAND_SEARCH_INPUT_ID, type GlobalSearchTarget } from "./ImpCommandSearch";
import { ImpExecutionPosture } from "./ImpExecutionPosture";
import { ImpKeyboardShortcuts } from "./ImpKeyboardShortcuts";
import { NavShell, type PrimaryNavId } from "../NavShell";
import { ImpIcon } from "../../platform/ImpIcon";
import { isTypingTarget } from "../../lib/isTypingTarget";
import { SCREENER_SEARCH_INPUT_ID } from "../../platform/shortcuts";
import type { Mode } from "../mode-session/types";

export const IMP_MAIN_CONTENT_ID = "imp-main-content";

export type SessionStatus = {
  label: string;
  detail: string | null;
  /** Short clock ("17:01 ET") shown in the pill where the header is too narrow for `detail`. */
  compactDetail?: string | null;
  tone: "live" | "replay" | "delayed" | "closed" | "unknown";
};

export type WindowRestoration = {
  count: number;
  onRestore: () => void;
  onDismiss: () => void;
};

type Props = {
  mode: Mode;
  onUiMode: (mode: Mode) => void;
  activeNav: PrimaryNavId;
  onSelectNav: (id: PrimaryNavId) => void;
  onOpenPanel: (target: GlobalSearchTarget) => void;
  session: SessionStatus;
  restoration?: WindowRestoration | null;
  utilityOpen?: "settings" | "diagnostics" | null;
  onOpenSettings: () => void;
  onOpenDiagnostics: () => void;
  onCloseUtility?: () => void;
  onToggleAssistant?: () => void;
  onEscape?: () => void;
  topStack?: ReactNode;
  children: ReactNode;
};

/**
 * One compact, premium shell header. No permanent sidebar and no page menu:
 * Screener, Portfolio and Research are the only primary destinations, and
 * Portfolio/Research open panels around a Screener that stays mounted.
 */
export function ImpProductChrome({
  mode,
  onUiMode,
  activeNav,
  onSelectNav,
  onOpenPanel,
  session,
  restoration,
  utilityOpen = null,
  onOpenSettings,
  onOpenDiagnostics,
  onCloseUtility,
  onToggleAssistant,
  onEscape,
  topStack,
  children,
}: Props) {
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const shortcutsButtonRef = useRef<HTMLButtonElement>(null);
  const onEscapeRef = useRef(onEscape);
  const onToggleAssistantRef = useRef(onToggleAssistant);
  const onCloseUtilityRef = useRef(onCloseUtility);
  onEscapeRef.current = onEscape;
  onToggleAssistantRef.current = onToggleAssistant;
  onCloseUtilityRef.current = onCloseUtility;

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (isTypingTarget(event.target)) return;
      if (event.key === "Escape") {
        if (shortcutsOpen) {
          event.preventDefault();
          event.stopImmediatePropagation();
          setShortcutsOpen(false);
          shortcutsButtonRef.current?.focus();
          return;
        }
        if (utilityOpen) {
          event.preventDefault();
          event.stopImmediatePropagation();
          onCloseUtilityRef.current?.();
          return;
        }
        onEscapeRef.current?.();
        return;
      }
      if (event.altKey || event.ctrlKey || event.metaKey) {
        if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k" && !event.altKey && !event.shiftKey) {
          event.preventDefault();
          document.getElementById(IMP_COMMAND_SEARCH_INPUT_ID)?.focus();
        }
        return;
      }
      if (event.key === "?") {
        event.preventDefault();
        setShortcutsOpen((open) => !open);
        return;
      }
      if (event.key === "/") {
        event.preventDefault();
        document.getElementById(SCREENER_SEARCH_INPUT_ID)?.focus();
        return;
      }
      if ((event.key === "a" || event.key === "A") && onToggleAssistantRef.current) {
        event.preventDefault();
        onToggleAssistantRef.current();
      }
    };
    window.addEventListener("keydown", onKeyDown, true);
    return () => window.removeEventListener("keydown", onKeyDown, true);
  }, [shortcutsOpen, utilityOpen]);

  return (
    <div className="imp-product-shell" data-shell-chrome="lane-a">
      <a className="imp-skip-link" href={`#${IMP_MAIN_CONTENT_ID}`}>
        Skip to main content
      </a>
      <header className="imp-app-header" role="banner">
        <div className="imp-brand-block">
          <ImpBullMark className="imp-bull-mark" />
          <div className="imp-wordmark">
            <span className="imp-wordmark-title">IMP</span>
            <span className="imp-wordmark-tag">Integrated Market Platform</span>
          </div>
        </div>
        <NavShell active={activeNav} onSelect={onSelectNav} />
        <ImpCommandSearch onOpenPanel={onOpenPanel} />
        <div className="imp-header-utilities">
          <div
            className="imp-session-status"
            data-tone={session.tone}
            role="status"
            aria-label="Market and session status"
            title={session.detail ? `${session.label} · ${session.detail}` : session.label}
          >
            <span className="imp-status-dot" aria-hidden="true" />
            <span className="imp-session-label">{session.label}</span>
            {session.detail ? <time className="imp-session-time">{session.detail}</time> : null}
            {session.compactDetail ? (
              <time className="imp-session-time imp-session-time--compact">{session.compactDetail}</time>
            ) : null}
          </div>
          <ImpExecutionPosture mode={mode} />
          <div className="imp-mode-control" role="group" aria-label="UI operating mode">
            {(["DEMO", "PAPER", "LIVE"] as const).map((item) => (
              <button
                key={item}
                type="button"
                className="imp-switch-mode"
                aria-pressed={mode === item}
                onClick={() => onUiMode(item)}
              >
                {item === "DEMO" ? "Demo" : item === "PAPER" ? "Paper" : "Live"}
              </button>
            ))}
          </div>
          <button
            type="button"
            className="imp-icon-button"
            aria-label="Settings"
            aria-expanded={utilityOpen === "settings"}
            title="Settings"
            onClick={onOpenSettings}
          >
            <ImpIcon name="settings" size={17} />
          </button>
          <button
            type="button"
            className="imp-icon-button"
            aria-label="Diagnostics"
            aria-expanded={utilityOpen === "diagnostics"}
            title="Diagnostics and system health"
            onClick={onOpenDiagnostics}
          >
            <ImpIcon name="diagnostics" size={17} />
          </button>
          <button
            ref={shortcutsButtonRef}
            type="button"
            className="imp-icon-button imp-shortcuts-toggle"
            aria-expanded={shortcutsOpen}
            aria-controls="imp-shortcuts-dialog"
            aria-label="Keyboard shortcuts"
            title="Keyboard shortcuts (?)"
            onClick={() => setShortcutsOpen((open) => !open)}
          >
            ?
          </button>
        </div>
      </header>
      {restoration && restoration.count > 0 ? (
        <div className="imp-restoration-bar" role="status">
          <ImpIcon name="multi-window" size={15} />
          <span>
            {restoration.count} detached IMP {restoration.count === 1 ? "window was" : "windows were"} open at last close.
          </span>
          <button type="button" className="imp-shell-button" onClick={restoration.onRestore}>
            Restore {restoration.count === 1 ? "window" : "windows"}
          </button>
          <button type="button" className="imp-text-button" onClick={restoration.onDismiss}>
            Dismiss
          </button>
          <small>Your browser may ask to allow pop-ups.</small>
        </div>
      ) : null}
      {topStack ? <div className="imp-shell-topstack">{topStack}</div> : null}
      <main className="imp-app-body">{children}</main>
      <ImpKeyboardShortcuts open={shortcutsOpen} onClose={() => setShortcutsOpen(false)} />
    </div>
  );
}
