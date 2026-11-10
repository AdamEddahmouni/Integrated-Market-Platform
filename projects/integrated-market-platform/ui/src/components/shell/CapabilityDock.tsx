import {
  useEffect,
  useRef,
  type KeyboardEvent as ReactKeyboardEvent,
  type PointerEvent as ReactPointerEvent,
  type ReactNode,
} from "react";
import { ImpIcon } from "../../platform/ImpIcon";
import { SourceFreshness } from "../../platform/SourceFreshness";
import { clampDockWidth } from "../../platform/shellCapabilities";

type Props = {
  id: string;
  title: string;
  subtitle?: string | null;
  instrument?: string | null;
  pinned?: boolean;
  onPin?: () => void;
  width: number;
  onWidth: (width: number) => void;
  maximized: boolean;
  onMaximize: () => void;
  onClose: () => void;
  onDetach: () => void;
  source?: string | null;
  timestamp?: string | number | null;
  dataMode?: string | null;
  quality?: string | null;
  failed?: boolean;
  children: ReactNode;
};

/**
 * The one docked capability surface. Portfolio, Research (including Lab), the
 * legacy workspace/Radar adapters and Live Canary open here beside a Screener
 * that is never unmounted. Detach opens a separate browser window; a blocked
 * popup leaves this dock exactly as it was.
 */
export function CapabilityDock({
  id,
  title,
  subtitle,
  instrument,
  pinned = false,
  onPin,
  width,
  onWidth,
  maximized,
  onMaximize,
  onClose,
  onDetach,
  source,
  timestamp,
  dataMode,
  quality,
  failed,
  children,
}: Props) {
  const dockRef = useRef<HTMLElement | null>(null);
  const widthRef = useRef(width);
  widthRef.current = width;

  useEffect(() => {
    const node = dockRef.current;
    if (!node) return;
    node.style.width = `${width}px`;
  }, [width]);

  const onPointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    event.preventDefault();
    const startX = event.clientX;
    const startWidth = widthRef.current;
    let latest = startWidth;
    const move = (moveEvent: PointerEvent) => {
      latest = clampDockWidth(startWidth + startX - moveEvent.clientX, window.innerWidth);
      if (dockRef.current) dockRef.current.style.width = `${latest}px`;
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      onWidth(latest);
    };
    document.body.classList.add("imp-resizing-dock");
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", () => {
      document.body.classList.remove("imp-resizing-dock");
    }, { once: true });
    window.addEventListener("pointerup", up);
  };

  const onResizerKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight" && event.key !== "Home") return;
    event.preventDefault();
    if (event.key === "Home") {
      onWidth(clampDockWidth(560, window.innerWidth));
      return;
    }
    const delta = event.key === "ArrowLeft" ? 32 : -32;
    onWidth(clampDockWidth(widthRef.current + delta, window.innerWidth));
  };

  return (
    <aside
      ref={dockRef}
      className={`imp-capability-dock${maximized ? " imp-capability-dock--maximized" : ""}`}
      aria-label={`${title} panel`}
      data-capability-panel={id}
      data-maximized={maximized ? "true" : "false"}
    >
      <div
        className="imp-dock-resizer"
        role="separator"
        aria-orientation="vertical"
        aria-label={`Resize ${title} panel`}
        aria-valuenow={Math.round(width)}
        aria-valuemin={380}
        tabIndex={0}
        onPointerDown={onPointerDown}
        onKeyDown={onResizerKeyDown}
      />
      <header className="imp-dock-header">
        <div className="imp-dock-identity">
          <div className="imp-dock-title-row">
            <h1 className="imp-dock-title">{title}</h1>
            {instrument ? <span className="imp-dock-instrument">{instrument}</span> : null}
            {pinned ? <span className="imp-dock-pin-state">Pinned</span> : null}
          </div>
          {subtitle ? <p className="imp-dock-subtitle">{subtitle}</p> : null}
        </div>
        <SourceFreshness
          source={source}
          timestamp={timestamp}
          dataMode={dataMode}
          quality={quality}
          failed={failed}
        />
        <div className="imp-dock-toolbar" role="toolbar" aria-label={`${title} window controls`}>
          {onPin ? (
            <button
              type="button"
              className="imp-icon-button"
              aria-pressed={pinned}
              aria-label={pinned ? `Unpin ${instrument ?? "instrument"}` : `Pin ${instrument ?? "instrument"}`}
              title={pinned ? "Unpin this panel" : "Pin this panel to its instrument"}
              onClick={onPin}
            >
              <ImpIcon name={pinned ? "unpin" : "pin"} size={15} />
            </button>
          ) : null}
          <button
            type="button"
            className="imp-icon-button"
            aria-label={`Detach ${title} into a separate window`}
            title="Detach into a separate window"
            onClick={onDetach}
          >
            <ImpIcon name="detach" size={15} />
          </button>
          <button
            type="button"
            className="imp-icon-button"
            aria-label={maximized ? `Restore ${title}` : `Maximize ${title}`}
            aria-pressed={maximized}
            title={maximized ? "Restore beside the Screener" : "Maximize over the workspace"}
            onClick={onMaximize}
          >
            <ImpIcon name={maximized ? "restore" : "maximize"} size={15} />
          </button>
          <button
            type="button"
            className="imp-icon-button"
            aria-label={`Close ${title}`}
            title="Close panel"
            onClick={onClose}
          >
            <ImpIcon name="close" size={15} />
          </button>
        </div>
      </header>
      <div className="imp-dock-body">{children}</div>
    </aside>
  );
}
