import { describe, expect, it } from "vitest";
import { instrumentForPanel } from "./instrumentSelection";

describe("panel pins and screener selection", () => {
  it("follows the screener selection when the panel is not pinned", () => {
    expect(instrumentForPanel(null, "NVDA", false)).toBe("NVDA");
  });

  it("holds the pinned instrument after the screener selection changes or clears", () => {
    expect(instrumentForPanel("AAPL", "NVDA", false)).toBe("AAPL");
    expect(instrumentForPanel("AAPL", null, true)).toBe("AAPL");
  });

  it("does not keep the previous instrument for an unpinned panel once selection is cleared", () => {
    expect(instrumentForPanel(null, null, true)).toBeNull();
  });

  it("keeps a route instrument until the operator has selected and then cleared", () => {
    expect(instrumentForPanel(null, null, false)).toBeNull();
  });
});
