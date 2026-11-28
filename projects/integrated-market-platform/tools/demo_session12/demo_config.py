"""Paths, environment, identity and safeguards for the Session 12 demo.

Evidence classes used here are SOFTWARE_CONTROLLED / CONTROLLED_FIXTURE. They
exercise production services with controlled inputs; they are never market
truth, never broker/Live authority, and never touch the operational workstation.

Machine-specific values are *discovered* (or read from explicit IMP_DEMO_*
overrides) rather than hardcoded.  The network guard and the state reset are
fail-closed: if their precondition cannot be proved, startup/refusal wins over
convenience.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Discovery (no machine-specific literals in behaviour)
# ---------------------------------------------------------------------------

def discover_app_root() -> Path:
    override = _env("IMP_DEMO_APP_ROOT")
    if override:
        candidate = Path(override).expanduser()
        if not (candidate / "src").is_dir():
            raise DemoConfigError(f"IMP_DEMO_APP_ROOT does not look like an IMP application root: {candidate}")
        return candidate
    return Path(__file__).resolve().parents[2]        # projects/integrated-market-platform


LEGACY_PACKAGE_ROOT = Path(r"E:\IMP\Closeout\stock-paper-20261125\product-demo-final")
LEGACY_PORTABLE = Path(r"D:\IMP\IMP-PORTABLE-20261010-112922-939c2b57")
GUARD_REL = Path("destination-tests/20261022-ui-prs/smoke/network_guard.py")
OWNERSHIP_MARKER = ".imp-demo-owned"
MARKER_SCHEMA = "imp-demo-state-owner/1.0.0"


class DemoConfigError(RuntimeError):
    """Raised when a demo precondition cannot be established (fail closed)."""


def _env(*names: str) -> str | None:
    for name in names:
        value = os.environ.get(name)
        if value:
            return value
    return None


APP = discover_app_root()
PROJECTS = APP.parent                                 # collection root


def discover_portable_root() -> Path | None:
    override = _env("IMP_DEMO_PORTABLE_ROOT", "IMP_PORTABLE_ROOT")
    if override:
        return Path(override).expanduser()
    for parent in (APP, *APP.parents):
        candidate = parent / "runtime" / "python-3.11" / "python.exe"
        if candidate.is_file():
            return parent
    return LEGACY_PORTABLE if LEGACY_PORTABLE.is_dir() else None


def discover_package_root() -> Path:
    override = _env("IMP_DEMO_PACKAGE_ROOT")
    if override:
        return Path(override).expanduser()
    if LEGACY_PACKAGE_ROOT.is_dir():
        return LEGACY_PACKAGE_ROOT
    return APP.parent / ".demo-package"


def discover_guard(portable: Path | None = None) -> Path | None:
    override = _env("IMP_DEMO_GUARD_PATH")
    if override:
        return Path(override).expanduser()
    # A bundled guard travels with the demo tooling, so an independent machine
    # does not need the local portable workstation root. The portable-root
    # copy stays available for existing sessions and is only a fallback.
    bundled = Path(__file__).resolve().with_name("network_guard.py")
    if bundled.is_file():
        return bundled
    portable = portable or discover_portable_root()
    if portable is None:
        return None
    candidate = portable / GUARD_REL
    return candidate if candidate.is_file() else None


def discover_python(portable: Path | None = None) -> str:
    override = _env("IMP_DEMO_PYTHON")
    if override:
        return str(Path(override).expanduser())
    portable = portable or discover_portable_root()
    candidates: list[Path] = []
    if portable:
        candidates += [portable / "projects/integrated-market-platform/.venv/Scripts/python.exe",
                       portable / "runtime/python-3.11/python.exe"]
    candidates += [APP / ".venv/Scripts/python.exe", Path(sys.executable)]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return sys.executable


def discover_node() -> str:
    override = _env("IMP_DEMO_NODE")
    if override:
        return str(Path(override).expanduser())
    found = shutil.which("node")
    if found:
        return found
    for candidate in (Path(r"C:\Program Files\nodejs\node.exe"),
                      Path(r"C:\Program Files (x86)\nodejs\node.exe")):
        if candidate.is_file():
            return str(candidate)
    raise DemoConfigError("NODE_NOT_FOUND: set IMP_DEMO_NODE to the node.exe executable")


PORTABLE = discover_portable_root()
PACKAGE_ROOT = discover_package_root()
GUARD = discover_guard(PORTABLE)
PYTHON = discover_python(PORTABLE)
NODE = discover_node() if os.environ.get("IMP_DEMO_REQUIRE_NODE") == "1" else ""

STATE_ROOT = PACKAGE_ROOT / "state"
EVIDENCE_ROOT = PACKAGE_ROOT / "evidence"
SCREENSHOT_ROOT = PACKAGE_ROOT / "screenshots"
OWNERSHIP_ROOT = PACKAGE_ROOT / "ownership"
REPO_EVIDENCE = Path(_env("IMP_DEMO_EVIDENCE_DIR") or (APP / "docs" / "demo-assets" / "session12"))

REPLAY_PORT = int(_env("IMP_DEMO_REPLAY_PORT", "IMP_E2E_API_PORT") or 8791)
PAPER_PORT = int(_env("IMP_DEMO_PAPER_PORT") or 8792)
REPLAY_UI_PORT = int(_env("IMP_DEMO_REPLAY_UI_PORT") or 5181)
PAPER_UI_PORT = int(_env("IMP_DEMO_PAPER_UI_PORT") or 5182)
REPLAY_UI_ORIGIN = f"http://localhost:{REPLAY_UI_PORT}"
PAPER_UI_ORIGIN = f"http://localhost:{PAPER_UI_PORT}"

# Every gate stays off unless the demonstration explicitly needs it.
GATES_OFF = (
    "IMP_MOOMOO_LIVE", "IMP_IBKR_LIVE", "IMP_FINVIZ_LIVE", "IMP_NEWSAPI_LIVE", "IMP_FINNHUB_LIVE",
    "IMP_NEWS_RSS_LIVE", "IMP_EDGAR_LIVE", "IMP_CRYPTO_LIVE", "IMP_NEWS_COLLECTION_ENABLED",
    "IMP_MARKET_PERSISTENCE_ENABLED", "IMP_MARKET_SUPPLY_ENABLED", "IMP_PF01_SUPERVISION_ENABLED",
    "IMP_LIVE_EXECUTION", "IMP_BROKER_LIVE_EXECUTION", "IMP_BROKER_PAPER_EXECUTION",
    "IMP_MOOMOO_PAPER_EXECUTION", "IMP_LIVE_INTERNAL_SIMULATION", "IMP_SHADOW_RECORDING",
    "IMP_SCREENER_WARMUP", "IMP_CONTROLLED_REPLAY", "IMP_PAPER_AUTOMATION_ENABLED",
)


# ---------------------------------------------------------------------------
# Paths and safe state handling
# ---------------------------------------------------------------------------

def paths_for(mode: str, *, generation: str | None = None) -> dict[str, Path]:
    root = STATE_ROOT / mode
    if generation:
        root = root / "generations" / generation
    return {
        "root": root, "state": root / "state", "cache": root / "cache",
        "secrets": root / "secrets", "temp": root / "temp",
        "telemetry": root / "telemetry.jsonl", "network": root / "network.log",
    }


def _is_reparse(path: Path) -> bool:
    try:
        attrs = getattr(path.lstat(), "st_file_attributes", 0)
    except (OSError, AttributeError):
        return False
    return bool(attrs & 0x400) or bool(getattr(path, "is_junction", lambda: False)())


def _protected_roots() -> list[Path]:
    roots = [APP, PROJECTS]
    if PORTABLE:
        roots.append(PORTABLE)
    override = _env("IMP_DEMO_PROTECTED_ROOTS")
    if override:
        roots += [Path(item).expanduser() for item in override.split(os.pathsep) if item]
    unique: list[Path] = []
    for root in roots:
        resolved = root.resolve()
        if resolved not in unique:
            unique.append(resolved)
    return unique


def _validate_marker(root: Path) -> dict[str, Any]:
    marker = root / OWNERSHIP_MARKER
    if not marker.is_file():
        raise DemoConfigError(f"SAFE_RESET_REFUSED: no launcher ownership marker at {marker}")
    try:
        payload = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DemoConfigError(f"SAFE_RESET_REFUSED: unreadable ownership marker: {exc}") from exc
    if payload.get("schema") != MARKER_SCHEMA:
        raise DemoConfigError(f"SAFE_RESET_REFUSED: unsupported ownership marker schema at {marker}")
    if Path(payload.get("package_root", "")).resolve() != PACKAGE_ROOT.resolve():
        raise DemoConfigError("SAFE_RESET_REFUSED: ownership marker belongs to another package root")
    if Path(payload.get("app", "")).resolve() != APP.resolve():
        raise DemoConfigError("SAFE_RESET_REFUSED: ownership marker belongs to another source tree")
    return payload


def verify_reset_target(mode: str) -> Path:
    """Prove that *mode*'s state root is a dedicated, owned, non-redirected path."""
    raw = STATE_ROOT / mode
    root = raw.resolve()
    expected = (STATE_ROOT / mode).resolve()
    if root != expected or ".." in raw.parts:
        raise DemoConfigError(f"SAFE_RESET_REFUSED: non-canonical state path {raw}")
    if root == PACKAGE_ROOT.resolve() or root == STATE_ROOT.resolve():
        raise DemoConfigError("SAFE_RESET_REFUSED: refusing to reset a shared root")
    for candidate in (root, *root.parents):
        if candidate == PACKAGE_ROOT.parent:
            break
        if _is_reparse(candidate):
            raise DemoConfigError(f"SAFE_RESET_REFUSED: reparse point in path at {candidate}")
    for protected in _protected_roots():
        if root == protected or protected in root.parents or root in protected.parents:
            raise DemoConfigError(f"SAFE_RESET_REFUSED: state path overlaps protected root {protected}")
    _validate_marker(root)
    return root


def _active_owned_processes_using(root: Path) -> list[int]:
    """Never reset state while a launcher-owned process still points at it."""
    from process_owner import OwnershipManifest, verify  # local import: avoids a cycle at import time

    manifest = OwnershipManifest.load(OWNERSHIP_ROOT / "launch-manifest.json")
    active: list[int] = []
    for record in manifest.records:
        ok, _reason = verify(record, check_port=False)
        state_dir = Path(record.state_dir).resolve() if record.state_dir else None
        if ok and state_dir and (state_dir == root or root in state_dir.parents):
            active.append(record.pid)
    return active


def write_ownership_marker(root: Path, *, session: str) -> None:
    root.mkdir(parents=True, exist_ok=True)
    marker = root / OWNERSHIP_MARKER
    payload = {
        "schema": MARKER_SCHEMA,
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "package_root": str(PACKAGE_ROOT),
        "app": str(APP),
        "session": session,
        "note": "Dedicated isolated demo state. Never delete outside the demo launcher.",
    }
    marker.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _retire(root: Path, *, session: str) -> Path:
    """Prefer a non-destructive generation switch over recursive deletion."""
    active = _active_owned_processes_using(root)
    if active:
        raise DemoConfigError(
            f"SAFE_RESET_REFUSED: launcher-owned process(es) still using {root}: {active}"
        )
    stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime())
    retired = root.with_name(f"{root.name}.retired-{stamp}-{uuid.uuid4().hex[:8]}")
    if retired.exists():
        raise DemoConfigError(f"SAFE_RESET_REFUSED: retirement target already exists: {retired}")
    root.rename(retired)
    return retired


def prepare_paths(mode: str, *, fresh: bool = True, session: str | None = None) -> dict[str, Path]:
    paths = paths_for(mode)
    EVIDENCE_ROOT.mkdir(parents=True, exist_ok=True)
    SCREENSHOT_ROOT.mkdir(parents=True, exist_ok=True)
    REPO_EVIDENCE.mkdir(parents=True, exist_ok=True)
    if fresh and paths["root"].exists():
        verify_reset_target(mode)   # fail closed before any destructive action
        retired = _retire(paths["root"], session=session or "")
        with (EVIDENCE_ROOT / "state-reset.log").open("a", encoding="utf-8") as log:
            log.write(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} retired {retired}\n")
    write_ownership_marker(paths["root"], session=session or "manual")
    for key in ("state", "cache", "secrets", "temp"):
        paths[key].mkdir(parents=True, exist_ok=True)
    EVIDENCE_ROOT.mkdir(parents=True, exist_ok=True)
    SCREENSHOT_ROOT.mkdir(parents=True, exist_ok=True)
    REPO_EVIDENCE.mkdir(parents=True, exist_ok=True)
    return paths


# ---------------------------------------------------------------------------
# Environment + network isolation
# ---------------------------------------------------------------------------

def scrub_environment() -> None:
    for key in list(os.environ):
        if key.startswith(("IMP_", "FINVIZ_", "IBKR_", "MOOMOO_", "FUTU_", "ANTHROPIC_", "OPENAI_", "GEMINI_", "KRAKEN_")) \
                or any(token in key for token in ("API_KEY", "AUTH_TOKEN", "SECRET", "PASSWORD")) \
                or key in ("PYTHONPATH", "DATABASE_URL", "MONGODB_URI"):
            del os.environ[key]


def bootstrap(mode: str, *, fresh: bool = True, ui_origin: str | None = None,
              current_projection: bool = False, session: str | None = None) -> dict[str, Path]:
    """Scrub credentials, set gates and point the app at durable demo state.

    ``current_projection`` sets only the observational mode flag on this isolated
    backend so the current-market projection routes are reachable. No provider,
    Live-execution or broker gate is enabled, the network guard is installed, and
    every value served by those routes comes from a labelled controlled fixture.
    """
    paths = prepare_paths(mode, fresh=fresh, session=session)
    scrub_environment()
    os.environ.update({gate: "0" for gate in GATES_OFF})
    os.environ.update({
        "IMP_PERSIST_STATE": "1", "IMP_STATE_DIR": str(paths["state"]),
        "IMP_CACHE_DIR": str(paths["cache"]),
        "IMP_FINVIZ_SECRET_DIR": str(paths["secrets"]),
        "IMP_PROVIDER_ENV": str(paths["secrets"] / "absent-provider.env"),
        "IMP_TELEMETRY_PATH": str(paths["telemetry"]),
        "PF01_NETWORK_LOG": str(paths["network"]),
        "IMP_UI_ALLOWED_ORIGINS": ui_origin or (REPLAY_UI_ORIGIN if mode == "replay" else PAPER_UI_ORIGIN),
        "TEMP": str(paths["temp"]), "TMP": str(paths["temp"]),
        "PYTHONPATH": str(APP / "src"), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1",
    })
    if current_projection:
        os.environ["IMP_LIVE_OBSERVATIONAL"] = "1"
        # The observational flag only opens projection routes; this companion
        # marker lets the UI label the payloads as controlled, never live.
        os.environ["IMP_DEMO_CONTROLLED_PROJECTION"] = "1"
    if mode == "paper":
        os.environ.update({
            "IMP_PAPER_EXECUTION": "1", "IMP_LIVE_INTERNAL_SIMULATION": "1",
            "IMP_AUTH_ENFORCEMENT_MODE": "LOOPBACK_TRUST",
        })
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(APP), str(APP / "src")]
    return paths


def guard_fingerprint(guard: Path | None = None) -> str:
    guard = guard or discover_guard()
    if guard is None or not guard.is_file():
        raise DemoConfigError("NETWORK_GUARD_MISSING: required isolation guard file not found")
    return hashlib.sha256(guard.read_bytes()).hexdigest()


def install_network_guard(*, verify: bool = True) -> dict[str, Any]:
    """Fail closed: install the audit-hook guard and prove it denies egress.

    The guard is a no-op unless ``PF01_NETWORK_LOG`` is set, so a missing log
    path is treated as a missing guard rather than silently ignored.
    """
    import runpy

    guard = discover_guard()
    if guard is None or not guard.is_file():
        raise DemoConfigError(
            "NETWORK_GUARD_MISSING: isolated demo refuses to start without its network guard; "
            "set IMP_DEMO_GUARD_PATH to the verified guard file"
        )
    log_path = os.environ.get("PF01_NETWORK_LOG")
    if not log_path:
        raise DemoConfigError("NETWORK_GUARD_LOG_MISSING: PF01_NETWORK_LOG must be configured before startup")
    log = Path(log_path)
    log.parent.mkdir(parents=True, exist_ok=True)
    try:
        runpy.run_path(str(guard), run_name="product_demo_guard")
    except Exception as exc:  # corrupt or incompatible guard
        raise DemoConfigError(f"NETWORK_GUARD_INIT_FAILED: {exc}") from exc

    result: dict[str, Any] = {
        "guard": str(guard), "sha256": guard_fingerprint(guard),
        "log": str(log), "verified": False,
    }
    if verify:
        # TEST-NET-1 is unroutable; the guard must raise its distinctive refusal
        # synchronously.  Anything else means isolation is not proved.
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                probe.settimeout(2.0)
                probe.connect(("192.0.2.1", 9))
        except OSError as exc:
            if "SMOKE_NETWORK_DENIED" not in str(exc):
                raise DemoConfigError(
                    f"NETWORK_GUARD_UNVERIFIED: egress probe was blocked but not by this guard: {exc}"
                ) from exc
        else:
            raise DemoConfigError("NETWORK_GUARD_UNVERIFIED: external connection was not denied")
        result["verified"] = True
    return result


def verify_dependency_isolation() -> dict[str, Any]:
    """Accept only worktree-owned or product-owned immutable dependencies.

    A junction into the operational worktree is a shared mutable risk and is
    refused. A junction to a hash-manifested copy under this package's own
    ``deps/`` root is a separately owned arrangement and is accepted.
    """
    ui_modules = APP / "ui" / "node_modules"
    shared = _is_reparse(ui_modules)
    target = ui_modules.resolve() if shared else ui_modules
    deps_root = (PACKAGE_ROOT / "deps").resolve()
    product_owned = bool(target == deps_root or deps_root in target.parents)
    manifest = deps_root / "ui-node_modules.manifest.json"
    verified_copy = False
    if product_owned and manifest.is_file():
        try:
            payload = json.loads(manifest.read_text(encoding="utf-8"))
            verified_copy = (
                payload.get("schema") == "imp-demo-owned-deps/1.0.0"
                and Path(payload.get("destination", "")).resolve() == target.resolve()
                and payload.get("files", 0) > 0
            )
        except (OSError, ValueError):
            verified_copy = False
    return {
        "ui_node_modules": str(ui_modules),
        "shared_via_reparse_point": shared,
        "target": str(target),
        "product_owned": product_owned,
        "verified_copy": verified_copy,
        "acceptable": not shared or verified_copy,
    }


def verify_environment(*, require_node: bool = False) -> dict[str, Any]:
    """Collect prerequisite identities for the one-command launcher."""
    report: dict[str, Any] = {"app": str(APP), "package_root": str(PACKAGE_ROOT)}
    try:
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=APP, capture_output=True, text=True, timeout=20, check=True
        ).stdout.strip()
        report["source_head"] = head
    except (OSError, subprocess.SubprocessError) as exc:
        report["source_head"] = ""
        report["source_head_error"] = str(exc)
    report["portable_root"] = str(PORTABLE) if PORTABLE else ""
    report["python"] = PYTHON
    report["python_present"] = Path(PYTHON).is_file()
    guard = discover_guard()
    report["guard"] = str(guard) if guard else ""
    report["guard_present"] = bool(guard and guard.is_file())
    if guard and guard.is_file():
        report["guard_sha256"] = guard_fingerprint(guard)
    try:
        usage = shutil.disk_usage(PACKAGE_ROOT.anchor)
        report.update({
            "package_drive": PACKAGE_ROOT.anchor,
            "free_gb": round(usage.free / (1024 ** 3), 2),
            "storage_ok": usage.free > 512 * 1024 * 1024,
        })
    except OSError as exc:
        report["storage_ok"] = False
        report["storage_error"] = str(exc)
    report["dependencies"] = verify_dependency_isolation()
    fixture = PROJECTS / "short-squeeze-project"
    report["fixture"] = str(fixture)
    report["fixture_present"] = fixture.is_dir()
    if require_node:
        report["node"] = discover_node()
    return report


# ---------------------------------------------------------------------------
# Evidence helper
# ---------------------------------------------------------------------------

def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
