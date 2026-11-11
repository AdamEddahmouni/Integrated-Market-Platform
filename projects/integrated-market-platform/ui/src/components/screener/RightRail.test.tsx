import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import RightRail from "./RightRail";

const scope = { universe: "US_EQUITIES" as const, search: "", sort: "volume", descending: true, filters: [] };

describe("Right rail", () => {
  it("closes with Escape from its own bar, not only from inside a panel", () => {
    const onClose = vi.fn();
    render(<RightRail tab="preview" onTab={() => undefined} aiSupported overlay width={400} onClose={onClose}
      preview={<p>Preview body</p>} screenerScope={scope} openInstrument={() => undefined} />);
    const tab = screen.getByRole("tab", { name: "Preview" });
    tab.focus();
    fireEvent.keyDown(tab, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
    onClose.mockClear();
    fireEvent.keyDown(screen.getByRole("button", { name: "Close right rail" }), { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
