import { describe, expect, it } from "vitest";
import {
  canMutateOperatorSettings,
  operatorSettingsRestrictionNote,
} from "./operatorSettingsMode";

describe("operatorSettingsMode", () => {
  it("permits mutations only in Paper mode with backend simulation authority", () => {
    const authorized = { execution_mode: "INTERNAL_SIMULATION", execution_authority: "PAPER_ONLY" };
    expect(canMutateOperatorSettings("DEMO", authorized)).toBe(false);
    expect(canMutateOperatorSettings("PAPER", authorized)).toBe(true);
    expect(canMutateOperatorSettings("LIVE", authorized)).toBe(false);
    expect(canMutateOperatorSettings("PAPER", { execution_mode: "NONE", execution_authority: "BLOCKED" })).toBe(false);
    expect(canMutateOperatorSettings("PAPER", undefined)).toBe(false);
  });

  it("returns restriction notes for Demo and Live", () => {
    expect(operatorSettingsRestrictionNote("DEMO")).toMatch(/exploration only/i);
    expect(operatorSettingsRestrictionNote("PAPER")).toBeNull();
    expect(operatorSettingsRestrictionNote("LIVE")).toMatch(/read-only/i);
  });
});
