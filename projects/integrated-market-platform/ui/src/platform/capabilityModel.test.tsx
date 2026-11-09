import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { ShellLocationMarker } from "./ShellLocationMarker";
import { CAPABILITY_INVENTORY, describeCapability, redirectLocation } from "./capabilityModel";

const legacyUrls = [
  "/?desk=signals",
  "/screener?desk=signals",
  "/explore?q=NVDA&claim=c1",
  "/radar/screeners?q=AMD&panel=evidence",
  "/workspace/AAPL?work=w1&attention=a1&opportunity=o1",
  "/workspace/MSFT/order-flow?work=w2&attention=a2&opportunity=o2",
  "/workspace/GME/squeeze",
  "/workspace/ES/futures",
  "/workspace/QQQ/order-book",
  "/workspace/NVDA/options",
  "/workspace/TSLA/catalyst",
  "/workspace/SPY/fund-etf",
  "/workspace/AMZN/large-transactions",
  "/workspace/META/disclosure",
  "/workspace/JPM/institutional-flow",
  "/research/evidence?claim=finding-1&panel=validation",
  "/portfolio",
  "/control",
];

function markerFor(url: string) {
  return render(
    <MemoryRouter initialEntries={[url]}>
      <ShellLocationMarker />
    </MemoryRouter>,
  );
}

describe("legacy URLs inside the shell", () => {
  it.each(legacyUrls)("keeps panel, instrument, and query on a direct load and a second render: %s", (url) => {
    const first = markerFor(url);
    const initial = first.getByTestId("shell-location").dataset;
    first.unmount();
    const second = markerFor(url);
    expect(second.getByTestId("shell-location").dataset).toEqual(initial);
    expect(initial.platformShell).toBe("open");
    const [path, search = ""] = url.split("?");
    const described = describeCapability(path, search ? `?${search}` : "");
    if (described.id) expect(initial.capability).toBe(described.id);
    if (described.instrumentId) expect(initial.instrument).toBe(described.instrumentId);
    expect(initial.desk ?? "").toBe(described.query.desk ?? "");
    expect(initial.q ?? "").toBe(described.query.q ?? "");
    expect(initial.work ?? "").toBe(described.query.work ?? "");
    expect(initial.attention ?? "").toBe(described.query.attention ?? "");
    expect(initial.opportunity ?? "").toBe(described.query.opportunity ?? "");
    expect(initial.claim ?? "").toBe(described.query.claim ?? "");
    expect(initial.panel ?? "").toBe(described.query.panel ?? "");
    expect(initial.hash ?? "").toBe("");
  });

  it("preserves a hash on the marker", () => {
    const view = markerFor("/workspace/AAPL/order-flow?work=w1#notes");
    expect(view.getByTestId("shell-location").dataset.hash).toBe("#notes");
    expect(view.getByTestId("shell-location").dataset.instrument).toBe("AAPL");
    expect(view.getByTestId("shell-location").dataset.capability).toBe("order-flow");
  });

  it("keeps recognized keys when a legacy search URL is redirected", () => {
    const params = new URLSearchParams("q=SPY&claim=c1&panel=evidence&ignored=1");
    expect(redirectLocation("/screener", params, "#book")).toBe("/screener?q=SPY&claim=c1&panel=evidence#book");
    expect(redirectLocation("/screener", new URLSearchParams("q=NVDA INC"))).toBe("/screener?q=NVDA%20INC");
    expect(redirectLocation("/radar", new URLSearchParams("q="))).toBe("/radar");
  });

  it("lists a dependency record for every hosted capability", () => {
    const ids = CAPABILITY_INVENTORY.map((entry) => entry.id);
    expect(new Set(ids).size).toBe(ids.length);
    expect(ids).toEqual(expect.arrayContaining([
      "command", "radar", "workspace", "portfolio", "evaluation", "research", "lab",
      "control", "settings", "diagnostics", "assistant-history", "live-canary",
      "squeeze", "order-flow", "order-book", "futures", "catalyst", "fund-etf",
      "options", "large-transactions", "disclosure", "institutional-flow",
    ]));
  });
});
