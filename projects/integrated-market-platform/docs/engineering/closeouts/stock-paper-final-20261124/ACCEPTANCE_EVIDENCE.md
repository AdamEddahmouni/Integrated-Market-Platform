# ACCEPTANCE_EVIDENCE — stock Paper closeout

**Code candidate SHA:** `cdb93651`
**Documentation candidate:** session 03 closeout update; the exact final branch HEAD is recorded in the session handoff. Changed/FULL/UI receipts must name the exact HEAD they tested.
**Base SHA:** `82486a9298956b4278d896b9c6b971886f19305f`
**Environment:** Windows, Python 3.11 venv at `D:\IMP\IMP-PORTABLE-20261010-112922-939c2b57\projects\integrated-market-platform\.venv`; `PYTHONPATH=src`; isolated worktree `D:\IMP\w-swarm-storage`.

## Reconciliation

- Remote `main`: `82486a92`; installed: `dbc0822f`; candidate code: `cdb93651`.
- H-1a ACTIVE; `RESULT.md` is scoped only to PR #518 merge approval.
- Live status GET at 19:24Z: armed, `BLOCKED_BY_AUTHORITY`, worker alive, no working orders, two legacy crypto shorts.
- Local AI diagnosis: pinned model/runtime exist; required trust archive absent from `cache\downloads`.
- Collecting window was active for UI/changed/FULL work; those jobs remain queued, not passed.

## Session 03 stabilization evidence

### Backend and policy

```powershell
$env:PYTHONPATH='src'
& 'D:\IMP\IMP-PORTABLE-20261010-112922-939c2b57\projects\integrated-market-platform\.venv\Scripts\python.exe' -m pytest tests/platform/test_local_runtime_validation.py tests/intelligence/test_paper_automation_policy.py tests/trading_correctness/test_paper_automation.py tests/intelligence/test_news_candidate_evidence.py -q
```

Result on `666b2a23` plus the session 03 working tree: **262 passed, 33 subtests passed** in 87.75 s.

```powershell
& 'D:\IMP\IMP-PORTABLE-20261010-112922-939c2b57\projects\integrated-market-platform\.venv\Scripts\python.exe' -m pytest tests/trading_correctness/test_paper_crypto_shorts.py -q
```

Result: **30 passed, 7 subtests passed** in 14.65 s. This includes the separately authorized manual legacy-cover proof and the corrected canonical-instrument fixture for the pre-existing cover-split regression.

Mandatory FAST on the session 03 working tree: **23 passed, 0 skipped/failures/errors**.

### Request boundary

Production `UiApiHandler` `/paper/automation/report` on loopback, leak audit and JSON serialization, in-memory ledger and temporary SQLite automation repository:

| Fills | Sequential median | Max | p95 | Errors | 4-worker median | Concurrent errors |
|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | 44.763 ms | 73.994 ms | 45.819 ms | 0 | 199.138 ms | 0 |
| 5,000 | 297.015 ms | 349.853 ms | 346.270 ms | 0 | 1,310.220 ms | 0 |

Stable non-clock response content was identical across sequential and concurrent reads. This is not installed HTTP/SQLite-ledger acceptance. See `REPORT-BOUNDARY.md` and raw JSON.

### Local AI archive rehearsal

`LOCAL-AI-ARCHIVE-REHEARSAL.json`: **PASS** — expected 33,093,265-byte SHA-256, non-overwriting temporary copy, ZIP CRC, exact 51-file runtime set and every active executable/DLL hash. No active cache write, server start, model invocation, or 2.5 GB model rehash.

### Browser and accessibility

Candidate dev server on `5174`, read-only installed API data. Paper overview mounting, growing layout, blocker explanations, stale-read handling and stock-discovery anchor were browser-verified. The bridge lazy-loads only `PaperNowPage`, avoiding the unused Demo/Live desk graph. Lighthouse: **accessibility 1.00, best practices 1.00**; SEO 0.60 is deferred for the internal app. See `UI-BROWSER-QA.md`, screenshots and `UI-LIGHTHOUSE.json`. Changed UI files pass TypeScript syntax transpilation; Vitest/typecheck/Vite/budget remain separate gates.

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

Historical exact-revision backend run on `3550f1c8`: **405 passed, 41 subtests passed** in 95.65 s. The subsequent `c80d0c53` commit changed only the Paper overview's stale-data handling and its UI regression; targeted TypeScript syntax transpilation passed, while full UI gates remained queued. Session 03 evidence above supersedes it for the current code candidate.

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

The original six jobs were still pending at session start and no validator was running. Session 03 replaces them at freeze with exact-HEAD-guarded jobs for:

1. changed validation — `tools/imp.py validate changed --since origin/main --workers 2 --json .local/developer-workflow/changed.json`;
2. Vitest related tests for every changed UI source/test;
3. TypeScript `--noEmit -p tsconfig.typecheck.json`;
4. Vite production build;
5. bundle-budget check.

FULL is deliberately deferred until those five receipts are reconciled, so a UI regression cannot waste a FULL run on an obsolete candidate. Each wrapper refuses a dirty tree or a HEAD other than the frozen SHA and rechecks HEAD after completion. The authoritative queue snapshot is `OFFHOURS-QUEUE-SESSION03.json`; no result is described as passed before its receipt exists.

## Still not established

- UI Vitest/typecheck/build/budget results (browser interaction and Lighthouse accessibility are recorded above).
- Changed and FULL validation on the final applicable candidate.
- Candidate CI on a pushed SHA (nothing pushed).
- Installed-runtime report latency or HTTP acceptance.
- Real managed local-model inference after archive restoration.
- Live CVD/L2 entitlement, venue coverage and regular-session decision evidence.
- Deploy/restart/rollback rehearsal and operational trading acceptance.

A FULL result is valid only for the exact final candidate SHA. These gates remain BLOCKED/QUEUED, not PASS.
