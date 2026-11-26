"""Shared paths, environment and URLs for the Session 12 product demonstration.

Evidence classes used here are SOFTWARE_CONTROLLED / CONTROLLED_FIXTURE. They
exercise production services with controlled inputs; they are never market
truth, never broker/Live authority, and never touch the operational workstation.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[2]            # projects/integrated-market-platform
PROJECTS = APP.parent                                 # collection root (contains short-squeeze-project)
PORTABLE = Path(r"D:\IMP\IMP-PORTABLE-20261010-112922-939c2b57")
GUARD = PORTABLE / "destination-tests/20261022-ui-prs/smoke/network_guard.py"
PACKAGE_ROOT = Path(r"E:\IMP\Closeout\stock-paper-20261125\product-demo-final")
STATE_ROOT = PACKAGE_ROOT / "state"
EVIDENCE_ROOT = PACKAGE_ROOT / "evidence"
SCREENSHOT_ROOT = PACKAGE_ROOT / "screenshots"
REPO_EVIDENCE = APP / "docs" / "demo-assets" / "session12"

REPLAY_PORT = "8791"
PAPER_PORT = "8792"
REPLAY_UI_ORIGIN = "http://localhost:5181"
PAPER_UI_ORIGIN = "http://localhost:5182"

# Every gate stays off unless the demonstration explicitly needs it.
GATES_OFF = (
    "IMP_MOOMOO_LIVE", "IMP_IBKR_LIVE", "IMP_FINVIZ_LIVE", "IMP_NEWSAPI_LIVE", "IMP_FINNHUB_LIVE",
    "IMP_NEWS_RSS_LIVE", "IMP_EDGAR_LIVE", "IMP_CRYPTO_LIVE", "IMP_NEWS_COLLECTION_ENABLED",
    "IMP_MARKET_PERSISTENCE_ENABLED", "IMP_MARKET_SUPPLY_ENABLED", "IMP_PF01_SUPERVISION_ENABLED",
    "IMP_LIVE_EXECUTION", "IMP_BROKER_LIVE_EXECUTION", "IMP_BROKER_PAPER_EXECUTION",
    "IMP_MOOMOO_PAPER_EXECUTION", "IMP_LIVE_INTERNAL_SIMULATION", "IMP_SHADOW_RECORDING",
    "IMP_SCREENER_WARMUP", "IMP_CONTROLLED_REPLAY", "IMP_PAPER_AUTOMATION_ENABLED",
)


def paths_for(mode: str) -> dict[str, Path]:
    root = STATE_ROOT / mode
    return {
        "root": root, "state": root / "state", "cache": root / "cache",
        "secrets": root / "secrets", "temp": root / "temp",
        "telemetry": root / "telemetry.jsonl", "network": root / "network.log",
    }


def prepare_paths(mode: str, *, fresh: bool = True) -> dict[str, Path]:
    paths = paths_for(mode)
    if fresh and paths["root"].exists():
        shutil.rmtree(paths["root"])
    for key in ("state", "cache", "secrets", "temp"):
        paths[key].mkdir(parents=True, exist_ok=True)
    EVIDENCE_ROOT.mkdir(parents=True, exist_ok=True)
    SCREENSHOT_ROOT.mkdir(parents=True, exist_ok=True)
    REPO_EVIDENCE.mkdir(parents=True, exist_ok=True)
    return paths


def scrub_environment() -> None:
    for key in list(os.environ):
        if key.startswith(("IMP_", "FINVIZ_", "IBKR_", "MOOMOO_", "FUTU_", "ANTHROPIC_", "OPENAI_", "GEMINI_", "KRAKEN_")) \
                or any(token in key for token in ("API_KEY", "AUTH_TOKEN", "SECRET", "PASSWORD")) \
                or key in ("PYTHONPATH", "DATABASE_URL", "MONGODB_URI"):
            del os.environ[key]


def bootstrap(mode: str, *, fresh: bool = True, ui_origin: str | None = None,
              current_projection: bool = False) -> dict[str, Path]:
    """Scrub credentials, set gates and point the app at durable demo state.

    ``current_projection`` sets only the observational mode flag on this isolated
    backend so the current-market projection routes are reachable. No provider,
    Live-execution or broker gate is enabled, the network guard is installed, and
    every value served by those routes comes from a labelled controlled fixture.
    """
    paths = prepare_paths(mode, fresh=fresh)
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
    if mode == "paper":
        os.environ.update({
            "IMP_PAPER_EXECUTION": "1", "IMP_LIVE_INTERNAL_SIMULATION": "1",
            "IMP_AUTH_ENFORCEMENT_MODE": "LOOPBACK_TRUST",
        })
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(APP), str(APP / "src")]
    return paths


def install_network_guard() -> None:
    import runpy

    if GUARD.exists():
        runpy.run_path(str(GUARD), run_name="product_demo_guard")


def write_json(path: Path, payload: object) -> None:
    import json

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
