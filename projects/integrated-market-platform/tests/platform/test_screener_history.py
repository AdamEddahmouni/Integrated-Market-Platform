"""Replay-only historical Screener projection and route-boundary tests."""

from __future__ import annotations

import sys
import unittest
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from market_platform_foundation.platform.security.leak_audit import assert_no_secrets_in_payload  # noqa: E402
from market_platform_foundation.platform.security.route_policy import policy_for_route  # noqa: E402
from market_platform_foundation.ui_api.screener_history import build_screener_history  # noqa: E402


def bar(day: int, hour: int, minute: int, close: str, volume: str, *, session: str = "REGULAR") -> dict:
    event = datetime(2026, 7, day, hour, minute, tzinfo=UTC)
    event_ns = int(event.timestamp() * 1e9)
    return {
        "normalized_event_id": f"bar-{day}-{hour}-{minute}",
        "source_record_id": f"biya-{day}-{hour}-{minute}",
        "event_time": event_ns,
        "available_time": event_ns + 60_000_000_000,
        "market_session": session,
        "venue_id": "NCM",
        "source_instance_id": "ADMITTED-SHORTSQ-BIYA-BARS-001",
        "publisher_id": "yahoo-chart",
        "bar_payload": {"open": close, "high": close, "low": close, "close": close, "volume": volume},
    }


def replay_store(bars: list[dict]) -> SimpleNamespace:
    # The last bar in these fixtures is deliberately beyond the cursor. The
    # cursor is the second-to-last bar, so projection must ignore the future bar.
    cursor = len(bars) - 2
    return SimpleNamespace(
        controlled_replay=True,
        data_mode="FIXTURE_REPLAY",
        instrument_id="BIYA",
        session_id="session-bi-ya",
        cursor_index=cursor,
        bars=bars,
        as_of_time_ns=None,
        prediction_cutoff=lambda: bars[cursor]["available_time"],
        as_of_time=lambda: "2026-07-21T13:32:00Z",
    )


class ScreenerHistoryProjectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bars = [
            bar(20, 13, 30, "10.00", "100"),
            bar(20, 13, 31, "11.00", "50"),
            bar(21, 13, 30, "12.00", "200"),
            bar(21, 13, 31, "13.00", "300"),
            # Available one minute later than the cursor: must never be projected.
            bar(21, 13, 32, "99.00", "999"),
        ]
        self.store = replay_store(self.bars)

    def test_projects_latest_visible_bar_with_explicit_prior_close_and_session_volume(self):
        payload = build_screener_history(self.store, universe="US_EQUITIES", search="")

        self.assertEqual(payload["schema_version"], "screener-history/1.0.0")
        self.assertEqual(payload["mode"], "HISTORICAL_REPLAY")
        self.assertEqual(payload["row_count"], 1)
        self.assertEqual(payload["event_count"], 5)
        self.assertEqual(payload["visible_event_count"], 4)
        self.assertTrue(payload["not_current_market"])
        self.assertEqual(payload["execution_authority"], "BLOCKED")
        self.assertEqual(payload["source"]["id"], "ADMITTED-SHORTSQ-BIYA-BARS-001")
        row = payload["rows"][0]
        self.assertEqual(row["symbol"], "BIYA")
        self.assertEqual(row["last"], 13.0)
        self.assertAlmostEqual(row["change_pct"], 18.1818181818, places=8)
        self.assertEqual(row["volume"], 500)
        self.assertEqual(row["session_date"], "2026-07-21")
        self.assertEqual(row["as_of"], "2026-07-21T13:32:00Z")
        self.assertEqual(row["change_basis"], "PRIOR_SESSION_CLOSE")
        self.assertEqual(row["volume_basis"], "CURRENT_SESSION_CUMULATIVE")
        self.assertEqual(row["row_basis"], "RECORDED_1M_BAR")
        assert_no_secrets_in_payload(payload)

    def test_as_of_cap_prevents_using_later_visible_bars(self):
        self.store.as_of_time_ns = self.bars[1]["available_time"]

        payload = build_screener_history(self.store)

        self.assertEqual(payload["rows"][0]["last"], 11.0)
        self.assertEqual(payload["rows"][0]["session_date"], "2026-07-20")
        self.assertIsNone(payload["rows"][0]["change_pct"])
        self.assertEqual(payload["rows"][0]["volume"], 150)
        self.assertEqual(payload["visible_event_count"], 2)

    def test_cumulative_volume_ignores_missing_bars_without_substituting_zero(self):
        self.bars[2]["bar_payload"]["volume"] = None
        self.assertEqual(build_screener_history(self.store)["rows"][0]["volume"], 300)
        self.bars[3]["bar_payload"]["volume"] = None
        self.assertIsNone(build_screener_history(self.store)["rows"][0]["volume"])

    def test_unsupported_universe_and_nonmatching_search_return_explicit_empties(self):
        by_universe = build_screener_history(self.store, universe="FUTURES")
        self.assertEqual(by_universe["rows"], [])
        self.assertEqual(by_universe["unavailable_reason"], "REPLAY_UNIVERSE_NOT_ADMITTED")
        self.assertEqual(by_universe["visible_event_count"], 4)

        by_search = build_screener_history(self.store, search="AAPL")
        self.assertEqual(by_search["rows"], [])
        self.assertEqual(by_search["unavailable_reason"], "NO_MATCHING_REPLAY_INSTRUMENT")

        matched = build_screener_history(self.store, search="biya")
        self.assertEqual(matched["row_count"], 1)

    def test_invalid_universe_and_non_replay_store_fail_closed(self):
        with self.assertRaises(ValueError):
            build_screener_history(self.store, universe="NOT_A_UNIVERSE")

        current = SimpleNamespace(**{**vars(self.store), "controlled_replay": False, "data_mode": "LIVE_OBSERVATIONAL"})
        with self.assertRaises(PermissionError):
            build_screener_history(current)

    def test_route_policy_allows_only_the_read_projection(self):
        self.assertEqual(policy_for_route("GET", "/screener/history").capability, "state.read")
        self.assertTrue(policy_for_route("POST", "/screener/history").refused)


class ScreenerHistoryGuardTests(unittest.TestCase):
    def setUp(self) -> None:
        from market_platform_foundation.ui_api.server import UiApiHandler

        self.handler = object.__new__(UiApiHandler)
        self.handler.store = replay_store([
            bar(21, 13, 30, "12.00", "200"),
            bar(21, 13, 31, "13.00", "300"),
        ])
        self.handler.headers = {}

    def test_replay_guard_exempts_only_the_historical_get(self):
        with patch("market_platform_foundation.ui_api.server.authorize_http_request", return_value=object()), \
                patch.object(self.handler, "_send_error_json") as send_error:
            self.assertTrue(self.handler._authorize_request("GET", "/screener/history", {}, None))
            self.assertFalse(self.handler._authorize_request("GET", "/screener", {}, None))
        self.assertEqual(send_error.call_args.args[0], "MODE_BLOCKED")
        self.assertEqual(send_error.call_args.args[1][:8], "Current-")


if __name__ == "__main__":
    unittest.main()
