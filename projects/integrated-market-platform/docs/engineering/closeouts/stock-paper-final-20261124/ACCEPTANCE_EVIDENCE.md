# ACCEPTANCE_EVIDENCE — stock Paper closeout

**Code candidate SHA:** `031d132d801a63b7d5421f55e7568d6bd4f1ff69`
**Final validation SHA:** the exact branch HEAD after the closeout documentation commit (reported in the session handoff).
**Base SHA:** `82486a9298956b4278d896b9c6b971886f19305f`
**Environment:** Windows, Python 3.11 venv at `D:\IMP\IMP-PORTABLE-20261010-112922-939c2b57\projects\integrated-market-platform\.venv`; `PYTHONPATH=src`; isolated worktree `D:\IMP\w-swarm-storage`.

## Reconciliation

- Kickoff ZIP manifest: 9/9 SHA-256 matches.
- `workspace_check.py`: 37 OK, 1 WARN (`RESULT.md` now present), 0 FAIL.
- Remote `main`: `82486a92`; installed: `dbc0822f`; local candidate: `031d132d`.
- H-1a: ACTIVE; `RESULT.md` is scoped only to PR #518 merge approval.
- Live status GET at 18:43Z: armed, `BLOCKED_BY_AUTHORITY`, no working orders, two legacy crypto shorts.
- Live report GET: no response within 60 s; retained backend log shows 95,412.649 ms / HTTP 500.

## Focused validation

All commands ran from `projects/integrated-market-platform` with `IMP_PYTHON` set to the installed app venv.

| Command / selector | Result |
|---|---|
| `tools/imp.py validate fast --workers 2` | 23 passed, 0 skipped, 0 failures/errors; performance comparison `INSUFFICIENT_DATA` (23 vs reference 21) |
| `tools/imp.py test focused ...RiskTests::test_eod_flatten_trade_is_attributed_to_automation_not_manual` | RED before fix (`MANUAL_TEST`), GREEN after |
| Same + existing EOD idempotency + governed/manual lineage | 3 passed |
| Same + deterministic reason matrix | 4 passed |
| `pytest tests/intelligence/test_paper_automation_policy.py::SizingTests::test_stock_only_policy_requires_canonical_us_equity -q` | 1 passed, 7 subtests passed |
| `tools/imp.py test focused ...RiskTests::test_stock_only_policy_blocks_non_stock_at_authoritative_admission` | 1 passed; no order |
| Same class `test_stock_only_policy_blocks_automated_close_of_legacy_non_stock` + stock E2E | 2 passed |
| Existing multi-asset crypto autonomous execution selector | 1 passed |
| `tools/imp.py test focused ...HttpRouteTests::test_report_blocker_token_count_is_not_a_secret_leak` | RED 500 before, GREEN 200 after |
| `pytest tests/platform/test_response_leak_audit_prefilter.py::ReasonCountMapTests ...::LeakGateTests -q` | 5 passed, 7 subtests passed |
| `tools/imp.py test focused ...RequestDurationTests::test_duration_logs_status_and_route_without_query_or_credentials` | 1 passed |

## Fixture provenance

- Admitted BIYA fixture: `projects/short-squeeze-project/short-squeeze-core/tests/fixtures/validation/outcome_amendment/biya_market_bars_intraday.jsonl`
- Expected pinned SHA-256: `6895533AA441AE309BD944AE9AD2ACAB81B348CE972DB7E4287BCFF264389E3A`
- Copied from the preserved integration worktree; 8,046,257 bytes. Untracked and not staged.

## Not yet run

- `tools/imp.py validate changed --since origin/main`
- `tools/imp.py validate full --workers 2`
- UI tests/typecheck/build (no UI source changed)
- Live-provider CVD/L2 qualification
- Installed-runtime acceptance (deploy/restart not authorized)

A FULL result is valid only for the exact final candidate SHA. These gates remain BLOCKED/QUEUED, not PASS.
