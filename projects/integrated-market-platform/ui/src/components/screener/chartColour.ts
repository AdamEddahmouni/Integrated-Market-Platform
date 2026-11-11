/**
 * Chart stacks take concrete colour strings, so the Screener's chart palette is read from its
 * tokens instead of being written down a second time. Outside a browser, or before the tokens
 * have loaded, the fallback is still a valid CSS colour rather than an empty string.
 */
export function chartColour(token: `--scr-${string}`, fallback = "transparent"): string {
  if (typeof document === "undefined" || !document.documentElement) return fallback;
  const value = getComputedStyle(document.documentElement).getPropertyValue(token).trim();
  return value || fallback;
}
