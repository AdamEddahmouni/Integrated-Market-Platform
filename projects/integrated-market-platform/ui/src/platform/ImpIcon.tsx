import activity from "../assets/imp/icons/activity.svg";
import aiAnalysis from "../assets/imp/icons/ai-analysis.svg";
import chart from "../assets/imp/icons/chart.svg";
import close from "../assets/imp/icons/close.svg";
import detach from "../assets/imp/icons/detach.svg";
import diagnostics from "../assets/imp/icons/diagnostics.svg";
import dock from "../assets/imp/icons/dock.svg";
import grid from "../assets/imp/icons/grid.svg";
import layout from "../assets/imp/icons/layout.svg";
import maximize from "../assets/imp/icons/maximize.svg";
import monitor from "../assets/imp/icons/monitor.svg";
import multiWindow from "../assets/imp/icons/multi-window.svg";
import news from "../assets/imp/icons/news.svg";
import pin from "../assets/imp/icons/pin.svg";
import portfolio from "../assets/imp/icons/portfolio.svg";
import refresh from "../assets/imp/icons/refresh.svg";
import research from "../assets/imp/icons/research.svg";
import restore from "../assets/imp/icons/restore.svg";
import screener from "../assets/imp/icons/screener.svg";
import search from "../assets/imp/icons/search.svg";
import settings from "../assets/imp/icons/settings.svg";
import splitHorizontal from "../assets/imp/icons/split-horizontal.svg";
import splitVertical from "../assets/imp/icons/split-vertical.svg";
import table from "../assets/imp/icons/table.svg";
import unpin from "../assets/imp/icons/unpin.svg";
import windowStack from "../assets/imp/icons/window-stack.svg";

/**
 * Editable 24px icons from the approved IMP Lane A asset kit (v1.4).
 * The mask keeps the artwork recolourable with currentColor and out of the
 * accessibility tree unless a title is supplied.
 */
const ICONS = {
  activity,
  "ai-analysis": aiAnalysis,
  chart,
  close,
  detach,
  diagnostics,
  dock,
  grid,
  layout,
  maximize,
  monitor,
  "multi-window": multiWindow,
  news,
  pin,
  portfolio,
  refresh,
  research,
  restore,
  screener,
  search,
  settings,
  "split-horizontal": splitHorizontal,
  "split-vertical": splitVertical,
  table,
  unpin,
  "window-stack": windowStack,
} as const;

export type ImpIconName = keyof typeof ICONS;

type Props = {
  name: ImpIconName;
  size?: number;
  title?: string;
  className?: string;
};

export function ImpIcon({ name, size = 16, title, className }: Props) {
  return (
    <span
      className={`imp-icon${className ? ` ${className}` : ""}`}
      style={{
        width: size,
        height: size,
        ["--imp-icon" as string]: `url("${ICONS[name]}")`,
      }}
      role={title ? "img" : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
    />
  );
}
