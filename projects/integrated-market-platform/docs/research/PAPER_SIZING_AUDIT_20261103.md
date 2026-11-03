# Paper position sizing, capital utilization and execution — audit and scenario evaluation

Founder Assignments A and B, 2026-11-03. Evidence cutoff **2026-11-03T18:53:50Z (13:53 ET)**.
Research lane only: the active Paper policy, account, arming, risk limits, capital, positions and services were not
changed, and no order, restart, deployment, paid inference or push occurred.

Evidence folder: `D:\IMP\sizing-audit-20261103\` (`evidence\capture-*.json`, `enter-decisions-*.json`,
`experiment-current-*.json`, `production-verification-*.json`, `results-final\`, `audit-tables.json`,
`audit-lifecycle-table.md`, `scenario-metrics.md`). Tool: `tools/sizing_research/scenarios.py`. Tests:
`tests/trading_correctness/test_sizing_research_scenarios.py`.

## Answer in one paragraph

Trades are small because of three independent layers, in this order. (1) The owner automation policy sizes every
entry at its **$5,000 position cap** (or the **100-share order cap** for stocks under $50). The AI never proposes a
quantity: the model proposal has no size field. (2) The BUILD 22 pre-trade engine then sets the entry to **1% of
equity (~$1,000)**, rounded down to whole shares. This cut 13 of 15 sized equity entries and all 5 sized crypto
entries. (3) The simulator fills **once**, against the first bar after the order, at most **1/100 of the shares
traded in the trailing ≤60 s**. The remainder is cancelled at once. This held BFAM to 1 of 18 shares and SION to 4 of
100, and stopped all crypto orders. The 1% rule is the main limit on *approved* size for stocks priced from $10 to
$1,000. It is not what limits *filled* size wherever liquidity binds. With the admissible evidence, a 2%, 3% or 5%
ceiling **does not raise evidence-supported filled exposure by a single dollar** ($3,439.29 in every scenario). Each
extra share is either proven unfillable (BFAM, SION) or has no recorded capacity evidence (STLD, PSX, LNG, GOOG). No
allocation is shown to be better.

## A. Current sizing audit — every sized automation entry

Source: captured ledger, automation intents and decisions. Automation quantity and binding are the recorded
`size_entry` result, and the BUILD 22 quantity is the recorded risk-approved quantity. The offline replay through the
real functions reproduces all 20 of them exactly. ZBCN reproduces after equity calibration; see §E.

| Time (ET) | Instrument | Dir | Automation qty (binding) | BUILD 22 approved | Submitted | Filled @ price | End state | Exit | Realized P&L | Fill evidence |
|---|---|---|---:|---:|---:|---:|---|---|---:|---|
| 10-28 15:13 | RCL | S | 16 (POSITION $5k) | 3 | 3 | 1 @ $297.20 | remainder cancelled | next-open close 10-29 @ $297.88 | −$0.68 | pre-fix, inadmissible |
| 10-29 10:39 | BTGO | S | 100 (ORDER 100 sh) | 100 | 100 | 1 @ $5.75 | remainder cancelled | operator close 10-30 @ $5.29 | $0.46 | pre-fix, inadmissible |
| 10-29 10:47 | CRGY | S | 100 (ORDER 100 sh) | 73 | 73 | 1 @ $13.95 | remainder cancelled | operator close 10-30 @ $14.14 | −$0.19 | pre-fix, inadmissible |
| 10-29 11:18 | NOW | S | 44 (POSITION $5k) | 8 | — | — | BLOCKED SHORT_SALE_RESTRICTION | — | — | no order |
| 10-29 11:19 | HBAN | L | 100 (ORDER 100 sh) | 62 | 62 | 1 @ $15.65 | remainder cancelled | operator close 10-30 @ $15.66 | $0.01 | pre-fix, inadmissible |
| 10-29 11:48 | SSRM | S | 100 (ORDER 100 sh) | 34 | 34 | 1 @ $29.67 | remainder cancelled | operator close 10-30 @ $26.12 | $3.55 | pre-fix, inadmissible |
| 10-29 12:11 | WGS | L | 73 (POSITION $5k) | 14 | 14 | 1 @ $64.00 | remainder cancelled | operator close 10-30 @ $68.56 | $4.56 | pre-fix, inadmissible |
| 11-02 10:17 | BTU | S | 100 (ORDER 100 sh) | 45 | — | — | DEFERRED LIVE_INTERNAL_SIMULATION_DEFERRED | — | — | no order |
| **11-02 12:22** | **BFAM** | S | 91 (POSITION $5k) | **18** | 18 | **1 @ $54.70** | remainder cancelled | EOD flatten 15:50 @ $54.52 | $0.18 | EXACT capacity = 1 |
| **11-02 12:39** | **STLD** | L | 19 (POSITION $5k) | **3** | 3 | **3 @ $255.21** | FILLED | EOD flatten @ $251.56 | −$10.95 | capacity ≥ 3 |
| **11-02 12:49** | **PSX** | S | 18 (POSITION $5k) | **3** | 3 | **3 @ $276.71** | FILLED | EOD flatten @ $276.26 | $1.35 | capacity ≥ 3 |
| 11-02 13:02 | ZBCN/USD | S | 2,619,172.34 (POSITION $5k) | 99,999 | 99,999 | 0 | REJECTED SIM_NO_ELIGIBLE_VOLUME | — | — | capacity < approved |
| 11-02 14:38 | LNG | S | 16 (POSITION $5k) | 3 | 3 | 3 @ $311.99 | FILLED | EOD flatten @ $311.91 | $0.24 | capacity ≥ 3 |
| 11-03 09:02 | XRP/USD | L | 3,900.37 (POSITION $5k) | 775.18 | 775.18 | 0 | REJECTED SIM_NO_ELIGIBLE_VOLUME | — | — | capacity < approved |
| 11-03 09:08 | XRP/USD | L | 3,915.00 (POSITION $5k) | 781.23 | 781.23 | 0 | REJECTED SIM_NO_ELIGIBLE_VOLUME | — | — | capacity < approved |
| 11-03 09:16 | XA01:79FDCDF7A19A22BC | S | 14,797.72 (POSITION $5k) | 2,941.12 | 2,941.12 | 0 | REJECTED SIM_NO_ELIGIBLE_VOLUME | — | — | capacity < approved |
| 11-03 10:00 | XE | L | 100 (ORDER 100 sh) | 89 | — | — | DEFERRED LIVE_INTERNAL_SIMULATION_DEFERRED | — | — | no order |
| **11-03 10:57** | **SION** | L | 100 (ORDER 100 sh) | **100** | 100 | **4 @ $3.77** | remainder cancelled | open at cutoff | unrealized −$0.76 | EXACT capacity = 4 |
| 11-03 11:16 | XA01:23290BFD77C4A541 | L | 160,102.47 (POSITION $5k) | 24,999.5 | 24,999.5 | 0 | REJECTED SIM_NO_POST_SIGNAL_BAR | — | — | no bar |
| 11-03 13:01 | GOOG | L | 17 (POSITION $5k) | 3 | 3 | 3 @ $279.26 | FILLED | open at cutoff | unrealized −$0.09 | capacity ≥ 3 |

The 28 other automation intents never reached an order:
- 16 were refused before sizing. Ten were `PORTFOLIO_VALUATION_NOT_CURRENT` + `UNPLANNED_CARRY_PENDING` during the
  10-28/29 carry incident; three `UNPLANNED_CARRY_PENDING`; one `PORTFOLIO_VALUATION_NOT_CURRENT`; one with
  `ENTRY_WINDOW_CLOSED`; one `ACTION_INPUT_CHANGED`.
- 12 crypto entries were deferred `REQUIRED_PRICE_MISSING`: no fresh post-intent Kraken print. Their pair economics
  were never persisted, so BUILD 22 cannot be replayed for them.

Three ENTER decisions never became intents. Two were the 11-02 defects already fixed: A5BABC (preview TypeError →
`043c03aa`) and AZO at $3,232.94 (`ALLOCATION_QUANTITY_INVALID` scope error → `f8437905`). The third is a BTC/USD
revalidation.

**SION entry price:** $3.77 (fill 377 minor), recorded. **Price evidence:** the decision reference quote and the
recorded fill price. No price is inferred.

### Sizing pipeline and controlling rule at each transition

| Step | Code | Rule |
|---|---|---|
| Model proposal | `action-proposal/1.0.0` | Direction and conditions only. **No quantity.** |
| Automation size | `intelligence/inference/paper_automation.py:382 size_entry` | min of: position notional $5,000; per-trade risk $500 ÷ 2% adverse move = $25,000; aggregate $75,000 − exposure; buying power (cash − 150% of equity short value, 200% crypto); account 100 sh/order, 500 sh/position (crypto: $5,000 order/position caps); floor to whole shares or venue step |
| Pre-trade risk | `ui_api/screener_action.py:442 assess_entry_risk` → `intelligence/execution/engine.py:145 build_proposal` / `:313 assess` | proposal = min(automation qty, `size_fixed_fraction_nav_with_caps`). Target = floor(equity × `trade_fraction_nav` 0.01) at the reference price, capped by 100 sh × price, 500 sh × price, 25% symbol concentration, 100% NAV gross, 100% NAV net, and cash for buys; floor to whole shares |
| Re-preview | `ui_api/paper_automation.py:1666-1681` | On a reduction, a fresh preview at the approved size |
| Ledger risk | `paper/execution.py:303 execute_order_intent` → `evaluate_risk` | Account caps; open orders ≤ 3 |
| Fill | `execution/simulator.py` `phase7.bar-conservative/1.1.0` | The first L1 bar strictly after the order. Buys pay the ask/high, sells the bid/low. Fill ≤ floor(window volume × 1/100) |
| Window volume | `market_data/execution_event_buffer.py:169` | Cumulative-day-volume delta from the earliest buffered event inside the trailing 60 s |
| Remainder | `ui_api/paper_automation.py:1709-1712` | Any unfilled remainder is cancelled immediately (`UNFILLED_REMAINDER`) |

### What the "1%" actually is (§3.3)

- It is `ExecutionPolicyV1.trade_fraction_nav = 0.01`, a **code default** in `build_execution_policy`
  (`intelligence/execution/policy.py:12`). `assess_entry_risk` does not override it. It is **not a field of the
  stored owner policy** `PAP-5f5ab573…`, whose position limit is the $5,000 `max_position_notional_minor`. The value
  enters each call's derived execution-policy id, but that repository is in memory and not durable.
- **Semantics: a target initial entry notional**, floor(equity × 1%), sized once at entry. It is not:
  - a loss limit;
  - a margin requirement;
  - a cap maintained through the trade (positions are never re-sized).
- Equity is cash + signed marked position value, so short proceeds do not raise it.
- **Loss is a separate quantity.** The owner's only loss-based bound is the $500 loss at a 2% adverse move, which
  allows $25,000 of notional and never bound.
- Decisions carry **no price stop**. Exits are thesis/expiry conditions and the 15:50 ET flatten. "Loss at stop" is
  therefore undefined. Gap risk on a $1,000 position is about $100 at a 10% gap.
- Short initial margin is 50% of short value. The buying-power reserve is 150% of short value, because proceeds are
  held.
- **Whole-share rounding** keeps $255–$312 stocks at 3 shares: 77–94% of the 1% target (STLD $765.63, PSX $830.13,
  LNG $935.97, GOOG $837.78).
- At 1%, any stock above about $1,000 is unsizeable (AZO). Below $10, the 100-share order cap binds before the 1%
  rule (SION, BTGO).

## B. Capital utilization (§3.6)

| Measure | Value |
|---|---|
| Maximum permitted notional per position | $5,000 automation cap; ~$1,000 effective BUILD 22 target; 100 sh/order |
| Maximum permitted aggregate exposure | $75,000 (75% NAV); 15 positions; overnight $25,000 / 5 positions |
| Average admissible filled position notional (6 equity fills) | $573.22 (BFAM $54.70 … LNG $935.97) |
| Peak single position (admissible) | $935.97 (LNG) |
| Peak gross exposure, whole window (all actual fills, cost basis) | $2,586.43 (2.59% NAV), 11-02 14:38–15:50 ET |
| Peak net / long / short | $1,055.17 / $852.86 / $1,820.80 |
| Peak short initial margin / buying-power reserve | $910.40 / $2,731.20 |
| Time-weighted gross, whole window (10-28 15:03 ET → cutoff) | $111.50 (0.11% NAV); flat 62.4% of the time |
| 11-02 regular session (post-fix, full day) | time-weighted gross 0.96% NAV; peak 2.59%; flat 46.5% of the session |
| 11-03 regular session to 13:53 ET | time-weighted gross 0.12% NAV; flat 36.0% |
| Approved vs filled (admissible orders) | $8,686.70 submitted → $3,439.29 filled (39.6%) |
| Equity vs crypto | Equity 6/6 admissible orders filled at least one share. Crypto: 0 of 5 orders filled, plus 12 deferred before any order |
| Average cash | Cash $99,145.66 at cutoff. Cash rose with short proceeds and fell with long purchases; it was never the binding limit |

**Unused capacity is explained mainly, in order, by:**
1. Few qualifying ENTER decisions: 51 in roughly five sessions, including the 10-30/31 non-trading period.
2. Gates before sizing: 16, mostly the 10-28/29 carry incident.
3. Crypto price-evidence deferrals: 12.
4. The 1% BUILD 22 target.
5. Single-bar 1/100 participation.

No cash, buying-power, aggregate-exposure, concentration or open-position limit ever bound. Even with every scenario
order fully filled, 5% would have peaked at 14.9% of NAV.

## C. Partial fills (§3.5)

- **BFAM (11-02):**
  - **Order.** Submitted 18 (MARKET short) at 17:22:06.395Z. Bar at 17:22:07.035Z (+0.64 s); filled 1 at $54.70, the
    bid/low. Bid/ask at the decision were $54.72/$54.77.
  - **Capacity.** 18 shares need ≥ 1,800 traded shares in the window. One share proves the window held **100–199
    shares**. The simulator then had no capacity left, and the automation cancelled the remaining 17 within 7 ms
    (`PARTIALLY_FILLED → CANCEL_PENDING → CANCELLED`). There was one fill opportunity; time in force is effectively
    immediate-or-cancel; no price limit applied.
  - **Classification:** legitimate under the execution contract. It is not an accounting defect: cash, position and
    realized P&L replay exactly.
  - **Unresolved:** BFAM's day volume was 715,080 by 12:21 ET (about 4,178 shares/min). 100–199 shares is only
    2.4–4.8% of an average minute, about 1.4–2.8 s of average trading. Persisted evidence cannot tell a quiet minute
    from a buffered history shorter than 60 s (EX-2). The bar's volume and window span are not stored, and BFAM is
    not a captured stream.
- **SION (11-03):** 100 shares submitted; 4 filled at $3.77 ⇒ 400–499 shares in the window, about 45% of SION's
  day-average minute (944 shares). Ordinary thin liquidity. The 96-share remainder was cancelled by the same rule.
- **10-28/29 one-share fills (RCL, BTGO, CRGY, HBAN, SSRM, WGS):** these used the pre-`993c202a` synthetic volume
  of 100 (1/100 → always 1 share), a known defect fixed and deployed on 10-29 at 17:38Z. They carry no
  `bar_construction` and are excluded as liquidity evidence.
- **Crypto:**
  - Four orders were rejected `SIM_NO_ELIGIBLE_VOLUME`: ZBCN, XRP ×2 and 79FDCDF7. Each fill print's 1/100 share was
    below the order or the venue minimum.
  - One order was rejected `SIM_NO_POST_SIGNAL_BAR`: no print after the order.
  - The account has zero crypto fills.
- **Simulator correctness:** the 15 new tests drive the real `BarConservativeSimulator`. In every volume/size
  combination, fill = min(approved, floor(V/100)). The terminal remainder state and the ledger agree.
- **No defect in partial-fill or cancellation handling was found.**

## D. Alternative-policy comparison (HYPOTHETICAL — conditional on the baseline decision stream)

Only `trade_fraction_nav` varies. Every other cap, the decisions, their timing and the execution contract are the
baseline's. Specs: `results-final\*.spec.json`, schema `imp.sizing-research-scenario/1`, each with its `spec_sha256`,
source revision `68a320ac`, the hashes of the 10 sizing source files and the evidence-file hashes. Two independent
runs produced byte-identical outputs.

The **supported** columns credit a fill only up to what the baseline outcome proves about the single bar the order
used. **UNVERIFIED** extends already-filled baseline positions to the scenario size at the same prices: no market
impact, and exit capacity assumed. It is not evidence and not an execution simulation.

| Metric | 1% baseline | 2% | 3% | 5% |
|---|---:|---:|---:|---:|
| Requested notional (automation) | $74,337.16 | $74,337.16 | $74,337.16 | $74,337.16 |
| Risk-approved notional | $16,959.40 | $32,107.92 | $44,941.57 | $69,121.65 |
| Submitted notional, admissible orders | $8,686.70 | $17,809.53 | $26,376.22 | $44,709.48 |
| **Filled notional — supported** | **$3,439.29** | **$3,439.29** | **$3,439.29** | **$3,439.29** |
| Filled notional — UNVERIFIED extension | $3,439.29 | $7,619.98 | $11,244.70 | $19,638.81 |
| Fill rate (supported ÷ admissible submitted) | 39.6% | 19.3% | 13.0% | 7.7% |
| Peak gross — supported / UNVERIFIED | 2.59% / 2.59% NAV | 2.59% / 5.65% | 2.59% / 8.44% | 2.59% / 14.88% |
| Time-weighted gross — supported / UNVERIFIED | 0.047% / 0.047% | 0.047% / 0.105% | 0.047% / 0.156% | 0.047% / 0.273% |
| Peak short value / reserve — UNVERIFIED | $1,820.80 / $2,731.20 | $3,863.61 / $5,795.41 | $5,629.71 / $8,444.56 | $10,027.32 / $15,040.98 |
| Peak loss at 2% adverse move — UNVERIFIED | $51.73 | $113.01 | $168.75 | $297.53 |
| Peak loss at 10% gap — UNVERIFIED | $258.65 | $565.01 | $843.71 | $1,487.64 |
| Realized P&L — supported | −$9.18 | −$9.18 | −$9.18 | −$9.18 |
| Realized P&L — UNVERIFIED | −$9.18 | −$21.74 | −$34.75 | −$59.79 |
| Commission + fees; borrow | $0; $0 | $0; $0 | $0; $0 | $0; $0 |
| Max realized drawdown — supported / UNVERIFIED | $10.95 / $10.95 | $10.95 / $25.55 | $10.95 / $40.15 | $10.95 / $69.35 |
| Evidence coverage (20 sized entries) | 2 exact, 4 lower-bound, 4 crypto unresolved, 1 no bar, 6 pre-fix inadmissible, 3 no order | same | same | same |

**Per-instrument approved quantities, 1/2/3/5%:**
- BFAM 18/36/54/91, where 91 is the automation cap.
- STLD 3/7/11/19.
- PSX 3/7/10/18.
- LNG 3/6/9/16.
- GOOG 3/7/10/17.
- SION 100 at every level (100-share cap).
- BTU, XE, CRGY and HBAN rise to 100, and stop there.
- AZO stays unsizeable to 3% and gets 1 share at 5%. Its execution is unknown.
- Larger fractions never bypassed another cap. The tests cover the $5,000 cap, the 100-share cap, aggregate
  exposure and the short reserve.

Mark-to-market drawdown cannot be computed (intraday marks are not persisted). The realized drawdown is one STLD loss.
Two sessions and four completed admissible round trips cannot rank these scenarios, and none is called more
profitable.

## E. Engineering findings

- **Correct behavior (verified by exact replay through the real functions):**
  - every equity reduction;
  - the 1% semantics;
  - rounding;
  - buying power with the 150% short reserve;
  - partial-fill and cancel accounting.
- **SZ-1 — demonstrated sizing defect, conservative, NOT fixed (founder decision).**
  - **What:** `assess_entry_risk` converts a crypto quote to ledger cents with `ROUND_CEILING`
    (`ui_api/screener_action.py:463-464`), so every pair under about $1 is sized at an inflated price.
  - **Observed:** ZBCN at $0.001909 was priced at $0.01. Its "1%" order of 99,999 units was worth **$190.90
    (0.19% NAV)**. XA01:23290BFD at $0.0312 was priced at $0.04 and approved at $781.
  - **Direction:** the error only ever makes orders smaller; no limit was exceeded and no fill occurred.
  - **Why not fixed here:** a fix changes BUILD 22's integer price contract (`MarketQuoteV1.bid_minor: int`) and the
    risk authority's policy identity, which is not a narrow correction.
  - **Pinned** by `test_subcent_pair_is_priced_at_one_ledger_cent_by_build22`.
  - **Options:**
    - (a) price BUILD 22 at the pair's native scale (a contract change);
    - (b) compute the 1% quantity at native precision and pass it as the allocation input;
    - (c) accept it and document it.
- **SZ-2 — design gap, not a defect.** The pre-model sizeability floor `unsizeable_from_flat` checks only the owner and
  account caps. Model calls are therefore spent on stocks above about $1,000 that BUILD 22 then refuses (AZO 11-02).
  Founder decision.
- **EX-1 — contract, not a defect.** One bar, then immediate cancel of any remainder. An entry can take at most 1% of
  the ≤60 s of volume before it. A larger allocation cannot work across later bars without changing the fill contract.
- **EX-2 — observability gap.**
  - **Missing:** fill records omit the bar volume, the eligible capacity and the actual window span.
  - **Effect:** a buffered history shorter than 60 s silently shrinks the "60 s" volume. That is conservative, but
    it is mislabelled `VENUE_TRADED_VOLUME_60S`.
  - **Implemented locally after founder approval (2026-11-03), NOT deployed.** The execution buffer now records the
    span its volume actually covers (`bar_payload.volume_window_ns`; `None` when there is no earlier count). The
    simulator records `participation_evidence` on every order that reaches a fill bar, including rejections with
    `SIM_NO_ELIGIBLE_VOLUME`, and on the fill. The fields are `bar_available_time`, `bar_volume`,
    `eligible_quantity`, `participation_cap`, `previously_allocated`, `volume_basis` and `volume_window_ns`.
  - **Unchanged:** fill and order behaviour, prices, quantities, `order_id`, `fill_id` and preview ids. The fields are
    additive, set after identity hashing, and the preview binds only intent claims.
  - **Tool:** `capacity_bound` uses recorded capacity when it is present (kind `RECORDED`), so future orders are
    evaluated exactly at any size. Historical orders carry no evidence, so their results are unchanged
    (byte-identical rerun).
  - **Tests:** 8 tests in `test_paper_fill_participation_evidence.py`, red on the old code (8/8) and green after.
    Guarded neighbour suites: 176 + 252 + 43 pass. The one other error is the runner's by-design `socket.bind` denial
    in `HttpRouteTests`.
  - **Release:** it reaches production only through a separately approved release.
- **Defects fixed in this lane:** none were needed in production code. Earlier sizing-adjacent defects
  (`993c202a`, `043c03aa`, `f8437905`) are confirmed in this evidence.
- **Tests added:** 15 in `test_sizing_research_scenarios.py`.
  - **Coverage:**
    1. baseline reproduction;
    2. rounding;
    3. risk limits;
    4. no cap bypass;
    5. no manufactured volume (driving the real simulator);
    6. partial fill and cancel;
    7. short reserve;
    8. margin and buying power;
    9. fees;
    10. exposure;
    11. production policy unchanged;
    12. isolation (refuses `state-normal`, no mutation of the evidence);
    13. reproducibility;
    14. missing evidence fails visibly;
    15. no look-ahead (a same-instant fill is invisible).
  - **Result:** guarded runner `sizing-research-02`: **15 run, 0 failures, 0 errors, 0 skips, 0 guard denials**.
- **Limitations:**
  - Historical marks are not persisted; replay equity uses last-fill marks.
  - ZBCN needed **equity calibration**: positions were open, and the recorded approval of 99,999 at a 1-cent price
    implies equity of $99,999.00–$99,999.99. The replay uses the in-range value nearest the proxy.
  - Equity boundary sensitivity (±$50) never flips a whole-share quantity.

## F. Policy assessment

- **Is 1% the main reason positions are small?**
  - **Approved size:** yes, for stocks priced from $10 to $1,000. It cut every one of them from the $5,000 automation
    size to about $1,000.
  - **Filled size:** no. Wherever the evidence is exact, liquidity binds first (BFAM, SION, all crypto).
- **Do other constraints dominate?**
  - Opportunity count and pre-sizing gates dominate capital utilization.
  - The 100-share cap dominates stocks under $10.
  - Single-bar participation dominates the thin names.
- **Would a larger allocation raise approved quantities?** Yes: 1.9× (2%), 2.6× (3%), 4.1× (5%) of approved
  notional. At 5% the BUILD 22 target meets the $5,000 owner cap, so 5% is the last level at which this parameter
  matters.
- **Would liquidity prevent those fills?**
  - **Proven for BFAM and SION:** no change at any level.
  - **Unknown for STLD, PSX, LNG and GOOG.** At 5% they would need ≥ 1,600–1,900 shares in the ≤60 s window. STLD's
    day-average was about 1,551 shares/min, so an average minute would not fill 19 shares. This is context, not
    evidence.
- **What the data supports:** the observed small trades are explained by existing rules plus one conservative crypto
  rounding defect.
- **Unproven:** any fill, P&L or risk benefit from a larger allocation, and any optimal percentage.
- **Evidence needed before a production change:**
  1. the EX-2 fill evidence, prospectively, on the current policy;
  2. enough admissible entries across more sessions and both asset classes (crypto has zero fills);
  3. mark-to-market history for drawdown;
  4. a founder decision on the execution contract (EX-1);
  5. a defined stop or loss-at-exit semantics if larger sizes are wanted.
  After those, re-run this tool on the new capture.
- **Options for the founder (none chosen here):**
  - **O1:** keep 1%.
  - **O2:** set a different BUILD 22 fraction. This is a production policy change. Recording it in the stored owner
    policy rather than a code default would make it auditable.
  - **O3:** release EX-2 (now built locally), collect evidence, then decide.
  - **O4:** revisit the single-bar fill contract.
  - **O5:** choose an SZ-1 fix (a, b or c).
  - **O6:** align the SZ-2 pre-model floor.

## G. Production preservation (13:53 ET, read-only)

`production-verification-20261103T185350Z.json` — all 15 checks pass:
- **Serving build:** `68a320ac331ceb5539b18794808b7828cf33a754` / `BUILD-d3722000d424b2121e432a1b`.
- **Account and policy:** account `507F5D0E…D269`; policy `PAP-5f5ab573bd7e15eabef35495609689b1`. The stored policy
  bytes are unchanged across this lane (sha256 `458c93db…`).
- **Controller:**
  - arming `PAA-b11f6e3d9dc503be29d0e41982af3e80`;
  - run `PAR-db784e001fc94f8aa5a2d40b`;
  - controller RUNNING, last cycle completed at 18:53:44Z;
  - PAPER_ONLY, no live capital, no emergency.
- **Ledger:** 195 contiguous, unique events. Replayed cash $99,145.66 and realized −$1.48 equal the account.
  Positions are SION 4 and GOOG 3, matching the 2 open positions and the marks.

**The active 1% allocation (BUILD 22 default) and every policy limit were not changed.** All production access was
GETs or `mode=ro` + `query_only` SQLite reads with 20–25 s deadlines, each under 0.1 s. No heavy disk work, no
scenario run against the serving ledger, no keeper/collector/trader interaction. The staged `33c6c1b9` release and the
capture-overflow incident are untouched and remain open.

## H. Records

This document; `docs/engineering/WORK_LOG.md` entry. Raw evidence and unredacted account and transaction records stay
local in the evidence folder. Nothing was published externally.
