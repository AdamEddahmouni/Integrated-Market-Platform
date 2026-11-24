# OPERATOR_QUICKSTART — stock Paper candidate

## Current installed state

The workstation is still running `BUILD-813d02dcdf9285b7b406565f` @ `dbc0822f`. The local candidate is `031d132d` on `closeout/stock-paper-final-20261124`; it is not installed.

The active controller is armed but safely `BLOCKED_BY_AUTHORITY`. Do not interpret "armed" as "trading". Two legacy crypto shorts remain; the stock-only candidate will not close them automatically.

## Safe read-only checks

From `D:\IMP`:

```powershell
& 'D:\IMP\IMP-PORTABLE-20261010-112922-939c2b57\runtime\python-3.11\python.exe' 'D:\IMP\IMP-PORTABLE-20261010-112922-939c2b57\RUN_IMP.py' status
curl.exe -s -m 20 'http://127.0.0.1:8766/paper/automation/status'
curl.exe -s -m 20 'http://127.0.0.1:8766/paper/portfolio'
```

Read `status`, `blockers`, `boundary`, `positions`, and `working_orders` together. `PAPER_AUTHORITY_UNAVAILABLE` means no autonomous order may be submitted.

## Candidate validation (off-hours only)

From `D:\IMP\w-swarm-storage\projects\integrated-market-platform`:

```powershell
$env:IMP_PYTHON='D:\IMP\IMP-PORTABLE-20261010-112922-939c2b57\projects\integrated-market-platform\.venv\Scripts\python.exe'
$env:PYTHONPATH='src'
& $env:IMP_PYTHON tools/imp.py validate changed --since origin/main --workers 2
& $env:IMP_PYTHON tools/imp.py validate full --workers 2
```

Do not run heavy validation during 04:00-20:00 ET. The closeout queue is used instead.

## Owner-gated operations

None of these are authorized by this document or the local branch:

- deploy/install the candidate;
- restart/stop API, UI, control, collector, OpenD, or keeper;
- pause/resume/re-arm/disarm automation;
- close or mutate the active experiment;
- resolve the ETH/SOL positions;
- change sizing, caps, cost policy, AI budget, credentials, or provider entitlements;
- push, merge, tag, or release.

Any such operation needs explicit approval for that exact action, preconditions, rollback, and evidence. H-1a's PR #518 exception is not a deploy authorization.

## After a future approved deploy

1. Record installed `BUILD-IDENTITY.json` into `IMP-tools\workspace-expectations.json`.
2. Re-run tracking render/check.
3. Confirm `/paper/automation/status` authority, provider, positions, and blockers.
4. Confirm report latency and no HTTP 500.
5. Observe a full regular session before claiming operational acceptance.
