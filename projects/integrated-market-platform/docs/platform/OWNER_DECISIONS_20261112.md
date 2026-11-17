# Owner decisions — 2026-11-12: held-crypto cadence and stock liquidity eligibility

| Field | Value |
|---|---|
| Document ID | `IMP-OWNER-DECISIONS-20261112` |
| Classification | `ACTIVE_SUPPORTING` |
| Primary Truth Class | `CURRENT_CANONICAL_TRUTH` |
| Canonical Subject | Owner choices on held-crypto AI cadence and stock liquidity eligibility |
| Establishing Milestone | 2026-11-12 automation measurements |
| Version | `1.0` |
| Last Verified | `2026-11-13` |
| Supersedes | None |
| Superseded By | None |

Both decisions were taken after the 2026-11-12 measurements in
[WORK_LOG](../engineering/WORK_LOG.md). Each one is implemented on
`fix/lane-a-v14-visual-qa` (PR #512). Neither adds a provider, a strategy or a
new risk limit: every threshold named below already existed in policy.

## Decision 01 — **B. Adaptive Crypto AI Scheduling**

The problem: the held SOL short was re-decided roughly once a minute (492
decisions in one day, 418 `HOLD`), spending most of the 30-per-hour and
720-per-day model allowance, so new candidates arrived to `BUDGET_BLOCKED`.

Implemented (`intelligence/inference/reevaluation.py`,
`local_state/reevaluation.py`, `ui_api/screener_reevaluation.py`):

| Behaviour | Implementation |
|---|---|
| Stable held positions stop being re-asked | `held_crypto_fingerprint` compares admitted reference facts and story identities; transport clocks are excluded so a clock tick alone is not a change |
| Real change is still answered promptly | A changed fingerprint, a new story identity, or `HELD_CRYPTO_VOLATILITY_CHANGED` (the quote range crosses the existing `price_move_bps`) re-evaluates at once |
| Protective exits stay independent | Stop conditions, protective exits and every existing cap are untouched; the shared caps still count every call, held or not |
| Spend is observable | The receipt records `held_crypto_model_call_count` with the hour and day held subtotals (`model_calls_since(..., held_crypto_only=True)`) |
| Restart and position changes | Position set, fingerprint and receipts live in the state store, so a restart resumes the same cadence rather than replaying calls |

Every evaluation and every skip carries its reason; a skip is never recorded as
a decision.

## Decision 02 — **B. Adaptive Stock Liquidity Eligibility**

The problem: selected US equities repeatedly had no sufficiently current quote,
so inference was spent on instruments that could not be executed.

Implemented (`ui_api/screener_stock_liquidity.py`,
`AUTOMATION_STOCK_LIQUIDITY_V1`, called from `ui_api/screener_ai_coverage.py`):
US equity rows are refused **before** inference on regular-session state,
instrument kind, live stream state, provider/entitlement refusals, quota,
missing/delayed/suspended quotes, missing or future clocks,
`PAPER_QUOTE_MAX_AGE_SECONDS`, pre-open prints, a quote not recovered since
release, missing price/BBO, locked or crossed BBO, spread at or above the frozen
`assumed_adverse_move_bps`, missing share or dollar volume, and the account's own
order size against session volume/turnover at the participation fraction.

| Guarantee | How |
|---|---|
| No arbitrary small-cap exclusion | Eligibility is evidence-driven: a small stock with current, tradable, adequately sized quotes stays eligible |
| No invented data | Nothing is synthesised; a missing field refuses the row rather than being estimated |
| Existing checks preserved | Quote freshness, risk policy, selection/admission rules, final execution-quote revalidation and session restrictions are unchanged |
| Armed only on quote evidence | The gate runs only for a run whose admitted evidence is the quote snapshot (`run.liquidity_active`); a configured source answering nothing is an outage (`EVIDENCE_PROVIDER_UNAVAILABLE`), while a store with no snapshot source keeps the established page-evidence path |

## Status of the live measurement

Both behaviours are implemented and covered by the development test suite. Their
**operational** effect — held-position calls per hour, calls available to new
candidates, first-decision stale rate, symbols released after selection — can
only be measured on the installed build. At the time of writing the installed
revision is `99e68044` (`BUILD-7552a819f4396618632e11de`), which predates both
changes, so no measured improvement is claimed here.
