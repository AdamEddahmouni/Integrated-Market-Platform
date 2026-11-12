"""A day whose rollover found no current equity can still trade once valuation is current.

2026-11-12: the held SOL/USD short was DEGRADED at midnight ET, so the day rolled with
``basis=PREVIOUS_SESSION_LAST_CURRENT`` and ``start_equity_minor=null``. The empty anchor then refused
every entry as ``DAY_START_EQUITY_UNAVAILABLE`` for the rest of the day even after the mark recovered,
which would have blocked the whole US equity session at 09:30.
"""

import unittest

from market_platform_foundation.intelligence.inference.paper_automation import entry_risk_blockers
from market_platform_foundation.ui_api.paper_automation import capture_missing_day_anchor

NOW = "2026-11-12T13:20:00Z"
UNFILLED = dict(session_date="2026-11-12", start_equity_minor=None, captured_at="2026-11-12T05:00:16.858687Z",
                basis="PREVIOUS_SESSION_LAST_CURRENT", last_equity_minor=10001739)
POLICY = dict(risk=dict(allow_entries=True, max_open_positions=3, max_aggregate_exposure_minor=10 ** 12,
                        max_daily_loss_minor=10 ** 9),
              schedule=dict(no_new_entries_minutes_before_close=5))


def blockers(day, equity=10001739, quality="CURRENT"):
    valuation = dict(quality=quality, equity_minor=equity)
    return entry_risk_blockers(POLICY, positions=[], valuation=valuation,
                               day_start_equity_minor=day.get("start_equity_minor"), pending_orders=[],
                               minutes_to_close=30, session_label="REGULAR")


class DayAnchorRecoveryTests(unittest.TestCase):
    def test_null_anchor_is_filled_from_the_first_current_valuation(self):
        recovered = capture_missing_day_anchor(UNFILLED, equity_minor=10001739, quality="CURRENT", now_iso=NOW)
        self.assertEqual(recovered["start_equity_minor"], 10001739)
        self.assertEqual(recovered["basis"], "SESSION_FIRST_VALUATION")
        self.assertEqual(recovered["captured_at"], NOW)
        self.assertEqual(recovered["anchor_recovered_at"], NOW)
        self.assertEqual(recovered["session_date"], "2026-11-12")

    def test_recovered_anchor_clears_the_entry_gate(self):
        self.assertIn("DAY_START_EQUITY_UNAVAILABLE", blockers(UNFILLED))
        recovered = capture_missing_day_anchor(UNFILLED, equity_minor=10001739, quality="CURRENT", now_iso=NOW)
        self.assertNotIn("DAY_START_EQUITY_UNAVAILABLE", blockers(recovered))
        self.assertNotIn("PORTFOLIO_VALUATION_NOT_CURRENT", blockers(recovered))

    def test_a_degraded_valuation_is_never_an_anchor(self):
        self.assertIsNone(capture_missing_day_anchor(UNFILLED, equity_minor=10001739, quality="DEGRADED", now_iso=NOW))
        self.assertIn("DAY_START_EQUITY_UNAVAILABLE",
                      blockers(UNFILLED, quality="DEGRADED"))

    def test_an_existing_anchor_is_never_moved(self):
        day = dict(UNFILLED, start_equity_minor=10000000)
        self.assertIsNone(capture_missing_day_anchor(day, equity_minor=10001739, quality="CURRENT", now_iso=NOW))

    def test_missing_or_invalid_equity_is_refused(self):
        for equity in (None, 0, -1, True, 1.5):
            with self.subTest(equity=equity):
                self.assertIsNone(capture_missing_day_anchor(UNFILLED, equity_minor=equity, quality="CURRENT",
                                                             now_iso=NOW))

    def test_an_unfilled_day_that_already_traded_is_not_the_case(self):
        # The recovery is only reachable while nothing can have traded: the empty anchor blocked every entry.
        recovered = capture_missing_day_anchor(UNFILLED, equity_minor=10001739, quality="CURRENT", now_iso=NOW)
        self.assertNotIn("MAX_DAILY_LOSS_REACHED", blockers(recovered, equity=9990000))


if __name__ == "__main__":
    unittest.main()
