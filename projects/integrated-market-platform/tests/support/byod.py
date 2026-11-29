"""Skip helpers for tests that need third-party data the public repository does not redistribute.

See docs/reproducibility/BRING_YOUR_OWN_DATA.md at the repository root. A test decorated here keeps its assertions;
it runs in full once a licensed copy of the file is placed at its original path.
"""

from __future__ import annotations

import hashlib
import unittest
from functools import lru_cache
from pathlib import Path

from market_platform_foundation.adapters.equity_intraday_jsonl import COLLECTION_RELATIVE_PATH, PINNED_SHA256

PROJECT_ROOT = Path(__file__).resolve().parents[2]
COLLECTION_ROOT = PROJECT_ROOT.parent
RECORDED_BIYA_BARS = COLLECTION_ROOT / COLLECTION_RELATIVE_PATH


def _reason(path: Path) -> str:
    try:
        shown = path.resolve().relative_to(COLLECTION_ROOT.parent).as_posix()
    except ValueError:
        shown = path.as_posix()
    return f"bring-your-own-data: {shown} is not redistributed (docs/reproducibility/BRING_YOUR_OWN_DATA.md)"


def requires_file(path: Path):
    """Skip unless ``path`` exists."""

    return unittest.skipUnless(Path(path).is_file(), _reason(Path(path)))


@lru_cache(maxsize=1)
def recorded_biya_bars_present() -> bool:
    if not RECORDED_BIYA_BARS.is_file():
        return False
    return hashlib.sha256(RECORDED_BIYA_BARS.read_bytes()).hexdigest().upper() == PINNED_SHA256


def requires_recorded_biya_bars():
    """Skip unless the recorded BIYA bars (``PINNED_SHA256``) replace the synthetic stand-in."""

    return unittest.skipUnless(
        recorded_biya_bars_present(),
        _reason(RECORDED_BIYA_BARS) + "; the synthetic stand-in does not reproduce its recorded values",
    )
