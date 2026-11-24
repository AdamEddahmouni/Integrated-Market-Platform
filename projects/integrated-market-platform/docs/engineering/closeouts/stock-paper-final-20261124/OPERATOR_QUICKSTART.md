# OPERATOR_QUICKSTART — autonomous stock Paper candidate

## What is running now

- Installed: `BUILD-813d02dcdf9285b7b406565f` @ `dbc0822f`.
- Local code candidate: `cdb93651` on `closeout/stock-paper-final-20261124`; **not installed**.
- Controller: armed and desired `RUNNING`, but safely `BLOCKED_BY_AUTHORITY`; worker alive; no working orders.
- Two legacy simulated crypto shorts remain. The stock-only candidate does not close them automatically.
- Stock discovery is blocked by a missing pinned local-runtime trust archive.
- H-1a remains ACTIVE. No document here authorizes deploy, restart, re-arm, policy change, release, or live/broker execution.

## Safe read-only checks

From `D:\IMP`:

```powershell
& 'D:\IMP\IMP-PORTABLE-20261010-112922-939c2b57\runtime\python-3.11\python.exe' 'D:\IMP\IMP-PORTABLE-20261010-112922-939c2b57\RUN_IMP.py' status
curl.exe -s -m 20 'http://127.0.0.1:8766/paper/automation/status'
curl.exe -s -m 20 'http://127.0.0.1:8766/paper/portfolio'
```

Read these together:

- `status`, `desired_state`, `armed`, `liveness`;
- `authority.allowed`, `authority.blockers`, `boundary`;
- `session`, `provider`, `engine`, `universe.last_result.reason`;
- `positions`, `working_orders`, `risk`.

The candidate UI's Paper overview presents the same facts first and puts detailed clocks behind a disclosure. A new report timestamp does not make old market data fresh.

## Why autonomous stock trading is blocked

### 1. Local AI trust archive is missing

Expected file:

`D:\IMP\IMP-PORTABLE-20261010-112922-939c2b57\cache\downloads\llama-b11269-bin-win-vulkan-x64.zip`

Expected SHA-256:

`34a27c239727047adc5aed80b656b13373ff136b27d28bd898a14b7b7283695a`

The model and `llama-server.exe` exist. The archive does not. Verification must stay fail-closed. The candidate now reports `LOCAL_RUNTIME_ARCHIVE_NOT_FOUND` before any multi-gigabyte model hash.

A hash-matching copy is already preserved at:

`D:\IMP\IMP-MIGRATION-BACKUP-20261009-191132-da825e16\payload\localappdata-IMP\downloads\llama-b11269-bin-win-vulkan-x64.zip`

Verified 2026-11-24: `33,093,265` bytes and the expected SHA-256 above. The backup remains gated by IMP-282/IMP-283.

Owner-approved repair: copy that exact verified archive to the expected path, verify source/destination hashes, and let the next admitted inference attempt verify it. Do not substitute another build, edit the manifest, download through the agent, or restart under H-1a without separate approval. A real completed managed inference receipt—not merely a configured provider—is the success evidence.

Session 03's isolated rehearsal passed: non-overwriting temporary copy, expected SHA-256, ZIP CRC, exact 51-file runtime set, and every active runtime executable/DLL hash. See `SESSION-03-RECOVERY.md` and `LOCAL-AI-ARCHIVE-REHEARSAL.json`. Full model verification and real inference remain separate gates.

### 2. Paper execution authority is disabled

Current installed configuration has `IMP_PAPER_EXECUTION=0`, `IMP_LIVE_INTERNAL_SIMULATION=0`, and `IMP_MOOMOO_LIVE=0`; restored execution is deferred and the provider is connected-degraded. Arming records owner intent but does not grant authority.

The candidate names the exact failed gate and refuses controller start with it. Recovery still requires separate owner rulings and the existing session/provider/keeper procedure. See `LOCAL-AI-AUTHORITY-DIAGNOSIS.md` in the dated evidence folder for the complete ordered procedure and rollback boundary.

### H-1a remains active despite a newer passing receipt

The stream receipt now passes at `2026-11-24T07:41:25Z` (keeper `VERIFY OK` at `07:41:54Z`). Under the existing 168-hour setting it expires `2026-12-01T07:41:25Z`. `RESULT.md` still records only the PR #518 scoped exception, and no separate founder release authorization exists. Do not treat the nightly pass as deployment, restart, rollback, storage-maintenance, or Paper authority permission.

## Legacy ETH/SOL shorts

Do not close, delete, migrate, or rewrite them through stock-only automation. Resolution requires a separately authorized, audited simulated-close procedure: freeze identity/attribution/mark clocks, prove pricing, use the canonical internal simulator with idempotency, reconcile cash/P&L/fees/positions, then close the legacy experiment under its existing procedure. Full steps are in `LOCAL-AI-AUTHORITY-DIAGNOSIS.md`.

## Candidate validation

From `D:\IMP\w-swarm-storage\projects\integrated-market-platform`:

```powershell
$env:IMP_PYTHON='D:\IMP\IMP-PORTABLE-20261010-112922-939c2b57\projects\integrated-market-platform\.venv\Scripts\python.exe'
$env:PYTHONPATH='src'
& $env:IMP_PYTHON tools/imp.py validate fast --workers 2
```

Session 03 FAST is 23/23; focused backend is 262 passed + 33 subtests and the crypto short suite is 30 passed + 7 subtests. Changed UI sources pass syntax transpilation, and browser Lighthouse accessibility is 1.00. Do not run changed/FULL/UI build or test work during 04:00–20:00 ET. The exact-HEAD off-hours queue contains changed validation and UI related/typecheck/build/budget checks; FULL follows only after those receipts are reconciled. Queued is not passed; inspect `D:\IMP\_move-logs\offhours-20261124\` before any release request.

## Owner-gated operations

Each needs explicit approval for that exact action:

- deploy/install the candidate;
- restart/stop API, UI, control, collector, OpenD, or keeper;
- pause/resume/re-arm/disarm automation;
- create/close/mutate a Paper experiment;
- resolve ETH/SOL positions;
- change execution/session/provider configuration;
- change sizing, caps, cost policy, AI budget, credentials, or entitlements;
- push, merge, tag, or release.

Approval of one action does not imply approval of another. H-1a's PR #518 exception is not deploy authority.

## After a future approved install

1. Record installed `BUILD-IDENTITY.json` into `IMP-tools\workspace-expectations.json`; render/check tracking.
2. Confirm exact source/build identity, authority, provider, model receipt, marks, positions, and working orders.
3. Reconcile legacy positions and stock-only experiment initialization under their approved procedures.
4. Measure `/paper/automation/report` over comparable workloads; require no HTTP 500 and acceptable latency. The candidate's isolated benchmark is not an installed SLO.
5. Run post-install smoke tests and ledger/cash/P&L reconciliation.
6. Observe a full regular session before claiming operational acceptance.
7. Stop/disarm through the approved procedure on authority, data, model, ledger, or reconciliation failure; never rewrite history.
