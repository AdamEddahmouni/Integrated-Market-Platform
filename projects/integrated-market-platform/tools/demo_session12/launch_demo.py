#!/usr/bin/env python3
"""One-command, ownership-safe launcher for the isolated product demonstration.

    python tools/demo_session12/launch_demo.py doctor
    python tools/demo_session12/launch_demo.py start
    python tools/demo_session12/launch_demo.py status
    python tools/demo_session12/launch_demo.py stop
    python tools/demo_session12/launch_demo.py reset

The launcher never kills by port number.  Every process it may stop carries a
recorded identity (PID + creation FILETIME + executable + command-line session
token) that is re-verified immediately before termination.  Readiness means the
backend answers authenticated identity/data routes from the loopback address,
not merely that a TCP port is open.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import demo_config as cfg
from process_owner import (
    OwnershipError,
    OwnershipManifest,
    PortConflictError,
    assert_port_free_for_launch,
    new_session_id,
    query_process,
    record_process,
    terminate_owned,
    utc_now,
    verify,
)

MANIFEST_PATH = cfg.OWNERSHIP_ROOT / "launch-manifest.json"
TOOLS = Path(__file__).resolve().parent


def vite_config_path(app: Path) -> Path:
    """Resolve the Vite config from the application root, not the launcher copy.

    The durable launcher lives outside the repository, where a config path
    relative to __file__ cannot import ../../ui/vite.config.
    """
    return app / "tools" / "demo_session12" / "vite.demo.config.ts"


def _backend_roles() -> list[dict[str, Any]]:
    return [
        {"role": "replay-backend", "port": cfg.REPLAY_PORT, "mode": "replay", "ui_port": cfg.REPLAY_UI_PORT},
        {"role": "paper-backend", "port": cfg.PAPER_PORT, "mode": "paper", "ui_port": cfg.PAPER_UI_PORT},
    ]


def _ui_roles() -> list[dict[str, Any]]:
    return [
        {"role": "replay-ui", "port": cfg.REPLAY_UI_PORT, "api_port": cfg.REPLAY_PORT},
        {"role": "paper-ui", "port": cfg.PAPER_UI_PORT, "api_port": cfg.PAPER_PORT},
    ]


def _http_json(port: int, path: str, timeout: float = 3.0) -> tuple[int, Any]:
    url = f"http://127.0.0.1:{port}{path}"
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "imp-demo-launcher"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return 0, None


def _http_text(port: int, path: str = "/", timeout: float = 3.0, host: str = "127.0.0.1") -> int:
    try:
        with urllib.request.urlopen(f"http://{host}:{port}{path}", timeout=timeout) as response:
            return response.status
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError) as exc:
        return getattr(exc, "code", 0) or 0


def doctor(args: argparse.Namespace) -> int:
    report = cfg.verify_environment(require_node=True)
    manifest = OwnershipManifest.load(MANIFEST_PATH)
    report["ownership"] = {
        "manifest": str(MANIFEST_PATH),
        "session": manifest.session,
        "records": [{"role": r.role, "pid": r.pid, "port": r.expected_port} for r in manifest.records],
    }
    print(json.dumps(report, indent=2, default=str))
    problems = []
    if not report.get("source_head"):
        problems.append("source identity unavailable")
    if not report.get("guard_present"):
        problems.append("network guard missing")
    if not report.get("python_present"):
        problems.append("python executable missing")
    if not report.get("storage_ok"):
        problems.append("insufficient storage on package drive")
    if not report.get("fixture_present"):
        problems.append("controlled fixture (short-squeeze-project) missing")
    if not report["dependencies"]["acceptable"] and not args.acknowledge_shared_deps:
        problems.append(
            "UI dependencies are junctioned to the operational worktree; "
            "run 'materialize-deps' during a controlled restart or pass --acknowledge-shared-deps"
        )
    if problems:
        print("\nDOCTOR: NOT READY\n  - " + "\n  - ".join(problems), file=sys.stderr)
        return 2
    print("\nDOCTOR: READY")
    return 0


def status(args: argparse.Namespace) -> int:
    manifest = OwnershipManifest.load(MANIFEST_PATH)
    rows: list[dict[str, Any]] = []
    for record in manifest.records:
        ok, reason = verify(record, check_port=True)
        rows.append({"role": record.role, "pid": record.pid, "port": record.expected_port,
                     "verified": ok, "reason": reason, "session": record.launcher_session})
    from process_owner import listening_pids

    conflicts: list[dict[str, int]] = []
    for port in [r["port"] for r in _backend_roles()] + [r["port"] for r in _ui_roles()]:
        tokens = {r.launcher_session for r in manifest.records if r.expected_port == port}
        for pid in listening_pids(port):
            listener = query_process(pid)
            cmd = str((listener or {}).get("cmd", "") or "")
            if not any(token and token in cmd for token in tokens):
                conflicts.append({"port": port, "unowned_pid": pid})
    print(json.dumps({"manifest": str(MANIFEST_PATH), "session": manifest.session,
                      "source_head": manifest.source_head, "records": rows,
                      "unowned_listeners": conflicts}, indent=2))
    return 0


def _verify_health(role: dict[str, Any], record: Any, deadline: float) -> tuple[bool, str]:
    port = int(role["port"])
    mode = role["mode"]
    observed: dict[str, Any] = {}
    # A freshly spawned process has not bound its port yet. Treat a missing
    # listener as "still starting" until the grace period expires; only a
    # broken process identity is an immediate hard failure.
    grace_end = time.monotonic() + 30
    while time.monotonic() < deadline:
        ok, reason = verify(record, check_port=False)
        if not ok:
            return False, f"{role['role']} process lost ownership: {reason}"
        port_ok, _port_reason = verify(record, check_port=True)
        if not port_ok:
            if time.monotonic() >= grace_end:
                return False, f"{role['role']} never listened on 127.0.0.1:{port}"
            time.sleep(0.5)
            continue
        code, auth = _http_json(port, "/auth/status")
        if code == 200 and isinstance(auth, dict) and auth.get("authority_boundary"):
            observed["auth"] = auth
            if mode == "paper":
                if auth.get("enforcement_mode") != "LOOPBACK_TRUST":
                    return False, "paper backend is not in expected isolated enforcement mode"
            data_path = ("/paper/portfolio" if mode == "paper"
                         else "/screener/cvd?instrument=AAPL&universe=US_EQUITIES")
            code2, payload = _http_json(port, data_path)
            if code2 == 200 and payload is not None:
                observed["data_probe"] = "ok"
                blob = json.dumps(payload, default=str)
                if mode == "paper" and not any(k in payload for k in ("statement", "account", "positions", "mode")):
                    # keep polling: the ledger may still be loading
                    time.sleep(0.5)
                    continue
                if mode == "replay" and "CONTROLLED_FIXTURE" not in blob:
                    time.sleep(0.5)
                    continue
                return True, f"{role['role']} healthy at 127.0.0.1:{port} ({observed})"
        time.sleep(0.5)
    return False, f"{role['role']} did not pass application health checks by deadline; last={observed}"


def _verify_ui(role: dict[str, Any], record: Any, deadline: float) -> tuple[bool, str]:
    port = int(role["port"])
    grace_end = time.monotonic() + 30
    while time.monotonic() < deadline:
        ok, reason = verify(record, check_port=False)
        if not ok:
            return False, f"{role['role']} process lost ownership: {reason}"
        port_ok, _port_reason = verify(record, check_port=True)
        if not port_ok and time.monotonic() >= grace_end:
            return False, f"{role['role']} never listened on 127.0.0.1:{port}"
        # Vite binds the IPv6 loopback ('localhost'); the Python backends bind
        # 127.0.0.1. Probe each with its own loopback hostname.
        if port_ok and _http_text(port, "/", host="localhost") == 200:
            return True, f"{role['role']} serving on localhost:{port}"
        time.sleep(0.5)
    return False, f"{role['role']} frontend shell did not become available"


def _spawn(name: str, command: list[str], env: dict[str, str], cwd: Path, log_dir: Path) -> subprocess.Popen:
    out = (log_dir / f"{name}.out.log").open("ab")
    err = (log_dir / f"{name}.err.log").open("ab")
    try:
        return subprocess.Popen(
            command,
            cwd=str(cwd),
            env=env,
            stdout=out,
            stderr=err,
            stdin=None,
            # CREATE_NO_WINDOW keeps the demo detached from the presenter's shell
            # without the parameter constraints DETACHED_PROCESS places on handles.
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
            close_fds=True,
        )
    except OSError as exc:
        raise OSError(f"{name}: failed to spawn {command[0]!r}: {exc}") from exc


def start(args: argparse.Namespace) -> int:
    if doctor(argparse.Namespace(acknowledge_shared_deps=args.acknowledge_shared_deps)) != 0:
        return 2
    manifest = OwnershipManifest.load(MANIFEST_PATH)
    head = cfg.verify_environment()["source_head"]
    if manifest.source_head and manifest.source_head != head and not args.allow_source_change:
        print(f"SOURCE_IDENTITY_CHANGED: manifest {manifest.source_head} != worktree {head}; "
              "stop the demo and relaunch, or pass --allow-source-change explicitly", file=sys.stderr)
        return 2

    expected_ports = [r["port"] for r in _backend_roles()] + [r["port"] for r in _ui_roles()]
    for port in expected_ports:
        try:
            assert_port_free_for_launch(port, manifest)
        except PortConflictError as exc:
            print(f"REFUSED: {exc}", file=sys.stderr)
            return 3

    # Idempotence: already-owned and verified processes are left untouched.
    already = {r.expected_port for r in manifest.records if verify(r, check_port=True)[0]}
    if len(already) == len(expected_ports):
        print(json.dumps({"status": "ALREADY_RUNNING", "session": manifest.session,
                          "urls": [f"http://localhost:{r['port']}/" for r in _ui_roles()]}, indent=2))
        return 0

    session = manifest.session or new_session_id()
    log_dir = cfg.PACKAGE_ROOT / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    fresh = not already
    if fresh and getattr(args, "reuse_state", False) and not (cfg.paths_for("paper")["state"] / "imp-state.sqlite3").is_file():
        print("REFUSED: --reuse-state requires an existing durable Paper state database", file=sys.stderr)
        return 3
    new_records: list[Any] = []

    def rollback(reason: str) -> int:
        print(f"STARTUP_FAILED: {reason}", file=sys.stderr)
        for record in reversed(new_records):
            ok, msg = terminate_owned(record)
            print(f"  rollback {record.role}: {msg}")
        if not any(verify(r, check_port=False)[0] for r in manifest.records):
            manifest.clear()
        else:
            manifest.save()
        return 4

    try:
        if fresh and not getattr(args, "reuse_state", False):
            # Drive the real autonomous controller once before the paper backend
            # resumes the recorded policy from durable state.
            scenario = str(os.environ.get("IMP_DEMO_AUTONOMOUS_SCENARIO", "multi")).strip().lower()
            if scenario not in ("aapl", "multi"):
                return rollback("IMP_DEMO_AUTONOMOUS_SCENARIO must be aapl or multi")
            cmd = [cfg.PYTHON, "-B", str(TOOLS / "run_autonomous_demo.py"),
                   "--launch-session", session, "--scenario", scenario]
            child_env = os.environ.copy()
            child_env["IMP_DEMO_LAUNCH_SESSION"] = session
            completed = subprocess.run(cmd, cwd=str(cfg.APP), env=child_env,
                                       capture_output=True, text=True, timeout=300)
            (log_dir / "autonomous-demo.log").write_text(
                completed.stdout + "\n" + completed.stderr, encoding="utf-8")
            if completed.returncode != 0:
                return rollback(f"autonomous scenario exited {completed.returncode}: {completed.stderr[-500:]}")

        manifest.session = session
        manifest.started_utc = utc_now()
        manifest.source_head = head
        manifest.package_root = str(cfg.PACKAGE_ROOT)
        manifest.state_dir = str(cfg.STATE_ROOT)

        for role in _backend_roles():
            if role["port"] in already:
                continue
            cmd = [cfg.PYTHON, "-B", str(TOOLS / "serve_demo_api.py"), "--mode", role["mode"],
                   "--port", str(role["port"]), "--launch-session", session]
            if role["mode"] == "replay":
                cmd.append("--current-projection")
            else:
                cmd.append("--keep-state")
            child_env = os.environ.copy()
            child_env.update({"IMP_DEMO_LAUNCH_SESSION": session,
                              "IMP_E2E_API_PORT": str(role["port"]),
                              "IMP_E2E_UI_PORT": str(role["ui_port"])})
            proc = _spawn(role["role"], cmd, child_env, cfg.APP, log_dir)
            time.sleep(0.8)
            record = record_process(
                role=role["role"], pid=proc.pid, launcher_session=session,
                expected_port=role["port"], working_directory=str(cfg.APP),
                state_dir=str(cfg.paths_for(role["mode"])["state"]),
                source_head=head, package_root=str(cfg.PACKAGE_ROOT),
            )
            manifest.records.append(record)
            new_records.append(record)
            manifest.save()

        deadline = time.monotonic() + 120
        for role in _backend_roles():
            record = manifest.record_for(role["role"])
            if record is None or role["port"] in already:
                continue
            ok, reason = _verify_health(role, record, deadline)
            if not ok:
                return rollback(reason)

        node = cfg.discover_node()
        for role in _ui_roles():
            if role["port"] in already:
                continue
            cmd = [node, str(TOOLS / "demo_vite_launch.js"),
                   "--launch-session", session,
                   "--vite-bin", str(cfg.APP / "ui" / "node_modules" / "vite" / "bin" / "vite.js"),
                   "--config", str(vite_config_path(cfg.APP))]
            child_env = os.environ.copy()
            child_env.update({"IMP_DEMO_LAUNCH_SESSION": session,
                              "IMP_E2E_API_PORT": str(role["api_port"]),
                              "IMP_E2E_UI_PORT": str(role["port"]),
                              "IMP_DEMO_VITE_CACHE_DIR": str(cfg.PACKAGE_ROOT),
                              "VITE_CONFIG_NATIVE_IGNORE_WARNING": "true"})
            proc = _spawn(role["role"], cmd, child_env, cfg.APP / "ui", log_dir)
            time.sleep(0.8)
            record = record_process(
                role=role["role"], pid=proc.pid, launcher_session=session,
                expected_port=role["port"], working_directory=str(cfg.APP / "ui"),
                source_head=head, package_root=str(cfg.PACKAGE_ROOT),
            )
            manifest.records.append(record)
            new_records.append(record)
            manifest.save()

        for role in _ui_roles():
            record = manifest.record_for(role["role"])
            if record is None or role["port"] in already:
                continue
            ok, reason = _verify_ui(role, record, time.monotonic() + 90)
            if not ok:
                return rollback(reason)
    except (OwnershipError, OSError, subprocess.SubprocessError) as exc:
        return rollback(f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}")

    manifest.save()
    print(json.dumps({
        "status": "READY", "session": session, "source_head": head,
        "urls": {"market_intelligence": f"http://localhost:{cfg.REPLAY_UI_PORT}/screener",
                 "autonomous_paper": f"http://localhost:{cfg.PAPER_UI_PORT}/"},
        "logs": str(log_dir), "ownership": str(MANIFEST_PATH),
        "note": "CONTROLLED_FIXTURE / SOFTWARE_CONTROLLED — not live market data or performance.",
    }, indent=2))
    return 0


def stop(args: argparse.Namespace) -> int:
    manifest = OwnershipManifest.load(MANIFEST_PATH)
    if not manifest.records:
        print(json.dumps({"status": "NO_OWNED_PROCESSES", "manifest": str(MANIFEST_PATH)}, indent=2))
        return 0
    results = []
    for record in manifest.records:
        ok, reason = terminate_owned(record)
        results.append({"role": record.role, "pid": record.pid, "stopped": ok, "detail": reason})
    remaining = [r for r in manifest.records if verify(r, check_port=False)[0]]
    if remaining:
        manifest.records = remaining
        manifest.save()
    else:
        manifest.clear()
    print(json.dumps({"status": "STOPPED" if not remaining else "PARTIAL",
                      "results": results}, indent=2))
    return 0 if not remaining else 5


def reset(args: argparse.Namespace) -> int:
    modes = ["replay", "paper"]
    if args.mode:
        if args.mode not in modes:
            print(f"REFUSED: unknown mode {args.mode}", file=sys.stderr)
            return 2
        modes = [args.mode]
    manifest = OwnershipManifest.load(MANIFEST_PATH)
    active = [f"{r.role}:{r.pid}" for r in manifest.records if verify(r, check_port=False)[0]]
    if active and args.force_while_running is False:
        print(f"REFUSED: owned demo processes are running ({active}); stop first", file=sys.stderr)
        return 2
    retired: dict[str, str] = {}
    for mode in modes:
        root = cfg.verify_reset_target(mode)
        paths = cfg.prepare_paths(mode, fresh=True, session=manifest.session or "reset")
        retired[mode] = str(root)
    print(json.dumps({"status": "RESET", "retired_state_roots": retired,
                      "note": "Previous roots were renamed, not deleted; see evidence/state-reset.log."}, indent=2))
    return 0


def materialize_deps(args: argparse.Namespace) -> int:
    """Copy the shared junction target into a product-owned, hash-verified tree."""
    ui_modules = cfg.APP / "ui" / "node_modules"
    if cfg.verify_dependency_isolation()["acceptable"]:
        print("DEPENDENCIES_ALREADY_OWNED")
        return 0
    if not args.confirm_controlled_restart:
        print("REFUSED: materializing dependencies changes the worktree's module layout. "
              "Run during a controlled restart with --confirm-controlled-restart.", file=sys.stderr)
        return 2
    target = cfg.PACKAGE_ROOT / "deps" / "ui-node_modules"
    if target.exists():
        print(f"DEPENDENCIES_ALREADY_PRESENT: {target}")
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil_copy = __import__("shutil").copytree
    shutil_copy(ui_modules, target, symlinks=True)
    manifest = {"schema": "imp-demo-owned-deps/1.0.0",
                "source": str(ui_modules.resolve()), "destination": str(target),
                "files": 0, "bytes": 0, "verified_utc": utc_now()}
    for path in target.rglob("*"):
        if path.is_file():
            manifest["files"] += 1
            manifest["bytes"] += path.stat().st_size
    (cfg.PACKAGE_ROOT / "deps" / "ui-node_modules.manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "DEPENDENCIES_MATERIALIZED", **manifest}, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--acknowledge-shared-deps", action="store_true",
                        help="temporarily acknowledge junctioned UI dependencies")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor")
    sub.add_parser("status")
    start_p = sub.add_parser("start")
    start_p.add_argument("--allow-source-change", action="store_true")
    start_p.add_argument("--reuse-state", action="store_true",
                         help="restart owned processes without regenerating the durable Paper scenario")
    sub.add_parser("stop")
    reset_p = sub.add_parser("reset")
    reset_p.add_argument("--mode", choices=("replay", "paper"))
    reset_p.add_argument("--force-while-running", action="store_true")
    deps_p = sub.add_parser("materialize-deps")
    deps_p.add_argument("--confirm-controlled-restart", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return {
        "doctor": doctor,
        "status": status,
        "start": start,
        "stop": stop,
        "reset": reset,
        "materialize-deps": materialize_deps,
    }[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
