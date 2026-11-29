"""Shared setup for the IST 495 technical-recording examples.

Each example imports IMP's real application code from ``src/`` and feeds it a
small deterministic input. Nothing here opens a network connection, starts a
server, or reads or writes any IMP account or database.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[2]  # projects/integrated-market-platform
for extra in (APP_ROOT, APP_ROOT / "src", APP_ROOT / "tools" / "demo_session12"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))


def title(text: str) -> None:
    print()
    print("=" * 78)
    print(text)
    print("=" * 78)


def show(label: str, value: object) -> None:
    if isinstance(value, (dict, list, tuple)):
        value = json.dumps(value, indent=2, default=str)
    print(f"{label}: {value}")
