/** Row density is a per-viewer preference, so it lives with the other local Screener settings. */
export type ScreenerDensity = "compact" | "comfortable";

export const DENSITY_KEY = "imp.screener.density";

/** The height each density gives a grid row; the virtualizer measures what the browser renders. */
export const ROW_HEIGHT: Record<ScreenerDensity, number> = { compact: 34, comfortable: 44 };

export function readDensity(): ScreenerDensity {
  try {
    return window.localStorage.getItem(DENSITY_KEY) === "comfortable" ? "comfortable" : "compact";
  } catch {
    return "compact";
  }
}

export function writeDensity(density: ScreenerDensity): void {
  try {
    window.localStorage.setItem(DENSITY_KEY, density);
  } catch {
    // Storage blocked: the chosen density still applies for this view.
  }
}
