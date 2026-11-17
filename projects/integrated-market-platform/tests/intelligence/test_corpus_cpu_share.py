"""The forecast corpus shares the API's GIL with the Paper cycle: indexed quote lookup and a bounded busy share."""

from __future__ import annotations

import random
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from market_platform_foundation.intelligence.production.live_feature_corpus import LiveFeatureCorpusRecorder
from market_platform_foundation.intelligence.signals.trade_direction import nearest_quote_before, quote_before_index
from tests.intelligence.test_live_feature_corpus import populated_window
from tests.intelligence.test_signal_fixtures import INSTRUMENT, ONE_SEC, T, quote_event


class QuoteBeforeIndexTests(unittest.TestCase):
    def test_index_returns_what_the_scan_returns(self):
        rng = random.Random(20261106)
        for _ in range(60):
            quotes = []
            for i in range(rng.randrange(0, 40)):
                at = T + rng.randrange(-20, 20) * ONE_SEC  # repeated times: the key's later fields break ties
                quote = quote_event(f"q-{i:03d}", event_time_ns=at)
                if rng.random() < 0.3:  # received after it happened, sometimes after the decision
                    quote = replace(quote, available_time_ns=at + rng.randrange(0, 30) * ONE_SEC)
                quotes.append(quote)
            quotes = tuple(rng.sample(quotes, len(quotes)))
            decision = T + rng.randrange(-5, 15) * ONE_SEC
            before = quote_before_index(quotes, decision_time_ns=decision)
            for probe in range(-25, 25):
                at = T + probe * ONE_SEC + rng.choice([0, 1, -1])
                self.assertIs(before(at), nearest_quote_before(quotes, event_time_ns=at, decision_time_ns=decision))


class _Ticks:
    def __init__(self, step_ns: int):
        self.now, self.step_ns = 0, step_ns

    def __call__(self) -> int:
        self.now += self.step_ns
        return self.now


class BusyShareTests(unittest.TestCase):
    def _recorder(self, tmp: str, clock: dict, busy) -> LiveFeatureCorpusRecorder:
        return LiveFeatureCorpusRecorder(window=populated_window(until_ns=T + 300 * ONE_SEC), directory=Path(tmp),
                                         instruments=lambda: [INSTRUMENT], session_open=lambda _ns: True,
                                         clock=lambda: clock["now"], busy_clock=busy)

    def test_a_long_pass_holds_off_the_next_grid_points(self):
        # Each pass measures 10 s busy (two clock reads 10 s apart), so the next 30 s grid points wait 40 s.
        with tempfile.TemporaryDirectory() as tmp:
            clock, busy = {"now": T}, _Ticks(10 * ONE_SEC)
            recorder = self._recorder(tmp, clock, busy)
            recorder.tick()
            self.assertEqual((recorder.status["decisions"], recorder.status["last_pass_ms"]), (1, 10_000))
            clock["now"] = T + 30 * ONE_SEC
            busy.now = 10 * ONE_SEC + 25 * ONE_SEC  # read as 35 s after the pass began: inside the 40 s hold-off
            recorder.tick()
            self.assertEqual((recorder.status["decisions"], recorder.status["skipped_for_load"]), (1, 1))
            clock["now"] = T + 60 * ONE_SEC
            busy.now = 10 * ONE_SEC + 45 * ONE_SEC  # read as 55 s after: past D / MAX_DUTY = 40 s
            recorder.tick()
            self.assertEqual(recorder.status["decisions"], 2)

    def test_quick_passes_keep_every_grid_point(self):
        with tempfile.TemporaryDirectory() as tmp:
            clock, busy = {"now": T}, _Ticks(ONE_SEC // 100)
            recorder = self._recorder(tmp, clock, busy)
            for k in range(4):
                clock["now"] = T + 30 * k * ONE_SEC
                busy.now += 30 * ONE_SEC
                recorder.tick()
            self.assertEqual(recorder.status["decisions"], 4)
            self.assertNotIn("skipped_for_load", recorder.status)


if __name__ == "__main__":
    unittest.main()
