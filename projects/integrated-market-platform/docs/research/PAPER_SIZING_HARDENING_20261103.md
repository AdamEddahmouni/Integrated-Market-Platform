# Paper sizing hardening, crypto precision, minimum-lot eligibility and persistent-fill research

Founder decisions 1–4, 2026-11-03, following [PAPER_SIZING_AUDIT_20261103.md](PAPER_SIZING_AUDIT_20261103.md).
Evidence folder: `D:\IMP\sizing-hardening-20261103\` (`evidence\parity-replay-20261103.json`,
`evidence\fill-model-study-20261103.json`, guarded run records). Contract reference:
[PAPER_EXECUTION_DETERMINISTIC_RISK_V1.md](../engineering/PAPER_EXECUTION_DETERMINISTIC_RISK_V1.md).

**Status:** implemented, tested and committed locally (`4c3216f0`, `3f422690` on `claude/audit-remediation-20261029`).
Nothing is pushed, deployed or activated. The serving Paper account, policy `PAP-5f5ab573…`, arming, 1% allocation,
risk limits and execution model are unchanged.

## November 3 post-close multi-lane continuation

The implementation/research findings below retain their recorded evidence.
Candidate e7ef691d is a direct child of serving 68a320ac and excludes the separate
33c6c1b9 collector delta. It is not deployed. The earlier promised after-20:00 job
was missing; a source-pinned serial guarded replacement is under review. Canonical
acceptance requires 22 affected suites, the 71-suite offline FULL checkpoint and
23 mandatory selectors, with guard denials classified separately from passes.
Historical 20-entry quantity/policy-ID parity does not substitute for the complete
transaction/preview/fees/cash/ledger compatibility gates. Active economics remain
unchanged. Conditional founder authorization now covers a fully verified
non-economic release, subject to actual safe maintenance and rollback gates.
Current production/finance/release evidence: D:/IMP/continuation-20261103/REPORT.md.

## A. Explicit entry sizing (decision 1)

- **Before:** BUILD 22's target was `trade_fraction_nav=0.01`, a default argument of `build_execution_policy`. It was
  not written in any stored policy.
- **Now:** an account risk policy may carry `paper-entry-sizing/1.0.0` with `entry_target_nav_bps` (int, 1..10000).
  - **Unit:** whole basis points of equity (cash plus signed marked position value).
  - **Meaning:** a target *initial entry notional*. It is not a loss limit, a stop distance or a margin requirement,
    and it is never re-applied to an open position.
  - **Readers:** `entry_sizing_terms()` is the only reader. It returns the value and its source:
    `LEGACY_CODE_DEFAULT` or `ACCOUNT_RISK_POLICY`.
- **Why the account risk policy, and not the automation policy `PAP-…`:** BUILD 22 sizes every governed entry,
  manual Workspace handoffs as well as automation. The automation policy already binds the risk policy through
  `ledger_risk_policy_id`. This follows the precedent of the short and crypto-cap terms.
- **Legacy compatibility:** a policy without the keys keeps its exact body and hash. Its sizing is the legacy 100 bps.
  - The serving policy `23D375E2FA546ECDF17B8FDA5C2128273611BA03DE5AA66F38139250DE013983` is rebuilt byte for byte,
    as a test.
  - Writing the target down, even at 100 bps, is a new identity. It therefore needs a new account.
- **Exact arithmetic:** `ExecutionPolicyV1.trade_fraction_nav_bps` sizes with `equity × bps // 10000`.
  - At 100 bps this equals the legacy float on 20,009 sampled equities from $0.01 to $10^11.
  - At other values the float drifts. For example, `int(100 × 0.29) = 28`, but the exact value is 29.
- **Identity and wire form:** with `None`, both are byte-identical to before. With a value, the key is added.
- **Visibility:** experiment inspection (`risk_limits.entry_sizing`) and every assessed entry (`entry_sizing`
  evidence) show the terms. That evidence is additive and is not part of any identity.

## B. Baseline economic parity (active 1% behaviour)

The 20 sized entries from the audit's capture (10-28 → 11-03) were each replayed at their account state. Each was
sized three ways: by the pre-change construction (the audit tool), by the changed production `assess_entry_risk` on
the serving policy, and on an explicit-100 bps policy.

| Check | Result |
|---|---|
| Changed path = recorded BUILD 22 approval (17 with a ledger order) | 17/17 |
| Changed path = pre-change construction (all 20) | 20/20 quantities. The execution-policy ids are identical in 20/20 |
| Explicit 100 bps = legacy | 20/20 |
| Minimum-lot check refuses an approved entry | 0/20 |

Recorded quantities, unchanged:
- RCL 3, BTGO 100, CRGY 73, HBAN 62, SSRM 34, WGS 14;
- BFAM 18, STLD 3, PSX 3, LNG 3, SION 100, GOOG 3;
- ZBCN 99,999;
- XRP 775.17829457 and 781.234375;
- 79FDCDF7 2,941.11764;
- 23290BFD 24,999.5.

NOW 8, BTU 45 and XE 89 had no ledger order, and they match the pre-change construction.

Order, fill and preview identities are untouched:
- The simulator, ledger and preview binding are unchanged.
- The preview's `risk_policy_revision` is the unchanged policy hash.
- The new evidence fields sit outside every hash.

## C. Persistent multi-event fill research (decision 2)

`tools/sizing_research/fill_models.py` (`research.persistent-l1-incremental-volume/1.0.0`) is research only. No
production module imports it.

- **Baseline:** the production `BarConservativeSimulator`, plus the automation's immediate `UNFILLED_REMAINDER`
  cancel. It is reproduced by calling the real simulator.
- **Persistent:** the remainder keeps working through later admissible events. The rules are:
  - same adverse pricing (buy at the event high/ask, sell at the low/bid);
  - same 1/100 participation;
  - explicit order terms: MARKET, time in force `IOC`/`DAY`/`GTD`, an expiry, the session close, a 15 s staleness
    bound and the provider generation.
  - With `IOC` it equals the baseline (tested).
- **No traded share is credited twice:**
  - Each event credits only the cumulative-day-volume increase since the event the instrument's book last credited.
  - A fresh book credits the production 60 s window, so event 1 is the baseline.
  - Capacity is shared first-come across working orders, and unused capacity is not banked.
  - The production per-bar windows overlap. Two orders seconds apart can each be credited the same shares. That is a
    baseline property, reported here and not changed.
- **Refused as unsupported:** LIMIT/STOP orders (no queue model), other time in force, market impact, borrow
  availability and intrabar timing.
- **Admissibility:**
  - only post-intent events (strictly after);
  - same provider generation (a change cancels);
  - `PASS` quality and the regular session (others are skipped and counted);
  - a valid price (an invalid one is skipped, and its capacity is lost);
  - duplicate events ignored.
- **Recovery:** the state is plain JSON, and a restarted reader resumes identically.

**Historical replay is UNAVAILABLE for the traded names.** Their bars were never persisted, and pre-`f7fe5c1c`
fills carry no volume window. No window is inferred. The comparison therefore uses controlled fixtures only.
- **Fixture design:** the fixtures run through the production admission engine and execution buffer. They use a
  seeded price walk and ±50% volume jitter, with prints every 5 s.
- **The order:** a ~$54.70 share, entered 10 minutes into a 30-minute fixture session.
- **Label:** `CONTROLLED_FIXTURE_NOT_MARKET_EVIDENCE`.

| Liquidity (fixture) | Order | Baseline filled | ALT-A DAY filled (events, s) | ALT-B GTD 120 s filled |
|---|---:|---:|---:|---:|
| 600 sh/min | 18 / 36 / 54 / 91 | 5 / 5 / 5 / 5 | 18 (37, 185) / 36 (75, 375) / 54 (112, 560) / 91 (184, 920) | 12 / 12 / 12 / 12 (expired) |
| 4,000 sh/min | 18 / 36 / 54 / 91 | 18 / 36 / 39 / 39 | 18 (6, 30) / 36 (12, 60) / 54 (16, 80) / 91 (28, 140) | 18 / 36 / 54 / 79 (expired) |
| 40,000 sh/min | 18 / 36 / 54 / 91 | all filled at event 1 | all filled in 1–4 events (5–20 s) | all filled |

Buy and sell results are symmetric.

**Reading:**
- The baseline's ceiling is one window's 1% of volume. Persistence turns that into a participation-capped working
  order (POV-like) that, given time, fills thin names completely. That is more activity. It is not proof of
  realism.
- The model has no market impact, no adverse selection on a working order, and an exogenous price path.
- Its per-share "slippage" in the fixtures is random-walk noise: about ±$0.04 against the decision quote, by side,
  because the seeded walk drifted down (the baseline is +$0.01 for buys). That is not a cost estimate.
- Exposure duration grows with working time: up to 15 minutes at 600 sh/min for 91 shares.

**Combined sensitivity (allocation × fill model, fixtures only).** At 1/2/3/5% sizes (18/36/54/91 shares) the extra
filled quantity depends entirely on fixture liquidity and the working time allowed. No real-market estimate is made.

## D. Sub-cent crypto sizing price (decision 3, defect SZ-1)

- **Defect (demonstrated, conservative):** `assess_entry_risk` rounded a pair's quote up to a ledger cent. ZBCN at
  $0.001909 was sized at $0.01, so a "1%" order was $190.91.
- **Fix:** opt-in `paper-crypto-native-price-sizing/1.0.0`. BUILD 22 sizes in an exact integer frame,
  `lcm(100, pair price scale)` (ZBCN: 10^6, factor 10^4).
  - Equity, cash, positions, crypto caps and the $1.00 minimum notional are multiplied by the same whole factor, so
    nothing is rounded except the quote, to its own tick (ceiling, as before).
  - `MarketQuoteV1` stays an integer: the frame uses the existing `price_scale` contract field.
- **Unchanged:** the ledger's own risk check (already exact), fills, fees, reserve and P&L.
- **Results:**
  - ZBCN is approved at 523,874.80356 units ($1,000.07, exactly 1% of $100,007.70) instead of 100,007.
  - The other audited pairs move 0.2–28%: XRP 775.18 → 780.06; 79FDCDF7 2,941.12 → 2,959.50;
    23290BFD 24,999.5 → 32,020.02.
- **Tests:**
  - prices $0.01, $0.0099, $0.0019, $0.0001, $0.000123, $0.00000123 (8×10^8 units);
  - an off-tick price ($0.0019005, sized at the next tick up);
  - step alignment;
  - the $5,000 cap below, exactly at ($0.002 × 2,500,000) and above;
  - the cash cap;
  - shorts;
  - equities and coarse pairs, whose frame factor is 1 and policy id unchanged;
  - snapshot and policy round-trip.
- **Red run:** with the frame disabled, the three native tests fail. The legacy pin
  `test_subcent_pair_is_priced_at_one_ledger_cent_by_build22` still holds.
- **The native frame's target floor:** it floors the target at its own precision. It may size up to one ledger cent
  above the legacy cent-floored target, and never above the exact fraction.
- **Activation:** none. It needs a new account and a founder decision.

## E. High-priced equity eligibility (decision 4)

- **Where the check runs:** before any preview, `PaperAutomationService.execute_decision` calls
  `ScreenerActionService.entry_lot_refusal`, which runs BUILD 22's own sizing step on the same inputs.
- **What happens on a refusal:** a minimum lot (1 share, or the venue minimum) that cannot be sized is `BLOCKED`
  with `ENTRY_MINIMUM_LOT_EXCEEDS_ALLOCATION` plus the binding cap. Evidence records the lot notional, target, terms,
  side and time.
  - AZO at $3,232.94 against $100,000 equity: lot 323,294 vs target 100,000 minor.
- **Recomputed every attempt, never cached.**
  - $1,000.00 is allowed and $1,000.01 is refused.
  - Equity of $150,000 allows a $1,200 share.
  - A 500 bps account allows AZO.
- **Shorts** use the same threshold.
- **Not covered by the check:** no fractional equity is assumed. No price, no equity, a held position in the
  instrument, or a non-ENTER decision returns no answer, and the canonical preview decides. It still refuses with
  `ALLOCATION_QUANTITY_INVALID` (a defence-in-depth test).
- **Agreement with the engine:** the check matches the pre-trade engine's own refusal at $999.99, $1,000.00,
  $1,000.01, $3,232.94 and $54.745.
- **Automation integration ($2,000 share plus a $120 share):**
  - the expensive name is blocked once, with no preview;
  - the queue continues and the cheap name is submitted;
  - the decision stays visible.
- **Red run:** with the check disabled, the integration test fails (a preview is attempted, with the old reason).
- **Not changed:** the screener, the shortlist, AI ranking and the pre-model floor `unsizeable_from_flat`. That
  floor still checks only owner and account caps; aligning it is an AI-selection change, not part of this decision.

## F. Release grouping

| Group | Commits | Runtime files | Economic effect on the active account |
|---|---|---|---|
| Collector WAL | `33c6c1b9` | `market_data/headless_supply.py`, `persistence.py` | None (capture path). Separate release risks: capture-overflow observation |
| Sizing and evidence | `f7fe5c1c`, `4c3216f0` | simulator, execution buffer, BUILD 22 (6), risk policy, experiment, 3 ui_api modules | None. Additive evidence; inert versioned terms; earlier, more precise refusal of entries that are refused anyway |
| Research only | `bc5a31c9`, `3f422690` | none (tools, tests) | None |

The two runtime groups share no file. Neither is deployed. See the completion report in the evidence folder for the
production state and the release decision.

## G. Founder decisions still open

1. Activate native crypto sizing. This needs a new account with `crypto_native_price_sizing`.
2. Change the 1% target. This needs a new account with an explicit `entry_target_nav_bps`; the evidence does not
   support choosing a value.
3. Adopt a persistent-order execution model. This needs a new simulator version and a time-in-force policy; the
   fixture results are not market evidence.
4. Define a maximum-loss or price-stop policy, if larger sizes are wanted.
5. Align the pre-model floor (SZ-2) with BUILD 22. This is an AI-selection change.
