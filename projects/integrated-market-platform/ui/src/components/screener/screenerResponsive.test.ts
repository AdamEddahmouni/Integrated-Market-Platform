import { describe, expect, it } from "vitest";

// Every Screener stylesheet, read the same way screenerTypeScale.test.ts reads them.
const sheets = import.meta.glob("./**/*.css", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
const ALLOWED = new Set(["720px", "1024px", "1440px"]);

describe("Screener responsive contract", () => {
  it("uses only the contract's breakpoint scale", () => {
    const widths: string[] = [];
    for (const [file, css] of Object.entries(sheets)) {
      for (const media of css.matchAll(/@media\s*\(([^)]*max-width[^)]*)\)/g)) {
        for (const value of media[1].matchAll(/(\d+)px/g)) {
          if (!ALLOWED.has(`${value[1]}px`)) widths.push(`${file}: ${value[1]}px`);
        }
      }
    }
    expect(widths).toEqual([]);
  });

  it("has a handset layout for the live page that lets the header and toolbar wrap", () => {
    const css = sheets["./screener.css"];
    const handset = css.slice(css.indexOf("@media(max-width:720px)"));
    expect(handset).toContain(".screener-topline{flex-wrap:wrap");
    expect(handset).toContain(".screener-toolbar{flex-wrap:wrap");
    expect(handset).toContain(".screener-search input{width:100%}");
    // The page clips its overflow, so a toolbar allowed to shrink would collapse to a sliver instead of wrapping.
    expect(css).toMatch(/\.screener-toolbar\{[^}]*flex:0 0 auto/);
  });

  it("raises touch targets on a coarse pointer", () => {
    const css = sheets["./screener.css"];
    const coarse = css.slice(css.indexOf("@media (pointer: coarse)"));
    expect(coarse).toContain(".screener-row{height:44px}");
    expect(coarse).toMatch(/\.screener-control[^{]*\{[^}]*min-height:44px/);
  });

  it("pins the narrow rail sheet to the viewport, so it cannot float up over the toolbar", () => {
    const css = sheets["./screener.css"];
    const sheet = css.slice(css.indexOf(".screener-rail.overlay{position:fixed;top:auto"));
    expect(sheet.startsWith(".screener-rail.overlay{position:fixed;top:auto;bottom:0")).toBe(true);
  });
});
