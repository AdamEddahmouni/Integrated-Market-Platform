"""Held-position stop/mark regressions using internal Paper fills and controlled feeds."""
import copy
from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from market_platform_foundation.local_state.sma_trailing_stop import SmaStopRepository
from market_platform_foundation.risk.sma_trailing_stop import (
    build_policy, normalize_bars, position_epoch, window_at,
)
from market_platform_foundation.ui_api.paper_risk_control import SmaStopService, quote_from_candidate
from market_platform_foundation.ui_api.live_projections import _apply_portfolio_marks
from tests.intelligence.test_sma_trailing_stop import Clock, T0, T0_NS, MINUTE, series
from tests.intelligence.test_action_decision import candidate
from tests.trading_correctness.test_paper_exact_execution import ledger, submit, crypto, bars


IID = 'BTC/USD'


def envelope(price=150000, *, scale=10000, reason=None, label='CONTINUOUS'):
    candles = [dict(bar, end_time=bar['available_time'], available_time=T0_NS + 180 * 10**9)
               for bar in series([140000, 140000])]
    return dict(instrument_id=IID, universe='CRYPTO', price_scale=scale,
                session=dict(label=label),
                quote=dict(admissible=reason is None, last_price_minor=price, price_scale=scale,
                           event_time_ns=T0_NS + 180 * 10**9, received_time_ns=T0_NS + 180 * 10**9,
                           source='KRAKEN', reason=reason),
                bars=dict(state='CURRENT', reason=None, source='KRAKEN_SPOT_OHLC', bars=candles))


class HeldAssetStopTests(unittest.TestCase):
    def setUp(self):
        self.book = ledger()
        submit(self.book)
        self.store = SimpleNamespace(paper_ledger=self.book, execution_deferred=False,
                                     data_mode='LIVE_OBSERVATIONAL')
        self.clock = Clock(T0 + 180)
        self.observation = envelope()
        self.market = SimpleNamespace(read=lambda *args, **kwargs: copy.deepcopy(self.observation))
        self.actions = SimpleNamespace(history=lambda instrument: [])

    def service(self):
        service = SmaStopService(self.store, repository=SmaStopRepository(), clock=self.clock,
                                 market=self.market, actions=self.actions)
        service._monitoring = lambda *args: dict(state='NOT_RUNNING')
        service.configure(dict(enabled=True, sma_window_bars=2))
        return service

    def test_fractional_epoch_uses_fill_lineage_without_truncation(self):
        result = position_epoch(self.book.events, account_id=self.book.paper_account_id,
                                session_id=self.book.session_id, instrument_id=IID,
                                side='LONG', experiment_id=self.book.experiment_id)
        self.assertIsNotNone(result)
        self.assertEqual(result['opening_fill_id'], self.book.project_trades()[0]['fill_id']
                         if self.book.project_trades() else next(e['payload']['fill']['fill_id']
                             for e in self.book.events if e['event_type'] == 'FillRecorded'))

    def test_fractional_position_stop_uses_instrument_scale_and_session(self):
        service = self.service()
        result = service.evaluate(IID)
        self.assertEqual(result['position']['quantity'], '0.125')
        self.assertEqual(result['status'], 'ACTIVE')
        self.assertEqual(result['stop']['active_stop'], '14')
        state = service.repository.latest_state(self.book.paper_account_id, IID)
        policy = service.repository.get('policy', state['policy_id'])
        self.assertEqual(policy['session_scope'], 'CONTINUOUS')
        self.assertEqual(state['price_scale'], 10000)

    def test_partial_close_keeps_episode_and_exact_remaining_quantity(self):
        service = self.service()
        first = service.evaluate(IID)['stop']
        submit(self.book, quantity='0.025', side='SELL', key='close', feed=bars(available_time=300))
        result = service.evaluate(IID)
        self.assertEqual(result['stop']['position_epoch_id'], first['position_epoch_id'])
        self.assertEqual(result['stop']['quantity'], '0.1')

    def test_crypto_quote_future_or_scale_mismatch_never_breaches(self):
        service = self.service()
        service.evaluate(IID)
        self.observation['quote'].update(last_price_minor=100000,
                                         event_time_ns=T0_NS + 999 * 10**9)
        self.assertNotEqual(service.evaluate(IID)['status'], 'BREACHED')
        self.observation = envelope(price=100000, scale=100)
        self.assertNotEqual(service.evaluate(IID)['status'], 'BREACHED')

    def test_crypto_closed_session_cannot_authorize_stop_trigger(self):
        self.observation = envelope(price=100000, label='MAINTENANCE')
        self.assertNotEqual(self.service().evaluate(IID)['status'], 'BREACHED')

    def test_trigger_and_history_preserve_high_precision_price(self):
        service = self.service()
        service.evaluate(IID)
        self.observation = envelope(price=139999)
        result = service.evaluate(IID)
        self.assertEqual(result['status'], 'BREACHED')
        self.assertEqual(result['stop']['trigger_price'], '13.9999')
        breach = next(row for row in service.history(IID)['events'] if row['kind'] == 'BREACHED')
        self.assertEqual(breach['trigger_price'], '13.9999')

    def test_stop_exit_uses_crypto_scope_and_matching_candidate(self):
        service = self.service()
        service.evaluate(IID)
        self.observation = envelope(price=130000)
        service.evaluate(IID)
        item = candidate()
        item['instrument'].update(instrument_id=IID, symbol=IID, universe='CRYPTO')
        now = datetime.fromtimestamp(self.clock(), UTC).isoformat()
        scopes = []
        service._ai = SimpleNamespace(_query=lambda query: scopes.append(query) or query,
                                       _packet=lambda *args, **kwargs: (None, [item], now, None))
        class Repository:
            def put(self, *args):
                pass
        service._actions = SimpleNamespace(history=lambda instrument: [], repository=Repository(),
                                            run=lambda body: body)
        result = service.record_exit(IID)
        self.assertEqual(result['instrument_id'], IID)
        self.assertEqual(scopes[0]['universe'], 'CRYPTO')

    def test_held_crypto_mark_uses_checked_feed_when_equity_runtime_unavailable(self):
        self.book.data_mode = 'LIVE_OBSERVATIONAL'
        with patch('market_platform_foundation.local_state.startup.persist_ledger'):
            _apply_portfolio_marks(self.store, None, market=self.market, clock=self.clock)
        mark = self.book.mark_for(IID)
        self.assertIsNotNone(mark)
        self.assertEqual(mark['mark_minor'], 150000)
        self.assertEqual(mark['mark_provider'], 'KRAKEN')
        self.assertEqual(mark['mark_quality'], 'PASS')

    def test_bad_crypto_mark_downgrades_old_mark_without_equity_subscribe(self):
        self.book.data_mode = 'LIVE_OBSERVATIONAL'
        self.book.apply_live_mark(mark_minor=150000, mark_provider='KRAKEN', mark_as_of_ns=T0_NS,
                                  mark_quality='PASS', instrument_id=IID)
        self.observation = envelope(reason='CRYPTO_BOOK_INVALID')
        runtime = SimpleNamespace(live_mark_for=Mock(side_effect=AssertionError('equity quote used')),
                                  subscribe=Mock(side_effect=AssertionError('equity subscribe used')))
        with patch('market_platform_foundation.local_state.startup.persist_ledger'):
            _apply_portfolio_marks(self.store, runtime, market=self.market, clock=self.clock)
        self.assertEqual(self.book.mark_for(IID)['mark_quality'], 'STALE')


class StopTemporalEvidenceTests(unittest.TestCase):
    def test_delayed_receipt_bars_use_completion_end_separate_from_availability(self):
        candles = envelope()['bars']['bars']
        result = normalize_bars(candles, cutoff_ns=T0_NS + 180 * 10**9, interval='1m')
        self.assertEqual(len(result['bars']), 2)
        self.assertEqual(result['bars'][0]['available_time'], T0_NS + 180 * 10**9)

    def test_continuous_session_cannot_bridge_a_large_missing_bar_gap(self):
        policy = build_policy(sma_window_bars=2, session_scope='CONTINUOUS')
        candles = series([100, 100])
        candles[1]['event_time'] += 8 * 3600 * 10**9
        candles[1]['available_time'] += 8 * 3600 * 10**9
        self.assertEqual(window_at(candles, 1, policy)[1], 'BAR_GAP_IN_WINDOW')

    def test_future_completion_and_unavailable_candles_are_excluded(self):
        candle = dict(series([100])[0], end_time=T0_NS + MINUTE,
                      available_time=T0_NS + 90 * 10**9)
        result = normalize_bars([candle], cutoff_ns=T0_NS + 80 * 10**9, interval='1m')
        self.assertEqual(result['bars'], [])
        self.assertEqual(result['excluded']['future'], 1)

    def test_candidate_decimal_crypto_price_retains_quote_precision(self):
        item = candidate()
        item['instrument'].update(universe='CRYPTO', price_scale=10000)
        item['current_market_evidence'][0]['facts'] = dict(price='13.9999')
        result = quote_from_candidate(item, '2026-10-05T14:00:00Z')
        self.assertTrue(result['admissible'])
        self.assertEqual(result['price_minor'], 139999)
