import type { PaperAutomationStatus } from "../../../api/paperAutomation";

const universeNames: Record<string, string> = { US_EQUITIES: "US Equities", US_ETFS: "US ETFs", CRYPTO: "Crypto" };
const quoteRoles: Record<string, string> = { FEED_REFERENCE: "Feed reference", SELECTION_OR_HOLDING: "Selection or holding" };
const words = (value: string) => value.replace(/_/g, " ");

export function PaperQuoteSubscriptions({ quotes }: { quotes: PaperAutomationStatus["candidate_quotes"] }) {
  if (!quotes?.length) return <p>No quote subscriptions reported.</p>;
  return <ul>{quotes.map((quote) => {
    if (typeof quote === "string") return <li key={quote}>{quote} · Subscribed</li>;
    const universe = quote.universe && (universeNames[quote.universe] ?? words(quote.universe));
    const detail = quote.state === "SUBSCRIBED"
      ? [quoteRoles[quote.role] ?? words(quote.role), "Subscribed"]
      : ["Refused", quote.reason];
    const fields = [universe, quote.instrument_id, ...detail].filter(Boolean);
    return <li key={fields.join("/")}>{fields.join(" · ")}</li>;
  })}</ul>;
}
