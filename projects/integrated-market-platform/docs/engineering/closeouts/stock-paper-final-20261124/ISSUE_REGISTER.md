# ISSUE_REGISTER — stock Paper closeout

**Source base:** `82486a92`
**Candidate HEAD:** `031d132d801a63b7d5421f55e7568d6bd4f1ff69`

| ID | Priority | Status | Finding / reproduction | Proof / blocker |
|---|---|---|---|---|
| SP-001 | P0 | FIXED | EOD/carry/margin closes projected as `MANUAL_TEST` | RED/GREEN `83ba88c2`; new EOD attribution test, deterministic-reason matrix, existing lineage/idempotency tests |
| SP-002 | P0 | FIXED | `US_EQUITIES`-only automation could admit a non-stock canonical identity from a forged decision | `938e0e45`; forged crypto entry and legacy close blocked with no order; valid stock E2E and legacy multi-asset crypto remain green |
| SP-003 | P0 | FIXED | Public reason-count keys such as `SYNTHESIS_DAILY_TOKEN_LIMIT` caused response leak-audit HTTP 500 | `15ea913f`; HTTP regression RED 500 -> GREEN 200; 5 leak tests + 7 subtests |
| SP-004 | P1 | FIXED | Slow-request/internal-error logs lacked timestamps | `031d132d`; UTC `at` field and focused privacy/duration test |
| SP-005 | P0 | OPEN | Live `/paper/automation/report` exceeded 60 s; retained log shows 95.4 s HTTP 500 | Needs measured profiling and safe optimization on candidate; not fixed by leak-guard patch |
| SP-006 | P0 | BLOCKED | Controller is `BLOCKED_BY_AUTHORITY` / `PAPER_AUTHORITY_UNAVAILABLE` | Runtime/session authority gate; owner-controlled. No mutation attempted |
| SP-007 | P0 | OPEN | Stock universe runs fail `LOCAL_ARTIFACT_VERIFICATION_UNAVAILABLE` | Reproduced in live status; root cause/fix not established |
| SP-008 | P0 | BLOCKED | Two legacy ETH/SOL simulated shorts remain | Owner-approved resolution required; stock-only automation will not close them |
| SP-009 | P0 | BLOCKED | Installed build is `dbc0822f`, not merged `82486a92` or candidate | Deploy/restart prohibited; H-1a scoped exception does not authorize this |
| SP-010 | P0 | QUEUED | Required changed/FULL validation not run during collecting window | Off-hours queue required; candidate is not closure-validated yet |
| SP-011 | P1 | OPEN | Paper payload `as_of_context` can reflect active-instrument receive time rather than projection time | Needs explicit projection-generated/valuation clocks and UI verification |
| SP-012 | P1 | BLOCKED | Live CVD/L2 -> autonomous decision integration not proven | Entitlement/coverage/freshness evidence unavailable; fixture-only work remains possible |
| SP-013 | P1 | OPEN | Daily-driver UI polish not performed | No UI files changed in this checkpoint |
| SP-014 | P1 | DEFERRED | Cost/slippage policy change | Would alter active experiment methodology; requires separate owner approval |
| SP-015 | P2 | DEFERRED | Crypto/ETF/options/futures product expansion | Outside final product scope; legacy code/history preserved |
