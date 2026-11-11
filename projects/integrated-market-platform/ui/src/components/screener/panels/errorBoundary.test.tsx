import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ScreenerErrorBoundary } from "./shared";

let shouldThrow = true;
function Panel() {
  if (shouldThrow) throw new Error("panel render failed");
  return <div id="screener-panel-order_flow" tabIndex={-1}>Order Flow body</div>;
}

describe("ScreenerErrorBoundary", () => {
  afterEach(() => {
    shouldThrow = true;
    vi.restoreAllMocks();
  });

  it("moves focus to the fallback, announces it, and returns focus to the panel on Retry", async () => {
    // React reports a caught render error to the console; the test asserts the boundary's own behaviour.
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    render(<ScreenerErrorBoundary label="Order Flow" anchorId="screener-panel-order_flow"><Panel /></ScreenerErrorBoundary>);

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Order Flow failed to render.");
    // The replaced subtree cannot keep focus, so the fallback itself takes it.
    await waitFor(() => expect(alert.closest("section")).toHaveFocus());

    shouldThrow = false;
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    const content = await screen.findByText("Order Flow body");
    expect(screen.queryByRole("alert")).toBeNull();
    // Focus lands on the content that replaced the fallback, not on a node that no longer exists.
    await waitFor(() => expect(content).toHaveFocus());
  });
});
