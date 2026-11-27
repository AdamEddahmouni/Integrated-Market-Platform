import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const readUi = (relativePath: string) =>
  readFileSync(resolve(process.cwd(), "src", relativePath), "utf8");

/** WCAG 2.2 AA 2.5.8: a target must be at least 24x24 with 24px spacing. */
describe("Screener target-size contract", () => {
  it("gives every replay header sort control a 24px minimum height", () => {
    const css = readUi("components/screener/screener.css");
    expect(css).toMatch(/\.screener-replay-sort\{[^}]*min-height:24px/);
  });

  it("keeps the replay grid clear of the fixed footer controls", () => {
    const css = readUi("components/screener/screener.css");
    expect(css).toMatch(/\.screener-replay-table\{[^}]*margin-bottom:12px/);
  });

  it("keeps the assistant toggle inside the product footer at least 34px tall", () => {
    const css = readUi("styles/platform-shell.css");
    expect(css).toMatch(/\.imp-shell-footer \.assistant-toggle\s*\{[^}]*min-height:\s*34px/);
  });
});

describe("Paper screener surface layout contract", () => {
  it("bounds the Paper command surface inside the viewport shell", () => {
    const css = readUi("styles/platform-shell.css");
    expect(css).toMatch(
      /\.imp-paper-command-surface\s*\{[^}]*flex:\s*1;[^}]*min-height:\s*0;[^}]*overflow:\s*auto/,
    );
    expect(css).toMatch(/\.imp-screener-entry--paper[^{]*\{[^}]*min-height:\s*0/);
  });
});
