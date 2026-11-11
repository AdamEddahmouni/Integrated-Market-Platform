import { useState } from "react";

/** The server's source-error codes, in the words an operator can act on. */
const KNOWN: Record<string, string> = {
  NOT_CONFIGURED: "Finviz access is not configured for this workstation.",
  TREASURY_NOT_CONFIGURED: "U.S. Treasury Fiscal Data is switched off on this workstation.",
  CRYPTO_NOT_CONFIGURED: "Kraken public market data is switched off on this workstation.",
  CLASSIFICATION_UNAVAILABLE: "ETF membership cannot be verified: the Finviz classification that separates ETFs from REITs and closed-end funds is unavailable.",
  HTTP_401: "Finviz denied the stored access token, so this is not an empty universe.",
  HTTP_403: "Finviz denied the stored access token, so this is not an empty universe.",
  HTTP_429: "Finviz rate-limited the screener request. Retry after the provider allows another request.",
};

export type SourceFailureContext = { code: string; label: string; snapshotBlocked: boolean };

/**
 * A code this build explains, or null. Patterns the server builds (`HTTP_5xx`, `NETWORK_ERROR…`) and the
 * snapshot variant are matched by prefix, so a new provider status still reads as a provider status.
 */
export function knownSourceFailure({ code, label, snapshotBlocked }: SourceFailureContext): string | null {
  if (KNOWN[code]) return KNOWN[code];
  if (code.startsWith("HTTP_5")) return `Finviz returned a provider error, so the current ${label} screen is unavailable.`;
  if (code.startsWith("NETWORK_ERROR")) return `The ${label} source could not be reached. No rows were substituted.`;
  if (snapshotBlocked) return `A complete ${label} market snapshot could not be taken, so market filters and sorts cannot be evaluated across the universe. Remove them to browse the catalog.`;
  return null;
}

export function sourceFailureDetail(code: string | null | undefined, label: string, snapshotBlocked: boolean): string {
  if (!code) return `The current ${label} source could not be refreshed.`;
  return knownSourceFailure({ code, label, snapshotBlocked }) ?? `The current ${label} source could not be refreshed.`;
}

/** The raw facts behind a failure, kept copyable so an unexplained code can be reported as it arrived. */
export function sourceFailureDiagnostics({ code, label, snapshotBlocked }: SourceFailureContext): string {
  return ["Screener source failure", `Code: ${code}`, `Source: ${label}`,
    `Market snapshot required: ${snapshotBlocked ? "yes" : "no"}`].join("\n");
}

/**
 * A known code needs no further explanation; an unknown one shows its raw code and a copyable block, so the
 * operator is never left with only "could not be refreshed".
 */
export function SourceFailureDiagnostics(context: SourceFailureContext) {
  const [copied, setCopied] = useState<"idle" | "copied" | "failed">("idle");
  const details = sourceFailureDiagnostics(context);
  const explained = knownSourceFailure(context) !== null;
  const copy = () => {
    const write = navigator.clipboard?.writeText(details);
    if (!write) { setCopied("failed"); return; }
    void write.then(() => setCopied("copied")).catch(() => setCopied("failed"));
  };
  return <details className="screener-source-diagnostics">
    <summary>Technical detail</summary>
    <pre>{details}</pre>
    <button type="button" onClick={copy}>{copied === "copied" ? "Copied" : copied === "failed" ? "Copy failed" : "Copy details"}</button>
    {!explained && <p>This build does not explain this code; the raw code is shown so it can be reported.</p>}
  </details>;
}
