"""Research fill-model comparison: one-chance baseline versus bounded persistent orders (founder decision 2, 2026-11-03).

SOFTWARE_CONTROLLED. Fixture Moomoo pushes go through the production admission engine and execution buffer; the
baseline is the production ``BarConservativeSimulator``. The persistent model is research only and never touches a
Paper ledger. These tests prove software behaviour, not market execution.
"""
from __future__ import annotations

import json
import unittest
from decimal import Decimal

from market_platform_foundation.execution.simulator import SIMULATOR_VERSION
from tests.trading_correctness.test_paper_equity_live_fill_truth import IID, S, T0, buffer_of, push
from tools.sizing_research import fill_models as fm

POLICY = dict(participation_cap_numerator=1, participation_cap_denominator=100, price_scale=100,
              commission_minor_per_share=0, fee_minor_per_order=0, short_initial_margin_bps=5000, initial_cash_minor=10_000_000)
CLOSE = T0 + 3600 * S
INSTRUMENT = dict(instrument_id=IID)


def stream(*points, generation=1):
    """(seconds, last price, cumulative day volume) points through the production buffer, as research events."""
    buffer = buffer_of(*(push(at, last=last, volume=volume) for at, last, volume in points))
    events = fm.events_from_buffer(buffer, instrument_id=IID, observation_time_ns=T0 + 10_000 * S)
    for event in events:
        event['provider_generation'] = generation
        event['event_id'] = fm.event_identity(event)
    return events


THIN = ((0, 54.72, 715_000), (5, 54.70, 715_150), (10, 54.71, 715_400), (15, 54.69, 715_800), (20, 54.70, 716_100))


def order(order_id='O1', *, side='SELL', quantity=18, at_s=2, **terms):
    base = dict(order_id=order_id, instrument=INSTRUMENT, side=side, quantity=quantity, submitted_ns=T0 + int(at_s * S),
                provider_generation=1, reference_price='54.72')
    return {**base, **terms}


def engine_with(*orders, policy=POLICY, **tif):
    engine = fm.PersistentOrderSimulator(policy=policy)
    for o in orders:
        engine.submit(fm.order_terms(**{**dict(session_close_ns=CLOSE, time_in_force='DAY'), **tif, **o}))
    return engine


def run(engine, events):
    for event in events:
        engine.on_event(event)
    return engine


class BaselineParityTests(unittest.TestCase):
    def test_ioc_research_order_is_the_production_simulator_exactly(self):
        events = stream(*THIN)
        baseline = fm.run_scenario('BASELINE', events, [order()], policy=POLICY, session_close_ns=CLOSE)['orders'][0]
        ioc = run(engine_with(order(), time_in_force='IOC'), events).orders['O1']
        self.assertEqual(baseline['filled_quantity'], '1')  # BFAM 11-02: 150 shares in the window -> 1 of 18
        self.assertEqual((ioc['filled_quantity'], Decimal(ioc['fills'][0]['price']), ioc['fills'][0]['fill_time']),
                         (baseline['filled_quantity'], Decimal(baseline['average_fill_price']), T0 + 5 * S))
        self.assertEqual((ioc['state'], ioc['terminal_reason']), ('CANCELLED', 'UNFILLED_REMAINDER'))
        self.assertEqual(fm.BASELINE_MODEL_VERSION, SIMULATOR_VERSION + '+unfilled-remainder-cancel')

    def test_baseline_remains_one_opportunity(self):
        events = stream(*THIN)
        rows = fm.run_scenario('BASELINE', events, [order()], policy=POLICY, session_close_ns=CLOSE)['orders']
        self.assertEqual((rows[0]['events_used'], rows[0]['fill_count'], rows[0]['terminal_reason']), (1, 1, 'UNFILLED_REMAINDER'))


class PersistenceTests(unittest.TestCase):
    def test_later_events_fill_only_newly_traded_volume(self):
        engine = run(engine_with(order()), stream(*THIN))
        o = engine.orders['O1']
        # Credited volume 150, then +250, +400, +300 -> capacity floor(V/100): 1, 4, 8, 11.
        self.assertEqual([f['fill_quantity'] for f in o['fills']], [1, 3, 4, 3])
        self.assertEqual((o['filled_quantity'], o['remaining_quantity'], o['state'], o['events_used']), ('11', '7', 'WORKING', 4))

    def test_overlapping_windows_are_never_counted_twice(self):
        events = stream((0, 10, 1_000), (5, 10, 1_150), (10, 10, 1_400))
        # The production windows overlap: 150 and 400 shares (both start at the 0 s count). Summed per bar that is
        # 1 + 4 = 5 shares of capacity; the shares actually traded support floor(400/100) = 4.
        self.assertEqual([e['window_volume'] for e in events[1:]], [150, 400])
        engine = run(engine_with(order(quantity=100)), events)
        self.assertEqual(engine.orders['O1']['filled_quantity'], '4')
        self.assertEqual(engine.books[IID]['capacity'], '4')

    def test_volume_exhausted_and_evidence_end_are_reported_not_assumed(self):
        result = fm.run_scenario('ALT-A-PERSIST-DAY', stream(*THIN), [order(quantity=500)], policy=POLICY, session_close_ns=CLOSE)
        row = result['orders'][0]
        self.assertEqual((row['filled_quantity'], row['state'], row['terminal_reason']), ('11', 'UNRESOLVED', 'EVIDENCE_ENDED_BEFORE_EXPIRY'))
        self.assertTrue(row['partial'])

    def test_multiple_orders_share_the_same_capacity_first_come(self):
        engine = run(engine_with(order('A', quantity=5, at_s=1), order('B', quantity=5, at_s=2)), stream(*THIN))
        a, b = engine.orders['A'], engine.orders['B']
        self.assertEqual((a['filled_quantity'], b['filled_quantity']), ('5', '5'))
        self.assertEqual([f['fill_quantity'] for f in a['fills']], [1, 3, 1])
        self.assertEqual([f['fill_quantity'] for f in b['fills']], [3, 2])
        self.assertLessEqual(10, int(engine.books[IID]['capacity']))
        total = sum(int(f['fill_quantity']) for o in (a, b) for f in o['fills'])
        self.assertEqual(total, 10)

    def test_no_look_ahead_an_event_at_the_submission_instant_does_not_exist_for_the_order(self):
        events = stream(*THIN)
        engine = run(engine_with(order(at_s=5)), events)
        self.assertEqual(engine.orders['O1']['fills'][0]['fill_time'], T0 + 10 * S)


class TerminalConditionTests(unittest.TestCase):
    def test_expiry_without_fill(self):
        engine = run(engine_with(order(), time_in_force='GTD', time_to_live_ns=2 * S), stream(*THIN))
        o = engine.orders['O1']
        self.assertEqual((o['state'], o['terminal_reason'], o['filled_quantity']), ('EXPIRED', 'TIME_IN_FORCE_EXPIRED', '0'))

    def test_gtd_scenario_expires_before_the_day_scenario(self):
        events = stream(*((5 * k, 54.7, 715_000 + 100 * k) for k in range(40)))  # 100 shares every 5 s for 195 s
        both = fm.compare(events, [order(quantity=50)], policy=POLICY, session_close_ns=CLOSE)['scenarios']
        day, gtd = both['ALT-A-PERSIST-DAY']['orders'][0], both['ALT-B-PERSIST-GTD-120S']['orders'][0]
        self.assertEqual((gtd['state'], gtd['terminal_reason']), ('EXPIRED', 'TIME_IN_FORCE_EXPIRED'))
        self.assertLess(Decimal(gtd['filled_quantity']), Decimal(day['filled_quantity']))
        self.assertEqual(both['BASELINE']['orders'][0]['filled_quantity'], '1')

    def test_cancellation_after_a_partial_fill_keeps_the_fill(self):
        events = stream(*THIN)
        engine = run(engine_with(order()), events[:3])
        engine.cancel('O1', at_ns=T0 + 11 * S)
        run(engine, events[3:])
        o = engine.orders['O1']
        self.assertEqual((o['state'], o['filled_quantity'], len(o['fills'])), ('CANCELLED', '4', 2))

    def test_market_close_expires_the_remainder(self):
        engine = run(engine_with(order(), session_close_ns=T0 + 12 * S), stream(*THIN))
        o = engine.orders['O1']
        self.assertEqual((o['state'], o['terminal_reason'], o['filled_quantity']), ('EXPIRED', 'SESSION_CLOSE', '4'))

    def test_a_source_generation_change_cancels(self):
        events = stream(*THIN)
        events[3]['provider_generation'] = 2
        o = run(engine_with(order()), events).orders['O1']
        self.assertEqual((o['state'], o['terminal_reason'], o['filled_quantity']), ('CANCELLED', 'SOURCE_GENERATION_CHANGED', '4'))

    def test_stale_evidence_cancels(self):
        events = stream((0, 54.72, 715_000), (5, 54.70, 715_150), (40, 54.70, 716_000))
        o = run(engine_with(order(), max_event_gap_ns=15 * S), events).orders['O1']
        self.assertEqual((o['state'], o['terminal_reason'], o['filled_quantity']), ('CANCELLED', 'EVIDENCE_STALE', '1'))

    def test_invalid_or_degraded_events_are_skipped_and_counted(self):
        events = stream(*THIN)
        events[2]['low'] = '0'
        events[3]['quality'] = 'DEGRADED'
        o = run(engine_with(order()), events).orders['O1']
        self.assertEqual(o['events_skipped'], dict(EVENT_PRICE_INVALID=1, EVENT_QUALITY_NOT_PASS=1))
        # Their volume still passed: the capacity they offered is lost, never banked for a later event.
        self.assertEqual([f['fill_quantity'] for f in o['fills']], [1, 3])

    def test_unsupported_assumptions_are_refused(self):
        with self.assertRaises(fm.UnsupportedAssumption):
            fm.order_terms(**order(), session_close_ns=CLOSE, time_in_force='DAY', order_type='LIMIT')
        with self.assertRaises(fm.UnsupportedAssumption):
            fm.order_terms(**order(), session_close_ns=CLOSE, time_in_force='GTC')
        with self.assertRaises(ValueError):
            fm.order_terms(**order(), session_close_ns=CLOSE, time_in_force='GTD')


class LedgerAndRecoveryTests(unittest.TestCase):
    def test_duplicate_event_replay_changes_nothing(self):
        events = stream(*THIN)
        engine = run(engine_with(order()), events)
        before = engine.state()
        self.assertTrue(all(engine.on_event(e)['duplicate'] for e in events))
        self.assertEqual(engine.state(), before)

    def test_ledger_writes_are_idempotent(self):
        account = fm.ResearchAccount(cash_minor=10_000_000, policy=POLICY)
        fill = dict(fill_id='RF-1', instrument_id=IID, side='BUY', fill_quantity=3, price='255.21')
        self.assertTrue(account.apply_fill(fill, first_fill_of_order=True))
        self.assertFalse(account.apply_fill(fill, first_fill_of_order=True))
        self.assertEqual(account.cash, Decimal(10_000_000 - 3 * 25_521))

    def test_restart_recovery_resumes_exactly(self):
        events = stream(*THIN)
        straight = run(engine_with(order('A', quantity=5, at_s=1), order('B')), events)
        first = run(engine_with(order('A', quantity=5, at_s=1), order('B')), events[:2])
        resumed = fm.PersistentOrderSimulator.from_state(json.loads(json.dumps(first.state())), policy=POLICY)
        run(resumed, events)  # replaying the already-applied prefix as well, as a restarted reader would
        self.assertEqual(resumed.state(), straight.state())

    def test_short_sale_and_cover_accounting(self):
        account = fm.ResearchAccount(cash_minor=10_000_000, policy=POLICY)
        account.apply_fill(dict(fill_id='S', instrument_id=IID, side='SELL', fill_quantity=4, price='54.70'), first_fill_of_order=True)
        self.assertEqual((account.cash, account.positions[IID]['quantity']), (Decimal(10_000_000 + 21_880), Decimal(-4)))
        self.assertEqual(account.short_reserve_minor({IID: '54.70'}), Decimal(32_820))  # 150% of $218.80
        account.apply_fill(dict(fill_id='C', instrument_id=IID, side='BUY', fill_quantity=4, price='54.52'), first_fill_of_order=True)
        self.assertEqual((account.realized, account.positions[IID]['quantity'], account.cash), (Decimal(72), Decimal(0), Decimal(10_000_072)))

    def test_fees_are_charged_once_per_order_and_commission_per_unit(self):
        policy = dict(POLICY, commission_minor_per_share=1, fee_minor_per_order=100)
        engine = run(engine_with(order(), policy=policy), stream(*THIN))
        self.assertEqual((engine.account.commission, engine.account.fees), (Decimal(11), Decimal(100)))
        proceeds = sum(int(f['fill_quantity']) * int(Decimal(f['price']) * 100) for f in engine.orders['O1']['fills'])
        self.assertEqual(engine.account.cash, Decimal(10_000_000 + proceeds - 11 - 100))


class CryptoLotTests(unittest.TestCase):
    PAIR = dict(instrument_id=IID, instrument_kind='CRYPTO_PAIR', quantity_step='0.1', minimum_quantity='2', tick_size='0.01',
                price_scale=100)

    def test_a_fractional_fill_never_strands_a_remainder_below_the_venue_minimum(self):
        engine = fm.PersistentOrderSimulator(policy=POLICY)
        engine.submit(fm.order_terms(**order(instrument=self.PAIR, quantity='5'), session_close_ns=CLOSE, time_in_force='DAY'))
        # Capacity 4.5 would leave 0.5 < 2: the fill is reduced to 3.0 so 2.0 remains.
        events = stream((0, 54.72, 715_000), (5, 54.70, 715_450))
        run(engine, events)
        o = engine.orders['O1']
        self.assertEqual((o['filled_quantity'], o['remaining_quantity']), ('3.0', '2.0'))


if __name__ == '__main__':
    unittest.main()
