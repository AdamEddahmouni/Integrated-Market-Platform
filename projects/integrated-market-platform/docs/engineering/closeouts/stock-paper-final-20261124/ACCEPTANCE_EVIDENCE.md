# ACCEPTANCE_EVIDENCE — stock Paper closeout

**Code candidate SHA:** `c80d0c53` (backend `43a8444b` plus final stale-data UI fix)
**Documentation candidate:** `957cdb78`; the exact final branch HEAD is recorded in the session handoff. Changed/FULL/UI receipts must name the exact HEAD they tested.
**Base SHA:** `82486a9298956b4278d896b9c6b971886f19305f`
**Environment:** Windows, Python 3.11 venv at `D:\IMP\IMP-PORTABLE-20261010-112922-939c2b57\projects\integrated-market-platform\.venv`; `PYTHONPATH=src`; isolated worktree `D:\IMP\w-swarm-storage`.

## Reconciliation

- Remote `main`: `82486a92`; installed: `dbc0822f`; candidate code: `c80d0c53`.
- H-1a ACTIVE; `RESULT.md` is scoped only to PR #518 merge approval.
- Live status GET at 19:24Z: armed, `BLOCKED_BY_AUTHORITY`, worker alive, no working orders, two legacy crypto shorts.
- Local AI diagnosis: pinned model/runtime exist; required trust archive absent from `cache\downloads`.
- Collecting window was active for UI/changed/FULL work; those jobs remain queued, not passed.

## Mandatory FAST

```powershell
$env:PYTHONPATH='src'
& $env:IMP_PYTHON tools/imp.py validate fast --workers 2
```

Result: **23 passed, 0 skipped, 0 failures/errors**. Performance comparison `INSUFFICIENT_DATA` (23 vs reference 21).

## Focused backend evidence

Combined command:

```powershell
& $env:IMP_PYTHON -m pytest `
  tests/platform/test_local_runtime_validation.py `
  tests/platform/test_portfolio_ledger_accounting.py `
  tests/intelligence/test_action_decision.py `
  tests/intelligence/test_hybrid_routing.py `
  tests/intelligence/test_news_candidate_evidence.py `
  tests/intelligence/test_paper_automation_policy.py `
  tests/trading_correctness/test_paper_automation.py `
  tests/trading_correctness/test_paper_experiment_accounting.py `
  tests/ui1/test_live_observational_state.py `
  tests/order_flow/test_order_book_sequence.py `
  tests/order_flow/test_order_book_freshness.py `
  tests/trading_correctness/test_cvd_session.py -q
```

Final exact-revision backend run on `3550f1c8`: **405 passed, 41 subtests passed** in 95.65 s. The final `c80d0c53` commit changes only the Paper overview's stale-data handling and its UI regression; targeted TypeScript syntax transpilation passes, while full UI gates remain queued.

Earlier regression reconciliation:

- An earlier report-equivalence assertion excluded `generated_at` but not the intentionally varying valuation clock. It was corrected to compare stable fields and separately verify the clock contract; the selector passed before the final exact-revision run.
- Authority diagnostics initially assumed `store.data_mode` on lightweight `SimpleNamespace` stores: 21 Action Decision failures. Fixed with a ledger-backed fallback; full `test_action_decision.py` then **50 passed + 14 subtests**.
- Status began surfacing the existing restored-session deferral, exposing three restart tests that expected `RUNNING` before the first cycle. Start now re-evaluates the existing execution gate and refuses/clears through the canonical path; all three recovery selectors passed. This strengthened fail-closed behavior rather than weakening the tests.

Key focused proofs:

- Missing/inaccessible/corrupt/mismatched/valid local artifacts, safe expected identity, and last-receipt engine status.
- Distinct authority environment/ledger/mode/restore blockers and disabled-environment start refusal.
- One order projection, one position projection, one ledger replay per report; no per-fill lookup.
- Market event/receive/available, valuation, controller, report and client-owned clock separation.
- Qualified ORDER_FLOW/CVD/LEVEL2 candidate evidence; stale CVD/depth refusal; correlated tape lanes count once; real canonical ETF metadata refusal.
- Existing stock entry/hold/exit/accounting, risk refusal, duplicate intent, restart, provider disconnect, EOD and attribution coverage remained green.

## Documentation validation

`tools/check_docs_links.py` passed: **335 governance Markdown files** checked, no broken internal links. Canonical tracking render/check passed **10/10** after updating IMP-262, IMP-267, IMP-269, IMP-285 and IMP-319.

## Isolated report benchmark

Evidence: `D:\IMP\_move-logs\stock-paper-closeout-20261124\REPORT-PERFORMANCE.md`, `bench_paper_report.py`, `REPORT-PERF-1000.json`, `REPORT-PERF-5000.json`.

| Workload | Before median | Candidate median | Before max | Candidate max | Errors |
|---|---:|---:|---:|---:|---:|
| 1,000 fills / 4,002 events | 135.04 ms | 40.67 ms | 156.95 ms | 42.20 ms | 0 |
| 5,000 fills / 20,002 events | 1,034.99 ms | 284.96 ms | 1,036.07 ms | 328.02 ms | 0 |

No p95 is claimed from five samples. This excludes HTTP, SQLite, leak audit, providers and model inference; it is not an installed endpoint SLO.

## Queued / not yet run

Off-hours queue `D:\IMP\.claude\offhours-queue.json` contains:

1. `stock-paper-changed-20261124` — `tools/imp.py validate changed --since origin/main --workers 2 --json .local/developer-workflow/changed.json`
2. `stock-paper-ui-related-20261124` — Vitest related tests for changed UI modules
3. `stock-paper-ui-typecheck-20261124` — TypeScript `--noEmit -p tsconfig.typecheck.json`
4. `stock-paper-ui-build-20261124` — Vite production build
5. `stock-paper-ui-budget-20261124` — bundle-budget check
6. `stock-paper-full-20261124` — `tools/imp.py validate full --workers 2 --json .local/developer-workflow/full.json`

Queue entries validated structurally. The runner correctly refused to start at 15:07 ET because the collecting window was active. No queued result is described as passed.

## Still not established

- UI test/typecheck/build/budget results and browser accessibility acceptance.
- Changed and FULL validation on the final applicable candidate.
- Candidate CI on a pushed SHA (nothing pushed).
- Installed-runtime report latency or HTTP acceptance.
- Real managed local-model inference after archive restoration.
- Live CVD/L2 entitlement, venue coverage and regular-session decision evidence.
- Deploy/restart/rollback rehearsal and operational trading acceptance.

A FULL result is valid only for the exact final candidate SHA. These gates remain BLOCKED/QUEUED, not PASS.
