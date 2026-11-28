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

from controlled_market import ControlledBarsService, Registry  # noqa: E402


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

    def test_rth_scope_uses_completed_regular_session_bars(self) -> None:
        from datetime import UTC, datetime
        from zoneinfo import ZoneInfo

        series = ControlledBarsService().read("AAPL", timeframe="5m", scope="RTH")
        self.assertEqual(series.state, "CURRENT")
        self.assertEqual(len(series.bars), 120)
        eastern = ZoneInfo("America/New_York")
        for bar in series.bars:
            start = datetime.fromtimestamp(bar.start_ns / 1_000_000_000, UTC).astimezone(eastern)
            end = datetime.fromtimestamp(bar.end_ns / 1_000_000_000, UTC).astimezone(eastern)
            self.assertGreaterEqual(start.hour * 60 + start.minute, 9 * 60 + 30)
            self.assertLessEqual(end.hour * 60 + end.minute, 16 * 60)
            self.assertEqual(start.date(), end.date())

    def test_rth_scope_after_early_close_skips_non_trading_days(self) -> None:
        """A day after a holiday must not ask for the holiday's session close."""
        from datetime import date, datetime
        from types import SimpleNamespace
        from zoneinfo import ZoneInfo

        import controlled_market

        eastern = ZoneInfo("America/New_York")
        fixed = datetime(2026, 11, 27, 20, 0, tzinfo=eastern)  # after the early close
        fake_time = SimpleNamespace(time_ns=lambda: int(fixed.timestamp() * 1_000_000_000))
        original_time = controlled_market.time
        controlled_market.time = fake_time
        self.addCleanup(setattr, controlled_market, "time", original_time)

        series = ControlledBarsService().read("AAPL", timeframe="5m", scope="RTH")
        self.assertEqual(series.state, "CURRENT")
        self.assertEqual(len(series.bars), 120)
        dates = {
            datetime.fromtimestamp(bar.end_ns / 1_000_000_000, eastern).date()
            for bar in series.bars
        }
        self.assertNotIn(date(2026, 11, 26), dates)  # Thanksgiving: not a session
        self.assertIn(date(2026, 11, 25), dates)     # previous real trading day

    def test_registry_health_payload_is_explicitly_controlled(self) -> None:
        payload = Registry().to_dict()
        self.assertEqual(payload["connection"], "CONTROLLED_FIXTURE")
        self.assertFalse(payload["is_stale"])
        self.assertTrue(payload["dimensions"]["receiving"])
        self.assertEqual(payload["capabilities"]["US_EQUITY_TICKS"]["capability"], "US_EQUITY_TICKS")

    def test_unknown_symbol_is_unavailable_instead_of_fabricated(self) -> None:
        series = ControlledBarsService().read("ZZZNOTREAL")
        self.assertEqual(series.state, "UNAVAILABLE")
        self.assertEqual(series.reason, "CONTROLLED_FIXTURE_SYMBOL_UNAVAILABLE")
        self.assertEqual(series.to_dict()["bar_count"], 0)

    def test_symbol_changes_the_price_basis(self) -> None:
        service = ControlledBarsService()
        aapl = service.read("AAPL").bars[-1].close
        nvda = service.read("NVDA").bars[-1].close
        self.assertNotEqual(aapl, nvda)


if __name__ == "__main__":
    unittest.main()
