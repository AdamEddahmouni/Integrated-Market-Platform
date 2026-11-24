# ISSUE_REGISTER — stock Paper closeout

**Source base:** `82486a92`
**Code candidate:** `c80d0c53` (backend `43a8444b` plus final stale-data UI fix)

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
| SP-010 | P0 | QUEUED | Required changed/FULL/UI validation not complete | FAST 23/23 and focused backend green; off-hours queue has changed, UI related/typecheck/build/budget, FULL |
| SP-011 | P1 | FIXED | Paper report blurred market, valuation, controller and report clocks | `8eaeedc0`; explicit event/receive/available/valuation/controller/report/client-owned clocks; regression passed |
| SP-012 | P1 | PARTIAL | CVD/L2 did not reach autonomous candidate evidence | `8eaeedc0`; qualified CVD/LEVEL2 observations and correlation groups; fixture path/fallback tests pass; live entitlement/coverage unverified |
| SP-013 | P1 | IMPLEMENTED_PENDING_UI_GATES | Primary Paper view did not explain trader readiness | `8eaeedc0`; autonomous status/authority/data/AI/controller/positions/risk/results overview; detail polling reduced; UI gates queued |
| SP-014 | P1 | DEFERRED | Cost/slippage policy change | Would alter active experiment methodology; separate owner approval required |
| SP-015 | P2 | DEFERRED | Crypto/ETF/options/futures product expansion | Outside final product scope; legacy code/history preserved |

## Ordered remaining queue

1. Reconcile off-hours changed/UI/FULL receipts on the exact final candidate.
2. Restore the pinned local trust archive through an owner-approved source and prove a real managed inference receipt.
3. Obtain separate owner rulings for Paper authority/session activation and legacy crypto resolution.
4. Measure the installed report endpoint after a future approved install; compare against the isolated baseline.
5. Qualify live CVD/L2 entitlement, venue coverage, freshness and regular-session decision evidence.
6. Complete UI browser/accessibility acceptance and the operational install/recovery rehearsal.
