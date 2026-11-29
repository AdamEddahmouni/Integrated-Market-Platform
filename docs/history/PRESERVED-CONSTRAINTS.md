# Preserved constraints

Technical limits and recorded results for the Integrated Market Platform.
Program status, the architecture documents, and
[LIMITATIONS.md](../LIMITATIONS.md) remain the pages for limits already
written there. Dates and figures below are the recorded ones.

## Technical limits

### Lane content

Recorded 2026-08-31.

Lane pages add no backend API. Missing live broker fields stay best-effort.
Demo and Live do not expose the Paper draft path. Catalyst and large-print
lanes do not claim causality or intent. Institutional context uses family
lists, not an event stream. Strategy scores and lane performance scores are
not included.

### Paper portfolio decision history

Recorded 2026-08-31.

Invalid Paper authority still shows history, and the ticket fails closed.
Demo and Live portfolio tables have no Paper provenance view. Legacy orders
without a snapshot keep correlation only. A missing snapshot is not an error.
Strategy attribution, win rates, and lane performance analytics remain
deferred.

### Cross-asset comparison

Recorded 2026-10-02.

[SCREENER_UNIVERSE_ARCHITECTURE.md](../../projects/integrated-market-platform/docs/engineering/SCREENER_UNIVERSE_ARCHITECTURE.md)
already states that crypto is outside the four-domain panel, and that
production daily-change fields cannot support a confirming or conflicting
claim. A confirming or conflicting claim still requires finite nonzero
returns, the same basis, an exact timezone-aware window ending at the event,
current observations, and an end no more than 60 seconds before the
comparison. The comparison does not forecast. Options and yields have no
bullish or bearish rule. A mapping by itself is context only.

### Screener shortlist

Recorded 2026-10-07.

The shortlist rule is already in
[SCREENER_AI_FULL_UNIVERSE_COVERAGE.md](../../projects/integrated-market-platform/docs/architecture/SCREENER_AI_FULL_UNIVERSE_COVERAGE.md).
Two further limits are not stated there. Shortlist quotes and model passes
are specified to keep running on the server while the Screener page is closed.
The specified model input is surviving news plus dated technicals. Automatic Paper submit,
live capital, stop or cost changes, and new providers are outside this scope.

### Pre-RTH session

Recorded 2026-10-07.

No specification or operations document carries this session. A full live
window reached the model with no news stories, and undated Finviz technicals
stayed blocked, so the model saw price and volume only. The Radar
investigation screener returned a fail-closed secret-leak error and is off
the main Screener path. A hidden Screener page does not refresh its universe
list or its session label. The session label is not holiday-aware. Quotes for
names that are not held are page-driven. A restart of that session keeps the
same namespace and does not reseed or backfill.

### Screener last price

Recorded 2026-10-07.

Backend rows carried a Finviz price with no observation time while a healthy
quote already existed. The freshness check rejected that price. The canonical
last price is the admitted OpenD last trade, not a midpoint or a prior close.
Live regular-session acceptance was not observed because the cash session had
closed. Missing specialist, news, and sentiment inputs stay explicit.

## Recorded results

These results are in the work log and are not restated in
[program status](../../projects/integrated-market-platform/docs/platform/PROGRAM_STATUS.md),
the architecture documents, or [LIMITATIONS.md](../LIMITATIONS.md).
`controlled-fixture`, `local`, `unpublished`, and `not-deployed` mark the
scope the log recorded.

### 2026-11-27, session 16 stock-only Paper completion

`local`. `unpublished`. `controlled-fixture`.

The controlled-fixture scenario recorded AAPL up $18, NVDA down $10, MSFT
flat, and an AMD stale-quote refusal: six simulated fills and a fixture total
of +$8 on $100,000. Unknown symbols fail closed. An oversized workspace draft
is blocked before preview. Keyboard acceptance was 9/9. A Paper Command
diagnostics overflow was found and repaired. Generated session evidence stays
outside maintained source.

### 2026-11-24

`local`.

A corrupt local-model trust anchor fails before the large model file is
hashed. Provider health keeps a degraded-but-connected state and fails closed
for connecting, missing entitlement, degraded, unknown, and silent feeds.
Report detail is capped at the latest 200 records and says so. A
request-boundary benchmark measured about 45 ms median at 1,000 fills and
about 297 ms at 5,000. Installed-runtime latency is unproven. The release
hold still needs its result record and a separate release authorization.
Receipts from commit `5aa9a75d` do not validate the repaired candidate.

### Same closeout

`local`. `not-deployed`.

Paper report and status requests stayed in the multi-second to about
95-second range. Adding timestamps and accepting public reason-count maps
fixed a report 500 and the missing clock. Neither change claims to fix that latency.
Local AI stays unverified until a managed admission receipt exists. One trade
tape cannot satisfy both the CVD lane and the order-flow lane. A 5,000-fill
report median near 285 ms is not an installed HTTP service level. Full
validation was still queued, and the work was not deployed.

### 2026-11-13, market-stream backup

`not-deployed`.

The backup is implemented. The keeper stage is off unless explicitly enabled.
No production backup has run. A live preflight refused because of protected
hours, a running validation, and an ingress backlog. Free space fit one
backup point and not a second. The tool does not rotate or delete the live
store.

### 2026-11-06

Milestone M5 was not complete, and production release eligibility stayed
blocked. That note is documentation-only.

### 2026-11-04

The recovery and release-binding sprints are not release candidates.
Canonical full validation was still outstanding. Production activation was
not authorized. Hard-death receipts remain incomplete fault evidence.

### 2026-11-09, Lane A browser acceptance

`controlled-fixture`.

Fixture replay did not mount the live screener grid, so the five-universe
check and the screener dock/float check failed. A panel render failure was
not produced, so that case is unverified. The release hold was still active.
Replay history on 2026-11-10 is one admitted instrument, not a market-wide
historical screen. Current screener, preview, and discover routes stay
blocked in replay.

### 2026-11-03, sizing audit

`not-deployed`.

The owner position cap is $5,000, while the code default of 1% of NAV
targets about $1,000. Two recorded fills were liquidity limits. Crypto had
no fills. Sub-cent crypto sizing rounded up to a ledger cent. A later
same-day opt-in repair leaves every existing account policy hash unchanged
and was not deployed.

### 2026-10-18, forecast closure

Changing only an eligibility flag had been able to load an artifact below
the sixty-sample minimum. After the guard, the real three-file corpus still
had no qualifying artifact. Fifty-two accepted decisions had no label and
sat inside existing quality exclusions. Equity top-of-book without ticks,
and crypto trades without quotes or books, did not form another complete
feature corpus.

### OCT1-05

Narrower than the program-status row: Finviz and RSS live gates stayed off,
and SEC was unconfigured. Software acceptance gives no forecast or execution
authority.

### OCT1-02

Timing telemetry reported a severe regression, about 467 seconds against a
199-second baseline. It was recorded as observe-only. No execution-authority
change was made.

### 2026-10-06 Paper session

`controlled-fixture`.

The missing entry has a cause the program-status summary does not state:
admissible price evidence was a Finviz snapshot with no observation time, and
the freshness gate excluded it. The realized lifecycle was shown on fixtures
only.

## Public recording UI, 2026-11-29

The 2026-11-29 entry adapts the public recording UI. Paper Command waits for
session context. Narrow navigation wraps. The workspace chart stays clear of
navigation and Screener overlays. Portfolio shows saved decisions and
execution stages, with identifiers and source evidence under technical
details. The public build keeps its existing backend authority and build
configuration. The standalone Research Screener has its own guide.

Recording cross-service links and archived provider views stay private.

[LIMITATIONS.md](../LIMITATIONS.md) records fresh-clone test counts from
2026-11-29. It does not record this UI adaptation or this privacy statement.
Program status and the architecture documents do not either.

## Backend application error log

The current backend application error log has no automatic size limit. A
separate design requirement says that a large application error log should
receive an automatic size limit. The keeper restart-log cap is neither of
those statements. The platform-start log cap is neither of those statements.
