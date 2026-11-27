import {
  useEffect,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
  type PointerEvent as ReactPointerEvent,
  type ReactNode,
} from "react";
import { ImpIcon } from "../../platform/ImpIcon";
import { SourceFreshness } from "../../platform/SourceFreshness";
import { clampDockWidth, DOCK_WIDTH_MAX } from "../../platform/shellCapabilities";
import { useFocusTrap } from "../../lib/useFocusTrap";
import { EmbeddedPage } from "../shared/PageTitle";

const SHEET_MEDIA_QUERY = "(max-width: 1024px)";

type Props = {
  id: string;
  title: string;
  subtitle?: string | null;
  instrument?: string | null;
  pinned?: boolean;
  onPin?: () => void;
  preferredWidth: number | null;
  onWidth: (width: number | null) => void;
  maximized: boolean;
  onMaximize: () => void;
  onClose: () => void;
  onDetach: () => void;
  source?: string | null;
  timestamp?: string | number | null;
  dataMode?: string | null;
  quality?: string | null;
  failed?: boolean;
  controlled?: boolean;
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
  preferredWidth,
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
  controlled = false,
  children,
}: Props) {
  const dockRef = useRef<HTMLElement | null>(null);
  const [sheet, setSheet] = useState(() => window.matchMedia(SHEET_MEDIA_QUERY).matches);
  const [viewportWidth, setViewportWidth] = useState(() => window.innerWidth);
  const width = clampDockWidth(preferredWidth, viewportWidth);
  useFocusTrap(sheet, dockRef);
  useEffect(() => {
    const media = window.matchMedia(SHEET_MEDIA_QUERY);
    const onChange = (event: MediaQueryListEvent) => setSheet(event.matches);
    const onResize = () => setViewportWidth(window.innerWidth);
    media.addEventListener("change", onChange);
    window.addEventListener("resize", onResize);
    return () => {
      media.removeEventListener("change", onChange);
      window.removeEventListener("resize", onResize);
    };
  }, []);
  const widthRef = useRef(width);
  widthRef.current = width;
  const Heading = maximized ? "h1" : "h2";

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
      if (preferredWidth !== null) onWidth(null);
      return;
    }
    const delta = event.key === "ArrowLeft" ? 32 : -32;
    onWidth(clampDockWidth(widthRef.current + delta, window.innerWidth));
  };

  return (<>
    {sheet || maximized ? (
      <div className="imp-dock-backdrop" aria-hidden="true" onClick={sheet ? onClose : onMaximize} />
    ) : null}
    <aside
      ref={dockRef}
      className={`imp-capability-dock${maximized ? " imp-capability-dock--maximized" : ""}`}
      aria-label={`${title} panel`}
      role={sheet ? "dialog" : undefined}
      aria-modal={sheet || undefined}
      data-capability-panel={id}
      data-maximized={maximized ? "true" : "false"}
      onKeyDown={(event) => {
        if (event.key !== "Escape" || event.defaultPrevented || (!sheet && !maximized)) return;
        event.preventDefault();
        if (sheet) onClose();
        else onMaximize();
      }}
    >
      {!sheet && !maximized ? <div
        className="imp-dock-resizer"
        role="separator"
        aria-orientation="vertical"
        aria-label={`Resize ${title} panel`}
        aria-valuenow={Math.round(width)}
        aria-valuemin={clampDockWidth(0, viewportWidth)}
        aria-valuemax={clampDockWidth(DOCK_WIDTH_MAX, viewportWidth)}
        tabIndex={0}
        onPointerDown={onPointerDown}
        onKeyDown={onResizerKeyDown}
      /> : null}
      <header className="imp-dock-header">
        <div className="imp-dock-identity">
          <div className="imp-dock-title-row">
            <Heading className="imp-dock-title">{title}</Heading>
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
          controlled={controlled}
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
          {!sheet ? <button
            type="button"
            className="imp-icon-button"
            aria-label={maximized ? `Restore ${title}` : `Maximize ${title}`}
            aria-pressed={maximized}
            title={maximized ? "Restore beside the Screener" : "Maximize over the workspace"}
            onClick={onMaximize}
          >
            <ImpIcon name={maximized ? "restore" : "maximize"} size={15} />
          </button> : null}
          {sheet ? <button type="button" className="imp-shell-button" onClick={onClose}>Back to Screener</button> : (
          <button
            type="button"
            className="imp-icon-button"
            aria-label={`Close ${title}`}
            title="Close panel"
            onClick={onClose}
          >
            <ImpIcon name="close" size={15} />
          </button>)}
        </div>
      </header>
      <div className="imp-dock-body"><EmbeddedPage.Provider value>{children}</EmbeddedPage.Provider></div>
    </aside>
  </>);
}
