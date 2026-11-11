import { describe, expect, it } from "vitest";
import { matchingCommands, type ScreenerCommand } from "./ScreenerCommandPalette";

const commands: ScreenerCommand[] = [
  { id: "filters", label: "Open filters", hint: "Alt+F", run: () => undefined },
  { id: "columns", label: "Open columns", keywords: "fields show hide", run: () => undefined },
  { id: "help", label: "Show keyboard shortcuts", hint: "?", keywords: "keys", run: () => undefined },
];

describe("matchingCommands", () => {
  it("returns every command for an empty query", () => {
    expect(matchingCommands(commands, "  ")).toHaveLength(3);
  });

  it("matches every term across the label, hint and keywords", () => {
    expect(matchingCommands(commands, "column fields").map((command) => command.id)).toEqual(["columns"]);
    expect(matchingCommands(commands, "alt+f").map((command) => command.id)).toEqual(["filters"]);
    expect(matchingCommands(commands, "keys").map((command) => command.id)).toEqual(["help"]);
  });

  it("returns nothing when a term matches no command", () => {
    expect(matchingCommands(commands, "order flow")).toEqual([]);
  });
});
