import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SourceFailureDiagnostics, knownSourceFailure, sourceFailureDetail } from "./ScreenerSourceFailure";

const context = (code: string, snapshotBlocked = false) => ({ code, label: "US Equities", snapshotBlocked });
const FALLBACK = "The current US Equities source could not be refreshed.";

describe("Screener source failure copy", () => {
  it.each([
    ["NOT_CONFIGURED", "Finviz access is not configured"],
    ["TREASURY_NOT_CONFIGURED", "U.S. Treasury Fiscal Data is switched off"],
    ["CRYPTO_NOT_CONFIGURED", "Kraken public market data is switched off"],
    ["CLASSIFICATION_UNAVAILABLE", "ETF membership cannot be verified"],
    ["HTTP_401", "denied the stored access token"],
    ["HTTP_403", "denied the stored access token"],
    ["HTTP_429", "rate-limited the screener request"],
    ["HTTP_503", "returned a provider error"],
    ["NETWORK_ERROR_TIMEOUT", "could not be reached. No rows were substituted"],
  ])("explains %s with its own sentence", (code, expected) => {
    expect(sourceFailureDetail(code, "US Equities", false)).toContain(expected);
    expect(sourceFailureDetail(code, "US Equities", false)).not.toBe(FALLBACK);
  });

  it("names the snapshot limitation only when a snapshot was required", () => {
    expect(knownSourceFailure(context("SNAPSHOT_INCOMPLETE", true))).toContain("market snapshot could not be taken");
    expect(knownSourceFailure(context("SNAPSHOT_INCOMPLETE"))).toBeNull();
    expect(sourceFailureDetail("SNAPSHOT_INCOMPLETE", "US Equities", false)).toBe(FALLBACK);
  });

  it("keeps an unknown code verbatim, with a copyable block and a note that it is unexplained", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    render(<SourceFailureDiagnostics {...context("PROVIDER_WEIRD_42")} />);

    expect(sourceFailureDetail("PROVIDER_WEIRD_42", "US Equities", false)).toBe(FALLBACK);
    fireEvent.click(screen.getByText("Technical detail"));
    expect(screen.getByText(/Code: PROVIDER_WEIRD_42/)).toBeInTheDocument();
    expect(screen.getByText(/does not explain this code/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Copy details" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(expect.stringContaining("Code: PROVIDER_WEIRD_42")));
    expect(await screen.findByRole("button", { name: "Copied" })).toBeInTheDocument();
  });
});
