# Session 12–16 — durable product demonstration

Authoritative scripts live in this folder on local branch
`closeout/product-demo-polish-20261125` (base `5c72d750`). Runtime state,
evidence and screenshots live under `IMP_DEMO_PACKAGE_ROOT` (discovered; default
`E:\IMP\Closeout\stock-paper-20261125\product-demo-final`). Nothing here touches
the frozen operational worktree, production services, positions, experiments,
authority or risk policy.

## Evidence classes

- `CONTROLLED_FIXTURE` — production Screener/ScreenerSpecialist services fed a
  fixed US-equity export and deterministic ticks/book snapshots in an in-process
  runtime. Provider/entitlement are labelled `CONTROLLED_FIXTURE` / `UNVERIFIED`.
- `SOFTWARE_CONTROLLED_FIXTURE_AUTONOMOUS_PAPER` — production Paper controller,
  Action Decision gate, risk engine, preview/submit, simulator, ledger and
  SQLite persistence with AUTO-01 controlled clock/feed/provider/model fixtures.
- No payload here is market truth, a broker order, or evidence of profitability.

The isolated replay backend sets `IMP_LIVE_OBSERVATIONAL=1` **only** so the
current-market projection routes are reachable. All provider/Live/broker gates
remain off, the outbound network guard is installed and *verified* (it must
deny a TEST-NET-1 probe), and the data served by those routes comes from the
controlled fixture. The browser's mode chip therefore shows the observational
posture; the panel payloads carry their own honest source labels.

## One-command launcher (preferred)

`launch_demo.py` is the single entry point. It discovers paths, checks source
identity, proves the network guard works, verifies fixture and storage
prerequisites, prepares state, starts **only** its own processes, waits for
real backend health and frontend availability, then prints the URLs.

```powershell
$env:IMP_DEMO_PYTHON = '...\python.exe'          # optional; discovered if absent
python tools/demo_session12/launch_demo.py doctor
python tools/demo_session12/launch_demo.py start   # fresh multi-trade scenario
python tools/demo_session12/launch_demo.py start --reuse-state  # restart without regenerating state
python tools/demo_session12/launch_demo.py status
python tools/demo_session12/launch_demo.py stop
python tools/demo_session12/launch_demo.py reset
```

The thin `start_demo.ps1` / `stop_demo.ps1` wrappers call the same orchestrator.

### Safety properties

- **No port-based killing.** A listener is only treated as ours when its
  command line contains the launcher's unique session token *and* the recorded
  identity (PID + creation FILETIME + executable + command line) re-verifies.
  PID reuse, stale records, already-stopped processes and unrelated listeners
  are refused/reported, never terminated.
- **Fail-closed network isolation.** A missing, corrupt or ineffective guard
  blocks startup. Both Python backends install the guard in-process; no
  provider/Live/broker gate is enabled. The guard is installed by both backend
  processes, and the launcher verifies denial before declaring readiness.
- **Non-destructive reset.** State roots carry an ownership marker. Reset
  verifies a canonical dedicated path, rejects junctions/reparse points and
  overlaps with protected roots, refuses while an owned process is using the
  state, and *renames* the old generation to `.retired-<timestamp>-<id>` rather
  than recursively deleting it.
- **Readiness is application-level.** An open port or frontend 200 alone is
  not enough: the launcher checks `/auth/status`, the mode-specific data route
  (`/paper/portfolio` or `/screener` with `CONTROLLED_FIXTURE` labels), and the
  frontend shell before reporting `READY`. Failed startup rolls back only
  processes it started and returns a nonzero code with a readable explanation.

### Configuration overrides (no machine-specific literals required)

| Variable | Purpose |
|---|---|
| `IMP_DEMO_PACKAGE_ROOT` | Durable package root (state, evidence, logs, ownership) |
| `IMP_DEMO_PYTHON` / `IMP_DEMO_NODE` | Explicit interpreter executables |
| `IMP_DEMO_GUARD_PATH` | Verified network guard file |
| `IMP_DEMO_PROTECTED_ROOTS` | `;`-separated paths reset must never target |
| `IMP_DEMO_AUTONOMOUS_SCENARIO` | `multi` (default) records AAPL win, NVDA loss, MSFT flat and an AMD stale-quote refusal; `aapl` preserves the original single-episode scenario |
| `IMP_DEMO_REPLAY_PORT` / `IMP_DEMO_PAPER_PORT` | Backend ports for conflict-free alternative launch |
| `IMP_DEMO_REPLAY_UI_PORT` / `IMP_DEMO_PAPER_UI_PORT` | Frontend ports |

### Execution policy

Invoking a `.ps1` wrapper may need a process-scoped override, e.g.
`powershell.exe -NoProfile -ExecutionPolicy Bypass -File start_demo.ps1`.
That flag applies only to that single process; it never changes machine or
user policy. The direct `python ... launch_demo.py` form needs no policy change.

## Manual fallback (four terminals)

```powershell
$APP = 'D:\IMP\w-product-demo\projects\integrated-market-platform'
$PY  = (discover via demo_config.discover_python)
$NODE = (discover via demo_config.discover_node)

& $PY -B "$APP\tools\demo_session12\serve_demo_api.py" --mode replay --port 8791 --current-projection
& $PY -B "$APP\tools\demo_session12\serve_demo_api.py" --mode paper  --port 8792 --keep-state
& $PY -B "$APP\tools\demo_session12\run_autonomous_demo.py" --scenario multi
$env:IMP_E2E_API_PORT='8791'; $env:IMP_E2E_UI_PORT='5181'
& $NODE "$APP\tools\demo_session12\demo_vite_launch.js" --launch-session manual --vite-bin "$APP\ui\node_modules\vite\bin\vite.js" --config "$APP\tools\demo_session12\vite.demo.config.ts"
# second UI: API 8792 / UI 5182
```

Run `run_autonomous_demo.py` **before** starting the Paper backend so the
serving process can resume the recorded policy cleanly.

URLs: `http://localhost:5181/screener`, `http://localhost:5182/command`.

## Capture and reset

```powershell
& $PY -B "$APP\tools\demo_session12\capture_scenarios.py"
python tools/demo_session12/launch_demo.py reset        # renames state generations
```

## Scenario map

| Scenario | Evidence file | Route(s) |
|---|---|---|
| Market / stock discovery | `SCENARIO-01-market-discovery.json` | `/screener`, `/context`, `/provider/health` |
| Squeeze research | `SCENARIO-02-squeeze-research.json` | `/workspace/BIYA/squeeze`, `/workspace/NVDA/evidence`, `/research/analytics` |
| CVD / order flow / Level 2 | `SCENARIO-03-cvd-level2.json` | `/screener/cvd`, `/screener/order-flow`, `/screener/depth`, `/screener/order-flow-series` |
| Autonomous controller | `SCENARIO-04-autonomous-controller.json`, `AUTONOMOUS-DEMO-SESSION16-multi.json` | `/paper/automation/status`, `/history`, `/report` |
| Portfolio / performance | `SCENARIO-05-portfolio-performance.json` | `/paper/portfolio`, `/paper/experiments/current`, `/paper/trades`, `/paper/order-history`, `/paper/equity-history`, `/paper/strategy-profitability` |
| Risk / authority | `SCENARIO-06-risk-and-authority.json`, `RISK-REFUSAL-SESSION16.json` | `/auth/status`, `/paper/portfolio?view_mode=DEMO` |
| Fail-closed gate | `SCENARIO-07-gate-behavior.json` | `/screener/history` → 403 under current projection |

## Known limits

- `SCENARIO-07` is an expected refusal, not a failure.
- Replay historical rows remain BIYA-only; the eight US-equity discovery rows
  come from the controlled export fixture.
- The controlled chart path supplies 120 labelled OHLC/volume bars for the eight
  fixture symbols. Extended bars use a continuous synthetic clock; RTH bars use
  completed NYSE regular-session intervals. Unknown symbols return an explicit
  unavailable state. CVD/L2/order-flow are derived from controlled ticks and book
  snapshots, not live provider observations.
- Responsive captures and keyboard checks are maintained in the Session 16 E:
  closeout package. They certify the tested viewport set, not every browser or
  device.
- `ui/node_modules` now resolves to a product-owned, hash-manifested copy under
  the package's `deps/` root. The operational worktree's dependencies were not
  modified. `doctor` refuses any junction into the operational worktree and no
  longer requires `--acknowledge-shared-deps` for the owned arrangement.
