"""Per-push work on the moomoo callback and ingest threads: ticker rows without a DataFrame, metrics once a second."""
import random
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
if str(ROOT / 'tools/moomoo') not in sys.path:
    sys.path.insert(0, str(ROOT / 'tools/moomoo'))

try:  # the CI runner has no pandas; the equivalence cases run only where it exists
    import pandas as pd  # noqa: E402
except ImportError:
    pd = None
import push_feed  # noqa: E402
from market_platform_foundation.market_data import live_runtime  # noqa: E402

# Shape of a real ticker push (TickerQuery.unpack_rsp), before the SDK frames it.
TICK = {'code': 'US.LODE', 'name': 'Comstock', 'time': '2026-11-06 11:10:59.288', 'price': 1.87, 'volume': 100,
        'turnover': 187.0, 'ticker_direction': 'BUY', 'sequence': 7301234567890123456, 'recv_timestamp': 1.7e9,
        'type': 'AUTO_MATCH', 'push_data_type': 'REALTIME'}


def _variant(rng: random.Random) -> dict:
    row = dict(TICK, sequence=rng.randrange(1, 2**62), price=round(rng.uniform(1, 500), 2))
    row['volume'] = rng.choice([100, 37, 12.5, 0.25])  # hpVolume is a double, volume an int
    for key in rng.sample(sorted(TICK), rng.randrange(0, 3)):
        rng.choice([lambda: row.pop(key), lambda: row.__setitem__(key, None)])()
    return row


class TickerRowsTests(unittest.TestCase):
    @unittest.skipIf(pd is None, 'pandas not installed')
    def test_rows_equal_what_the_sdk_frame_gave(self):
        rng = random.Random(20261106)
        for _ in range(300):
            rows = [_variant(rng) for _ in range(rng.randrange(1, 5))]
            framed = push_feed.payload_rows(pd.DataFrame(rows, columns=list(push_feed.TICKER_COLUMNS)))
            direct = push_feed.frame_rows(rows, push_feed.TICKER_COLUMNS)
            self.assertEqual([[(k, type(v)) for k, v in r.items()] for r in direct],
                             [[(k, type(v)) for k, v in r.items()] for r in framed], rows)
            self.assertEqual(direct, framed, rows)

    def test_one_row_keeps_its_values_and_drops_extra_keys(self):
        row = push_feed.frame_rows([TICK], push_feed.TICKER_COLUMNS)[0]
        self.assertEqual(tuple(row), push_feed.TICKER_COLUMNS)
        self.assertEqual((row['volume'], row['sequence'], row['price']), (100, 7301234567890123456, 1.87))
        self.assertIs(type(row['volume']), int)

    def test_ints_beside_a_float_or_a_gap_become_floats_and_non_finite_is_none(self):
        rows = push_feed.frame_rows([dict(TICK, volume=100), dict(TICK, volume=12.5, price=float('nan'))],
                                    push_feed.TICKER_COLUMNS)
        self.assertEqual([r['volume'] for r in rows], [100.0, 12.5])
        self.assertIs(type(rows[0]['volume']), float)
        self.assertEqual([r['price'] for r in rows], [1.87, None])
        rows = push_feed.frame_rows([TICK, {k: v for k, v in TICK.items() if k != 'volume'}], push_feed.TICKER_COLUMNS)
        self.assertEqual([r['volume'] for r in rows], [100.0, None])


class _Feed:
    def __init__(self):
        self.calls = 0

    def metrics(self):
        self.calls += 1
        return {'queue_overflows': self.calls - 1}


class FeedMetricsCadenceTests(unittest.TestCase):
    def _runtime(self):
        runtime = live_runtime.LiveObservationalRuntime()
        runtime.feed = _Feed()
        return runtime

    def test_metrics_refresh_at_most_once_a_second(self):
        runtime = self._runtime()
        with patch.object(live_runtime.time, 'monotonic_ns', side_effect=[10**9, 10**9 + 5, 2 * 10**9 + 10]):
            for _ in range(3):
                runtime._refresh_feed_metrics()
        self.assertEqual(runtime.feed.calls, 2)
        self.assertEqual(runtime.lifecycle.feed_metrics, runtime.feed_metrics)

    def test_overflow_refreshes_at_once_so_the_buffer_gate_sees_it(self):
        runtime = self._runtime()
        runtime._refresh_feed_metrics()
        with patch.object(runtime, '_update_execution_use'):
            runtime._on_feed_overflow()
        self.assertEqual(runtime.feed.calls, 2)
        self.assertEqual(runtime.feed_metrics['queue_overflows'], 1)


if __name__ == '__main__':
    unittest.main()
