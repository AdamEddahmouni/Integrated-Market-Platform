"""Controlled financial-bar fixture tests for the production chart path."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

_APP = Path(__file__).resolve().parents[2]
_TOOLS = _APP / "tools" / "demo_session12"
sys.path[:0] = [str(_TOOLS), str(_APP / "src")]
os.environ.setdefault("IMP_DEMO_PACKAGE_ROOT", tempfile.TemporaryDirectory(prefix="imp-demo-launcher-tests-").name)

from controlled_market import ControlledBarsService  # noqa: E402


class ControlledBarsTests(unittest.TestCase):
    def test_produces_labelled_ohlcv_bars_for_production_chart(self) -> None:
        series = ControlledBarsService().read("AAPL", timeframe="5m", scope="EXTENDED")
        payload = series.to_dict()
        self.assertEqual(payload["provider"], "CONTROLLED_FIXTURE")
        self.assertEqual(payload["bar_count"], 120)
        self.assertEqual(payload["state"], "CURRENT")
        self.assertEqual(len(series.bars), 120)
        for bar in series.bars:
            self.assertGreater(bar.high, max(bar.open, bar.close))
            self.assertLess(bar.low, min(bar.open, bar.close))
            self.assertGreater(bar.volume, 0)

    def test_symbol_changes_the_price_basis(self) -> None:
        service = ControlledBarsService()
        aapl = service.read("AAPL").bars[-1].close
        nvda = service.read("NVDA").bars[-1].close
        self.assertNotEqual(aapl, nvda)


if __name__ == "__main__":
    unittest.main()
