# Session 12 — operational product demonstration (common-stock Paper trader)

**Branch:** `closeout/product-demo-polish-20261125` — local only, unpushed.
**Base:** `5c72d750e768bb0d475bd7851fef8b1ca7374969` (frozen operational candidate, unchanged).
**Method:** actual browser rendering and real HTTP/API calls against two isolated
backend/UI pairs. No production service, position, experiment, authority, risk
policy, journal or broker route was touched. Publication, merge and tag remain
refused under the prior OD-03 gate.

This document supersedes the Session 10 conclusion of “demonstration-ready with
limits” for the gates below. Limits that remain are stated, not hidden.

## What is now actually demonstrated

1. **Autonomous controller lifecycle.** The production `PaperAutomationService`,
   Action Decision gate, risk engine, preview/submit, simulator, ledger and
   SQLite persistence ran an unattended `AAPL` LONG entry → HOLD → thesis-exit →
   flat cycle: 2 orders, 2 simulated fills, realised P&L 1,800 minor ($18.00),
   final position `null`. Evidence: `AUTONOMOUS-DEMO-SESSION12.json`,
   `SCENARIO-04-autonomous-controller.json`. The serving backend then resumed the
   recorded armed policy (`THIS_PROCESS`, worker alive, `WAITING_FOR_MARKET`
   because the market is closed).
2. **Stock discovery.** Eight canonical US-equity rows render in the real
   Screener with search, views, filters and sorting. Inputs are a labelled
   controlled export through production admission/projection code.
3. **Working CVD, order flow and Level 2.** The real S4 specialist panels show
   `CURRENT` state, live clock/freshness, 6×6 displayed depth, spread, imbalance,
   signed trade tape and derived CVD from controlled classified ticks and book
   snapshots. Provider is `CONTROLLED_FIXTURE`; entitlement is `UNVERIFIED`.
4. **Risk refusal at the authoritative boundary.** A 100,000-share BUY was
   refused by the backend preview (`decision=REJECT`, `risk_status=BLOCKED`,
   `RISK_MAX_ORDER_EXCEEDED`, `RISK_MAX_POSITION_EXCEEDED`,
   `SIM_RISK_NOT_APPROVED`) and the subsequent submit returned HTTP 400.
   Evidence: `RISK-REFUSAL-SESSION12.json`.
5. **Portfolio and performance.** `PAPER` portfolio shows $100,000.00 simulated
   capital, $100,018.00 equity/cash, $18.00 realised and total P&L, zero exposure
   and two fills. Controller report, equity history, trades, order history and
   strategy-profitability endpoints all return real payloads.
6. **UI/UX corrections.** Two real defects were fixed with regression tests: the
   replay sort target was 15px tall (WCAG 2.2 2.5.8) and the Paper-mode screener
   surface expanded to ~1,000,000px and rendered blank. Lighthouse on
   `/screener` is now **accessibility 1.00 / best practices 1.00 / SEO 0.60**
   (SEO findings are internal-app meta/robots items).

## D00–D19 reconciliation

| Gate | Status | Evidence |
|---|---|---|
| D00 Feature/route inventory | PASS | Route walkthrough + seven scenario captures |
| D01 Primary navigation | PASS | Screener/Workspace/Portfolio/Research + Demo/Paper/Live mode switching in captures |
| D02 Visual consistency | PASS | Consistent shell/cards/pills; target-size defect fixed, Lighthouse 1.00 |
| D03 Core interactive controls | PASS | Row selection, panel open/close, tabs, preview/submit and refusal exercised |
| D04 Stock discovery | PASS | `SCENARIO-01`, `DEMO-STOCK-DISCOVERY-SESSION12.jpeg` (controlled export fixture) |
| D05 Market visualization | PASS | CVD/order-flow/L2 working with controlled inputs; charts remain honestly unavailable |
| D06 Autonomous decision lifecycle | PASS | `AUTONOMOUS-DEMO-SESSION12.json`, serving-process resume, `DEMO-AUTONOMOUS-STATUS-SESSION12.jpeg` |
| D07 CVD/L2 honest representation | PASS | `CONTROLLED_FIXTURE` / `UNVERIFIED` labels, no fabricated provider history |
| D08 Simulated order lifecycle | PASS | Entry and exit fills in persisted Paper ledger; Session 10 manual BUY/SELL lifecycle also preserved |
| D09 Positions/portfolio reconcile | PASS | Flat account, $100,018.00 equity, $18.00 realised P&L, two fills |
| D10 Performance reporting | PASS | Controller report + equity/trades/order-history/strategy-profitability payloads; formal forward evaluation not enrolled for this cohort |
| D11 Risk refusals | PASS | Backend `REJECT`/`BLOCKED` preview and HTTP 400 submit with reason codes |
| D12 Loading/empty/error/stale | PASS | Empty, unavailable and error states observed; stale Vite cache defect eliminated |
| D13 Health/authority understandable | PASS | Status bars, diagnostics, experiment boundary and authority disclosures in captures |
| D14 Desktop/laptop layouts | PARTIAL | Verified at the available ~985px desktop viewport; narrower breakpoints not separately certified |
| D15 Accessibility/interaction | PASS | Lighthouse accessibility 1.00 after target-size fix; regression test added |
| D16 Repeatable environment | PASS | Durable launcher/config/state/reset under `tools/demo_session12/` and E: package |
| D17 Presenter walkthrough | PASS | Full browser walkthrough and controller/risk scenarios executed this session |
| D18 Screenshots/fallback materials | PASS | Eight actual screenshots + HTML gallery + two Lighthouse reports; no screen recording |
| D19 Limitations documented | PASS | This document, `tools/demo_session12/README.md`, panel-level source labels |

## Evidence inventory

- Repository: `projects/integrated-market-platform/docs/demo-assets/session12/`
- Durable package: `E:\IMP\Closeout\stock-paper-20261125\product-demo-final\`
- Gallery: `SCREENSHOT-COLLECTION-SESSION12.html`
- Scenario index: `SCENARIO-INDEX-SESSION12.json`
- Lighthouse: `UI-LIGHTHOUSE-SESSION12.{json,html}`

## Disclosures

- The isolated replay backend sets `IMP_LIVE_OBSERVATIONAL=1` only to reach the
  current-market projection routes; all provider/Live/broker gates remain off,
  the network guard is installed, and every served value is from a controlled
  fixture. The browser mode chip therefore shows the observational posture.
- `SCENARIO-07` records an expected 403: historical replay is correctly blocked
  under the current-projection flag.
- Charts, live provider discovery and forward-evaluation enrolment remain
  unavailable without an entitled provider and an enrolled untraded cohort.
- No source change is proposed for the frozen operational candidate. The product
  polish branch is local; no push, CI dispatch, publication, merge or release.
