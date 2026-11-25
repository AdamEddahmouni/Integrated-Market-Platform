# ISSUE_REGISTER — stock Paper closeout

**Source base:** `82486a92`
**Code candidate:** session 03 branch HEAD after the exact-HEAD validation repairs; exact SHA is recorded in the external `SESSION-03-CANDIDATE.json` manifest

| ID | Priority | Status | Finding / reproduction | Proof / blocker |
|---|---|---|---|---|
| SP-001 | P0 | FIXED | EOD/carry/margin closes projected as `MANUAL_TEST` | `83ba88c2`; deterministic attribution regression and lineage tests |
| SP-002 | P0 | FIXED | `US_EQUITIES`-only automation could admit a non-stock canonical identity | `938e0e45`; real canonical ETF metadata test added in `8eaeedc0`; forged entry/close blocked |
| SP-003 | P0 | FIXED | Public reason-count keys caused response leak-audit HTTP 500 | `15ea913f`; HTTP RED 500 -> GREEN 200 |
| SP-004 | P1 | FIXED | Slow-request/internal-error logs lacked timestamps | `031d132d`; UTC duration/privacy regression |
| SP-005 | P0 | IMPROVED | Report repeatedly rebuilt orders, positions and ledger state | `8eaeedc0`; one shared read snapshot; 5,000-fill median 1,034.99 -> 284.96 ms; installed HTTP acceptance pending |
| SP-006 | P0 | DIAGNOSED | Controller `BLOCKED_BY_AUTHORITY` / `PAPER_AUTHORITY_UNAVAILABLE` | `8eaeedc0` names environment/authority/mode/restore gates; start refuses precisely; owner-controlled config remains blocked |
| SP-007 | P0 | DIAGNOSED | Stock universe fails local artifact verification | Required `cache\downloads\llama-b11269-bin-win-vulkan-x64.zip` absent; hash-matching 33,093,265-byte backup copy verified; `8eaeedc0` adds precise `LOCAL_RUNTIME_ARCHIVE_NOT_FOUND` and safe identity diagnostics; copy/restart still owner-controlled |
| SP-008 | P0 | BLOCKED | Two legacy ETH/SOL simulated shorts remain | Owner-approved audited resolution required; procedure documented; stock-only gate will not close them |
| SP-009 | P0 | BLOCKED | Installed build predates remote and candidate | Deploy/restart prohibited; H-1a scoped exception is not deploy authority |
| SP-010 | P0 | QUEUED | Required changed/FULL/UI validation not complete | First `5aa9a75d` queue reconciled: changed 8,978 passed/39 skipped/2 stale-fixture failures; UI 844 passed with two worker timeouts; typecheck one annotation error; build/budget passed. Repairs focused green; final exact-HEAD five-job queue and FULL pending |
| SP-011 | P1 | FIXED | Paper report blurred market, valuation, controller and report clocks | `8eaeedc0`; explicit event/receive/available/valuation/controller/report/client-owned clocks; regression passed |
| SP-012 | P1 | PARTIAL | CVD/L2 did not reach autonomous candidate evidence | `8eaeedc0` plus session 03 A–I scenario matrix; qualified transport, conflict, stale, missing-depth, unknown-aggressor and sequence-gap behavior proven; live entitlement/coverage unverified |
| SP-013 | P1 | IMPLEMENTED_PENDING_UI_GATES | Primary Paper view did not explain trader readiness | Now mounted in Paper mode; plain-language blockers, honest clocks, stale-read handling and stock-discovery link; Lighthouse accessibility 1.00; automated UI gates queued |
| SP-014 | P1 | DEFERRED | Cost/slippage policy change | Would alter active experiment methodology; separate owner approval required |
| SP-015 | P2 | DEFERRED | Crypto/ETF/options/futures product expansion | Outside final product scope; legacy code/history preserved |
| SP-016 | P0 | FIXED | Corrupt runtime archive was rejected only after hashing the 2.5 GB model | Archive/runtime authentication now precedes the model hash; focused regression proves no model read on corrupt archive |
| SP-017 | P0 | FIXED | Provider health collapsed degraded/transitional/entitlement states into `CONNECTED` | Connected-degraded remains visible; unqualified and silent states fail closed; six-state focused matrix passes |
| SP-018 | P0 | FIXED | Report decision/AI totals silently stopped at the 200-row history cap | Exact totals plus explicitly scoped latest-200 breakdowns; ephemeral/SQLite/report regressions pass |
| SP-019 | P1 | FIXED | Paper overview existed but was not mounted by the application shell | Paper mode now mounts it above the existing Screener with a working stock-discovery link; browser-verified |
| SP-020 | P1 | FIXED | Automation controls could show stale running status after a failed poll | Failed status reads hide controls and recover on a fresh poll; UI regression queued for Vitest |
| SP-021 | P1 | FIXED | Blocker codes and `CURRENT` valuation quality lacked honest presentation | Plain-language explanations, progressive diagnostic codes, live/recorded `CURRENT` semantics; Lighthouse accessibility 1.00 |
| SP-022 | P1 | FIXED | Legacy crypto cover-split fixture lacked canonical admission required by stock-only gate | Fixture now supplies canonical instrument; full crypto short suite passes |
| SP-023 | P1 | VERIFIED_FIXTURE | Stock-only automation could be misread as blocking separately authorized legacy recovery | Isolated legacy short -> stocks-only policy -> canonical manual cover passes with no position remaining |

## Ordered remaining queue

1. Re-run the five exact-HEAD off-hours jobs on the repaired candidate, reconcile every receipt, then run one FULL on that unchanged SHA.
2. Restore the pinned local trust archive through an owner-approved source and prove a real managed inference receipt.
3. Obtain separate owner rulings for Paper authority/session activation and legacy crypto resolution.
4. Record the November 24 passing stream receipt in H-1a and obtain the separate founder release authorization; complete M5 rehearsal/rollback evidence.
5. Measure the installed report endpoint after a future approved install; compare against the isolated and request-boundary baselines.
6. Qualify live CVD/L2 entitlement, venue coverage, freshness and regular-session decision evidence.
7. Complete the operational install/recovery rehearsal and a real market-session observation.
