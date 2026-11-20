"""tools/paper/scorecard.py: a daily Paper scorecard from read-only GETs, tested on fixtures only (never the live API)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.paper import scorecard as sc  # noqa: E402

DAY = date(2026, 11, 18)
NS = sc.NS


def at(hour, minute=0, day=DAY):
    return int(datetime(day.year, day.month, day.day, hour, minute, tzinfo=sc.ET).timestamp()) * NS


def fill(seq, symbol, before, after, pnl=0, when=None, costs=0):
    return dict(sequence=seq, instrument_id=f'EQ:{symbol}', symbol=symbol, position_before=before, position_after=after,
                realized_pnl_delta_minor=pnl, fill_time_ns=when, costs_minor=costs)


TRADES = [
    fill(1, 'AAPL', 0, 10, when=at(10), costs=5),            # long opened
    fill(2, 'AAPL', 10, 0, pnl=1200, when=at(11), costs=5),  # long closed +12.00 after 60 min
    fill(3, 'TSLA', 0, -5, when=at(10, 30)),                 # short opened
    fill(4, 'TSLA', -5, 3, pnl=-800, when=at(12)),           # flipped: short closed -8.00, long opened
    fill(5, 'TSLA', 3, 0, pnl=300, when=at(13)),             # long closed +3.00
    fill(6, 'NVDA', 4, 0, pnl=-100, when=at(9, 45)),         # opened before the visible fills: hold unknown
    fill(7, 'MSFT', 0, 2, when=at(14)),                      # still open
]

HISTORY = [
    dict(kind='UNIVERSE_RUN_FINISHED', at=at(10) / NS, at_iso='2026-11-18T15:00:00Z', run_id='r1', ai_evaluated_count=5,
         ai_rejected_count=3, stock_liquidity=dict(reason_counts={'AI_REJECTED:UNGROUNDED_NEWS_CLAIM': 2,
                                                                  'AI_REJECTED:COMPARISON:CONFLICTING_SUPPORT': 1, 'SPREAD_WIDE': 9})),
    dict(kind='UNIVERSE_RUN_FINISHED', at=at(11) / NS, at_iso='2026-11-18T16:00:00Z', run_id='r2', ai_evaluated_count=4,
         ai_rejected_count=1, stock_liquidity=dict(reason_counts={'AI_REJECTED:UNGROUNDED_NEWS_CLAIM': 1})),
    dict(kind='UNIVERSE_RUN_FINISHED', at=at(11, day=date(2026, 11, 17)) / NS, run_id='old', ai_evaluated_count=9,
         stock_liquidity=dict(reason_counts={'AI_REJECTED:SCHEMA_INVALID': 4})),
]


def raw(**overrides):
    base = dict(schema_version=sc.SCHEMA, day=DAY.isoformat(), errors={},
                status=dict(experiment_id='PPE-1', armed=True, status='RUNNING', policy=dict(policy_id='POL-1'),
                            engine=dict(model_id='qwen3-4b'), positions=[dict(instrument_id='EQ:MSFT', side='LONG', quantity=2, mark_minor=40000)],
                            last_cycle=dict(risk=dict(equity_minor=10_060_000, realized_pnl_minor=500))),
                trades=dict(experiment_id='PPE-1', total_count=len(TRADES), trades=TRADES),
                equity=dict(snapshots=[dict(captured_at_ns=at(15, day=date(2026, 11, 17)), equity_minor=10_000_000),
                                       dict(captured_at_ns=at(12), equity_minor=10_030_000),
                                       dict(captured_at_ns=at(16), equity_minor=10_050_000, quality='MARKED')]),
                history=HISTORY, journal=dict(borrow_total_minor=12), fills=dict(count=7),
                benchmark=dict(state='UNAVAILABLE', reason='NO_PAPER_PERFORMANCE_RUN_FOR_EXPERIMENT'))
    base.update(overrides)
    return base


class RoundTripTests(unittest.TestCase):
    def test_flat_to_flat_episodes_with_flips_and_unknown_opens(self):
        trips = sc.round_trips(TRADES)
        self.assertEqual([(t['symbol'], t['side'], t['pnl_minor']) for t in trips],
                         [('AAPL', 'LONG', 1200), ('TSLA', 'SHORT', -800), ('TSLA', 'LONG', 300), ('NVDA', 'LONG', -100)])
        by = {(t['symbol'], t['side']): t for t in trips}
        self.assertEqual(by[('AAPL', 'LONG')]['holding_seconds'], 3600)
        self.assertEqual(by[('AAPL', 'LONG')]['costs_minor'], 10)
        self.assertIsNone(by[('NVDA', 'LONG')]['holding_seconds'])
        self.assertNotIn('MSFT', {t['symbol'] for t in trips})

    def test_fractional_crypto_quantities(self):
        trips = sc.round_trips([fill(1, 'BTC', '0', '0.015', when=at(1)), fill(2, 'BTC', '0.015', '0.005', pnl=50, when=at(2)),
                                fill(3, 'BTC', '0.005', '0', pnl=20, when=at(3))])
        self.assertEqual([(t['side'], t['pnl_minor'], t['fills']) for t in trips], [('LONG', 70, 3)])


class ScorecardTests(unittest.TestCase):
    def test_day_statistics_groups_equity_and_ai_reasons(self):
        card = sc.build_scorecard(raw(), generated_at='fixed')
        d = card['day_stats']
        self.assertEqual((d['closed_trades'], d['wins'], d['losses'], d['hit_rate']), (4, 2, 2, 0.5))
        self.assertEqual((d['realized_pnl_minor'], d['average_win_minor'], d['average_loss_minor'], d['profit_factor']),
                         (600, 750, -450, round(1500 / 900, 3)))
        self.assertEqual(d['holding_minutes']['count'], 3)
        self.assertEqual(card['per_side'], {'SHORT': dict(closed_trades=1, wins=0, realized_pnl_minor=-800),
                                            'LONG': dict(closed_trades=3, wins=2, realized_pnl_minor=1400)})
        self.assertEqual(card['per_symbol']['TSLA'], dict(closed_trades=2, wins=1, realized_pnl_minor=-500))
        self.assertEqual(card['equity'], dict(state='AVAILABLE', basis='PREVIOUS_SNAPSHOT', start_equity_minor=10_000_000,
                                              end_equity_minor=10_050_000, change_minor=50_000, return_bps=50.0, snapshots=2,
                                              end_quality='MARKED'))
        ai = card['ai_rejections']
        self.assertEqual((ai['runs'], ai['evaluated'], ai['rejected']), (2, 9, 4))
        self.assertEqual(ai['totals'], {'UNGROUNDED_NEWS_CLAIM': 3, 'COMPARISON:CONFLICTING_SUPPORT': 1})
        self.assertEqual(card['spy'], dict(state='UNAVAILABLE', reason='NO_PAPER_PERFORMANCE_RUN_FOR_EXPERIMENT'))
        self.assertIn('/paper/automation/report', card['not_used'])

    def test_a_day_with_no_closed_trades_reports_none_not_zero_division(self):
        card = sc.build_scorecard(raw(day='2026-11-20'), generated_at='fixed')
        self.assertEqual((card['day_stats']['closed_trades'], card['day_stats']['hit_rate'], card['day_stats']['profit_factor']), (0, None, None))
        self.assertEqual(card['equity']['state'], 'NO_SNAPSHOTS_IN_WINDOW')
        self.assertIn('| none |', sc.render_markdown(card))

    def test_spy_from_a_benchmark_run_uses_the_daily_change_of_cumulative_returns(self):
        bench = dict(state='AVAILABLE', run_id='run-1', sessions=[dict(session_date='2026-11-17', spy_return=[1, 100]),
                                                                  dict(session_date='2026-11-18', spy_return=[202, 10000])])
        spy = sc.build_scorecard(raw(benchmark=bench), generated_at='fixed')['spy']
        self.assertEqual((spy['state'], spy['cumulative_return_bps']), ('AVAILABLE', 202.0))
        self.assertAlmostEqual(spy['return_bps'], (1.0202 / 1.01 - 1) * 10000, places=1)

    def test_markdown_carries_the_boundary_and_the_reason_table(self):
        text = sc.render_markdown(sc.build_scorecard(raw(), generated_at='fixed'))
        self.assertIn('INTERNAL_PAPER_SIMULATION_ONLY', text)
        self.assertIn('| UNGROUNDED_NEWS_CLAIM | 3 |', text)
        self.assertIn('| Hit rate | 50.0% |', text)
        self.assertIn('SPY: unavailable (NO_PAPER_PERFORMANCE_RUN_FOR_EXPERIMENT)', text)


class CollectTests(unittest.TestCase):
    def fetcher(self, fail=()):
        calls = []
        pages = {None: dict(experiment_id='PPE-1', total_count=3, trades=TRADES[:2], next_cursor='c2'),
                 'c2': dict(experiment_id='PPE-1', total_count=3, trades=TRADES[2:3], next_cursor=None)}

        def fetch(path, params):
            calls.append((path, dict(params)))
            if path in fail:
                raise TimeoutError('timed out')
            return {'/paper/automation/status': lambda: dict(experiment_id='PPE-1'),
                    '/paper/trades': lambda: pages[params.get('cursor')],
                    '/paper/equity-history': lambda: dict(snapshots=[dict(captured_at_ns=at(9))], next_before=None),
                    '/paper/automation/history': lambda: dict(events=HISTORY, next_before=None),
                    '/paper/journal': lambda: dict(experiment_id='PPE-1', total_count=0),
                    '/paper/fills': lambda: dict(fills=[{}, {}]),
                    '/evaluation/paper-performance/runs': lambda: dict(runs=[])}[path]()
        return fetch, calls

    def test_pages_every_source_and_reads_only_the_allowed_get_endpoints(self):
        fetch, calls = self.fetcher()
        collected = sc.collect(fetch, day=DAY)
        self.assertEqual(collected['errors'], {})
        self.assertEqual(len(collected['trades']['trades']), 3)
        self.assertEqual(collected['fills'], dict(count=2))
        self.assertEqual(collected['benchmark']['state'], 'UNAVAILABLE')
        allowed = {'/paper/trades', '/paper/fills', '/paper/journal', '/paper/equity-history', '/paper/automation/status',
                   '/paper/automation/history', '/evaluation/paper-performance/runs'}
        self.assertLessEqual({path for path, _ in calls}, allowed)
        self.assertNotIn('/paper/automation/report', {path for path, _ in calls})
        self.assertTrue(all(params.get('experiment_id') == 'PPE-1' for path, params in calls if path == '/paper/trades'))

    def test_an_unreachable_source_is_recorded_and_the_rest_still_reported(self):
        fetch, _ = self.fetcher(fail=('/paper/equity-history',))
        collected = sc.collect(fetch, day=DAY)
        self.assertIn('TimeoutError', collected['errors']['equity_history'])
        card = sc.build_scorecard(collected, generated_at='fixed')
        self.assertEqual(card['equity']['state'], 'NO_SNAPSHOTS_IN_WINDOW')
        self.assertIn('equity_history', card['sources_unavailable'])

    def test_http_fetcher_only_issues_get(self):
        import inspect
        source = inspect.getsource(sc)
        self.assertNotIn('method="POST"', source)
        self.assertEqual(source.count('method='), 1)


class CliTests(unittest.TestCase):
    def test_offline_build_from_a_saved_collection_writes_both_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, md, js = Path(tmp, 'raw.json'), Path(tmp, 'card.md'), Path(tmp, 'card.json')
            source.write_text(json.dumps(raw()), encoding='utf-8')
            self.assertEqual(sc.main(['--raw', str(source), '--out-md', str(md), '--out-json', str(js)]), 0)
            self.assertEqual(json.loads(js.read_text(encoding='utf-8'))['day_stats']['closed_trades'], 4)
            self.assertTrue(md.read_text(encoding='utf-8').startswith('# Paper scorecard 2026-11-18 (ET)'))


if __name__ == '__main__':
    unittest.main()
