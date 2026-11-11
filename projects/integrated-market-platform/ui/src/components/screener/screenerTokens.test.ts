import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

// Vitest's module URL is not always a file: URL, so locate the directory from the runner's root instead.
const DIR = [join(process.cwd(), "src/components/screener"), join(process.cwd(), "ui/src/components/screener")]
  .find((path) => existsSync(join(path, "screenerTokens.css")))!;
const TOKENS = join(DIR, "screenerTokens.css");
const tokens = readFileSync(TOKENS, "utf8");
const defined = new Set([...tokens.matchAll(/--(scr-[a-z0-9-]+)\s*:/g)].map((match) => match[1]));

const files: string[] = [];
const walk = (path: string) => {
  for (const entry of readdirSync(path, { withFileTypes: true })) {
    const full = join(path, entry.name);
    if (entry.isDirectory()) walk(full);
    else files.push(full);
  }
};
walk(DIR);

const stylesheets = files.filter((file) => file.endsWith(".css") && file !== TOKENS);
const sources = files.filter((file) => /\.tsx?$/.test(file) && !/\.test\./.test(file));
const LITERAL = /#[0-9a-fA-F]{3,8}\b|rgba?\(/;

describe("Screener colour tokens", () => {
  it("writes every Screener colour in screenerTokens.css, not in a stylesheet rule", () => {
    const offenders = stylesheets.flatMap((file) => readFileSync(file, "utf8").split("\n")
      .map((line, index) => ({ file, index: index + 1, line }))
      .filter(({ line }) => LITERAL.test(line)));
    expect(offenders).toEqual([]);
  });

  it("keeps literal colours out of the Screener's TypeScript, charts included", () => {
    const offenders = sources.flatMap((file) => readFileSync(file, "utf8").split("\n")
      .map((line, index) => ({ file: file.slice(DIR.length), index: index + 1, line }))
      .filter(({ line }) => LITERAL.test(line)));
    expect(offenders).toEqual([]);
  });

  it("defines every token the stylesheets and the charts name", () => {
    const referenced = new Set<string>();
    for (const file of [...stylesheets, TOKENS, ...sources]) {
      const text = readFileSync(file, "utf8");
      for (const match of text.matchAll(/var\(--(scr-[a-z0-9-]+)\)/g)) referenced.add(match[1]);
      for (const match of text.matchAll(/chartColour\("--(scr-[a-z0-9-]+)"/g)) referenced.add(match[1]);
    }
    const missing = [...referenced].filter((name) => !defined.has(name)).sort();
    expect(missing).toEqual([]);
    // The palette is the override layer, so an unused token would be dead weight in it.
    expect([...defined].filter((name) => !referenced.has(name)).sort()).toEqual([]);
  });
});
