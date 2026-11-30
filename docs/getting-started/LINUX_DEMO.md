# Run the controlled demo on Linux

Use **CPython 3.11**, **Node.js 24** with npm, Git, and Bash. Run these commands from the repository root. The demo uses clean, isolated state and bundled fixtures. It requires neither broker credentials nor a third-party database.

```bash
cd projects/integrated-market-platform
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements-academic.txt
(cd ui && npm ci)
.venv/bin/python tools/controlled_replay/make_biya_replay_standin.py --check
.venv/bin/python examples/ist495/run_all.py
```

All eight examples should report `OK`. To run the demo, use the Linux sequence below in a dedicated Bash process from the same directory. Keep its terminal open. This is the manual startup path for the Windows-oriented demo tooling. It seeds the Paper ledger before the two backends and Vite servers start.

```bash
bash <<'IMP_DEMO'
set -euo pipefail

app="$PWD"
tools="$app/tools/demo_session12"
export IMP_DEMO_PACKAGE_ROOT="$(mktemp -d)"
export IMP_DEMO_VITE_CACHE_DIR="$IMP_DEMO_PACKAGE_ROOT"
export IMP_DEMO_LAUNCH_SESSION="${IMP_DEMO_PACKAGE_ROOT##*/}"
export IMP_DEMO_REPLAY_PORT=8791 IMP_DEMO_PAPER_PORT=8792
export IMP_DEMO_REPLAY_UI_PORT=5181 IMP_DEMO_PAPER_UI_PORT=5182

.venv/bin/python - <<'PY'
import socket

for host, ports in (("127.0.0.1", (8791, 8792, 5181, 5182)), ("::1", (5181, 5182))):
    for port in ports:
        try:
            listener = socket.create_connection((host, port), timeout=0.5)
        except ConnectionRefusedError:
            continue
        with listener:
            raise SystemExit(f"Port {port} already has a listener on {host}.")
PY

printf 'Demo logs and state: %s\n' "$IMP_DEMO_PACKAGE_ROOT"
.venv/bin/python -B "$tools/launch_demo.py" doctor
.venv/bin/python -B "$tools/run_autonomous_demo.py" --scenario multi \
  --launch-session "$IMP_DEMO_LAUNCH_SESSION" >"$IMP_DEMO_PACKAGE_ROOT/scenario.log" 2>&1 ||
  { tail -n 40 "$IMP_DEMO_PACKAGE_ROOT/scenario.log" >&2; exit 1; }

trap 'kill %1 %2 %3 %4 2>/dev/null || true; wait' EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

.venv/bin/python -B "$tools/serve_demo_api.py" --mode replay --port 8791 \
  --current-projection --launch-session "$IMP_DEMO_LAUNCH_SESSION" >"$IMP_DEMO_PACKAGE_ROOT/replay-api.log" 2>&1 &
.venv/bin/python -B "$tools/serve_demo_api.py" --mode paper --port 8792 \
  --keep-state --launch-session "$IMP_DEMO_LAUNCH_SESSION" >"$IMP_DEMO_PACKAGE_ROOT/paper-api.log" 2>&1 &

cd ui
IMP_E2E_API_PORT=8791 IMP_E2E_UI_PORT=5181 node "$tools/demo_vite_launch.js" \
  --launch-session "$IMP_DEMO_LAUNCH_SESSION" --vite-bin "$PWD/node_modules/vite/bin/vite.js" \
  --config "$tools/vite.demo.config.ts" >"$IMP_DEMO_PACKAGE_ROOT/replay-ui.log" 2>&1 &
IMP_E2E_API_PORT=8792 IMP_E2E_UI_PORT=5182 node "$tools/demo_vite_launch.js" \
  --launch-session "$IMP_DEMO_LAUNCH_SESSION" --vite-bin "$PWD/node_modules/vite/bin/vite.js" \
  --config "$tools/vite.demo.config.ts" >"$IMP_DEMO_PACKAGE_ROOT/paper-ui.log" 2>&1 &

printf 'Demo launcher PID: %s\n' "$BASHPID"
service_status=0
wait -n || service_status=$?
printf 'A demo service exited (status %s). See logs in %s.\n' "$service_status" "$IMP_DEMO_PACKAGE_ROOT" >&2
exit 1
IMP_DEMO
```

Open the Screener at `http://localhost:5181/screener`, or Paper Command and Portfolio at
`http://localhost:5182/command` and `http://localhost:5182/portfolio`.
If a browser opens before the backends are ready, check that both API logs show the verified network guard and that the following probes return JSON. The first returns controlled-fixture CVD and the second returns the Paper account and valuation. The freshly seeded demo records six simulated fills and $8.00 in realized P&L.

```bash
curl --noproxy '*' --fail 'http://localhost:5181/screener/cvd?instrument=AAPL&universe=US_EQUITIES'
curl --noproxy '*' --fail 'http://localhost:5182/paper/portfolio'
```

To stop the demo, send `TERM` to the PID printed by the still-running dedicated Bash launcher from a second terminal, for example `kill -TERM <launcher-pid>`. Its exit trap stops its four jobs. Each run creates a fresh scenario and prints the location of its state and logs.

See [revision-specific validation](../public/VALIDATION.md) for tested scope.
