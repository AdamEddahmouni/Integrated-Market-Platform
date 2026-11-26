# Session 12 — durable product demonstration

Authoritative scripts live in this folder on local branch
`closeout/product-demo-polish-20261125` (base `5c72d750`). Runtime state,
evidence and screenshots live in `E:\IMP\Closeout\stock-paper-20261125\
product-demo-final`. Nothing here touches the frozen operational worktree,
production services, positions, experiments, authority or risk policy.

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
remain off, the outbound network guard is installed, and the data served by
those routes comes from the controlled fixture above. The browser's mode chip
therefore shows the observational posture; the panel payloads carry their own
honest source labels.

## Start (preferred — detached launcher)

The four processes are started detached from the host shell, so they do not die
when a shell command times out:

```powershell
$APP = 'D:\IMP\w-product-demo\projects\integrated-market-platform'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$APP\tools\demo_session12\start_demo.ps1"
# stop only these demo ports:
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$APP\tools\demo_session12\stop_demo.ps1"
```

Logs are written to `E:\IMP\Closeout\stock-paper-20261125\product-demo-final\logs`.

## Start manually (four terminals, fallback)

```powershell
$APP = 'D:\IMP\w-product-demo\projects\integrated-market-platform'
$PY  = 'D:\IMP\IMP-PORTABLE-20261010-112922-939c2b57\projects\integrated-market-platform\.venv\Scripts\python.exe'
$NODE = 'C:\Program Files\nodejs\node.exe'

# 1. Current-projection backend (stock discovery, CVD, Level 2, order flow)
& $PY -B "$APP\tools\demo_session12\serve_demo_api.py" --mode replay --port 8791 --current-projection

# 2. Paper backend (portfolio, performance, autonomous status/history/report)
& $PY -B "$APP\tools\demo_session12\serve_demo_api.py" --mode paper --port 8792 --keep-state

# 3. Controlled Paper controller lifecycle (run once, then leave backend running)
& $PY -B "$APP\tools\demo_session12\run_autonomous_demo.py"

# 4. Two UIs with isolated Vite caches (never share a cacheDir)
$env:IMP_E2E_API_PORT='8791'; $env:IMP_E2E_UI_PORT='5181'
& $NODE "$APP\ui\node_modules\vite\bin\vite.js" --config "$APP\tools\demo_session12\vite.demo.config.ts"
# second terminal:
$env:IMP_E2E_API_PORT='8792'; $env:IMP_E2E_UI_PORT='5182'
& $NODE "$APP\ui\node_modules\vite\bin\vite.js" --config "$APP\tools\demo_session12\vite.demo.config.ts"
```

Order: run `run_autonomous_demo.py` **before** starting the Paper backend so the
serving process can resume the recorded policy cleanly.

URLs: `http://localhost:5181/screener`, `http://localhost:5182/`.

## Capture and reset

```powershell
& $PY -B "$APP\tools\demo_session12\capture_scenarios.py"   # HTTP evidence, both locations
```

Reset touches only this package's own state and caches:

```powershell
$root='E:\IMP\Closeout\stock-paper-20261125\product-demo-final'
Remove-Item -Recurse -Force "$root\state\*", "$root\vite-cache-*" -ErrorAction SilentlyContinue
```

## Scenario map

| Scenario | Evidence file | Route(s) |
|---|---|---|
| Market / stock discovery | `SCENARIO-01-market-discovery.json` | `/screener`, `/context`, `/provider/health` |
| Squeeze research | `SCENARIO-02-squeeze-research.json` | `/workspace/BIYA/squeeze`, `/workspace/NVDA/evidence`, `/research/analytics` |
| CVD / order flow / Level 2 | `SCENARIO-03-cvd-level2.json` | `/screener/cvd`, `/screener/order-flow`, `/screener/depth`, `/screener/order-flow-series` |
| Autonomous controller | `SCENARIO-04-autonomous-controller.json`, `AUTONOMOUS-DEMO-SESSION12.json` | `/paper/automation/status`, `/history`, `/report` |
| Portfolio / performance | `SCENARIO-05-portfolio-performance.json` | `/paper/portfolio`, `/paper/experiments/current`, `/paper/trades`, `/paper/order-history`, `/paper/equity-history`, `/paper/strategy-profitability` |
| Risk / authority | `SCENARIO-06-risk-and-authority.json` | `/auth/status`, `/paper/portfolio?view_mode=DEMO` |
| Fail-closed gate | `SCENARIO-07-gate-behavior.json` | `/screener/history` → 403 under current projection |

## Known limits

- `SCENARIO-07` is an expected refusal, not a failure.
- Replay historical rows remain BIYA-only; the eight US-equity discovery rows
  come from the controlled export fixture.
- Charts remain honest "unavailable" states because no OpenD provider is
  configured; CVD/L2/order-flow are derived from controlled ticks and book
  snapshots, not fabricated chart history.
