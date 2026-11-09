import type { ReactNode } from "react";
import { SourceFreshness } from "./SourceFreshness";

type Props = {
  id: string;
  title: string;
  instrumentId?: string | null;
  pinned?: boolean;
  onPin?: () => void;
  onClose?: () => void;
  maximized?: boolean;
  onMaximize?: () => void;
  source?: string | null;
  timestamp?: string | number | null;
  dataMode?: string | null;
  quality?: string | null;
  failed?: boolean;
  children: ReactNode;
};

export function CapabilityFrame({
  id, title, instrumentId, pinned = false, onPin, onClose, maximized = false, onMaximize,
  source, timestamp, dataMode, quality, failed, children,
}: Props) {
  return (
    <section
      className={`capability-frame platform-panel-motion${maximized ? " capability-frame-maximized" : ""}`}
      aria-label={title}
      data-capability-frame={id}
      data-pinned={pinned ? "true" : "false"}
      data-instrument={instrumentId ?? ""}
    >
      <header className="capability-frame-header">
        <div className="capability-frame-title">
          <span className="capability-frame-label">{title}</span>
          {instrumentId ? <span className="capability-frame-instrument">{instrumentId}</span> : null}
        </div>
        <SourceFreshness source={source} timestamp={timestamp} dataMode={dataMode} quality={quality} failed={failed} />
        <div className="capability-frame-toolbar" role="toolbar" aria-label={`${title} panel`}>
          {onMaximize ? (
            <button type="button" onClick={onMaximize}>{maximized ? "Restore" : "Maximize"}</button>
          ) : null}
          {onPin ? (
            <button type="button" aria-pressed={pinned} onClick={onPin}>{pinned ? "Unpin" : "Pin"}</button>
          ) : null}
          {onClose ? (
            <button type="button" onClick={onClose}>Close</button>
          ) : null}
        </div>
      </header>
      <div className="capability-frame-body platform-data">{children}</div>
    </section>
  );
}
