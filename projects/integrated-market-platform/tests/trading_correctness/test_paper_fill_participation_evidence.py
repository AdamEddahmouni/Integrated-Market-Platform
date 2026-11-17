"""Paper fills record the liquidity they were sized against (founder approval 2026-11-03, sizing audit EX-2).

SOFTWARE_CONTROLLED: fixture Moomoo pushes through the production admission engine, execution buffer, ledger and
bar-conservative simulator. Before this, a fill kept no trace of its bar: BFAM's 1-of-18 fill on 11-02 could not be
told apart from a quiet minute or a buffer shorter than the 60 s window, and no larger size could be evaluated.
"""
from __future__ import annotations

import json
import unittest
from decimal import Decimal

from market_platform_foundation.execution.simulator import BarConservativeSimulator
from market_platform_foundation.risk.policy import DEFAULT_RISK_POLICY
from tests.trading_correctness.test_paper_equity_live_fill_truth import S, bars, buffer_of, execute, push
from tools.sizing_research import scenarios as sr


class WindowSpanTests(unittest.TestCase):
    def test_a_short_buffer_records_the_span_its_volume_covers(self):
        buffer = buffer_of(push(0, last=54.72, volume=715_000), push(5, last=54.70, volume=715_150))
        first, second = (b['bar_payload'] for b in bars(buffer))
        self.assertEqual((first['volume'], first['volume_window_ns']), (0, None))  # no earlier count: no evidence
        self.assertEqual((second['volume'], second['volume_window_ns']), (150, 5 * S))

    def test_the_span_never_exceeds_the_trailing_window(self):
        buffer = buffer_of(push(0, last=10, volume=1_000), push(30, last=10, volume=1_300), push(70, last=10, volume=1_900))
        last = bars(buffer)[-1]['bar_payload']
        self.assertEqual((last['volume'], last['volume_window_ns']), (600, 40 * S))  # the 0 s count left the window

    def test_a_volume_reset_has_no_span(self):
        buffer = buffer_of(push(0, last=10, volume=5_000), push(10, last=10, volume=200))
        self.assertIsNone(bars(buffer)[-1]['bar_payload']['volume_window_ns'])


class OrderAndFillEvidenceTests(unittest.TestCase):
    def test_a_partial_fill_records_bar_volume_capacity_and_span(self):
        buffer = buffer_of(push(0, last=54.72, volume=715_000), push(5, last=54.70, volume=715_150))
        _decision, order, fill = execute(buffer, quantity=18, created_s=2, side='SELL')
        expected = dict(bar_available_time=fill['fill_time'], bar_volume=150, eligible_quantity=1, participation_cap='1/100',
                        previously_allocated=0, volume_basis='VENUE_TRADED_VOLUME_60S', volume_window_ns=5 * S)
        self.assertEqual(order['state'], 'PARTIALLY_FILLED')
        self.assertEqual(order['participation_evidence'], expected)
        self.assertEqual(fill['participation_evidence'], expected)
        json.dumps([order, fill])  # ledger payloads stay plain JSON

    def test_an_order_with_no_eligible_volume_still_records_why(self):
        buffer = buffer_of(push(0, last=54.72, volume=715_000), push(5, last=54.70, volume=715_050))
        _decision, order, fill = execute(buffer, quantity=18, created_s=2, side='SELL')
        self.assertIsNone(fill)
        self.assertEqual(order['reason_codes'], ['SIM_NO_ELIGIBLE_VOLUME'])
        self.assertEqual((order['participation_evidence']['bar_volume'], order['participation_evidence']['eligible_quantity']), (50, 0))

    def test_evidence_is_never_part_of_the_fill_identity(self):
        def simulate(window):
            bar = dict(available_time=1000, bar_payload=dict(high='54.77', low='54.70', volume=150, volume_window_ns=window))
            intent = dict(created_time=500, direction='short', instrument_id='BFAM', intent_id='i', execution_mode='INTERNAL_SIMULATION')
            return BarConservativeSimulator(policy=DEFAULT_RISK_POLICY).simulate(
                intent=intent, risk_decision=dict(approved_quantity=18, decision='APPROVE'), bars=[bar])
        (order_a, fill_a), (order_b, fill_b) = simulate(5 * S), simulate(60 * S)
        self.assertEqual((order_a['order_id'], fill_a['fill_id']), (order_b['order_id'], fill_b['fill_id']))
        self.assertNotEqual(fill_a['participation_evidence'], fill_b['participation_evidence'])

    def test_a_second_order_on_the_same_bar_records_what_the_first_consumed(self):
        sim = BarConservativeSimulator(policy=DEFAULT_RISK_POLICY)
        bar = dict(available_time=1000, bar_payload=dict(high='10.01', low='10.00', volume=500))
        for n, expected_prior in ((1, 0), (2, 3)):
            intent = dict(created_time=500, direction='long', instrument_id='X', intent_id=f'i{n}', execution_mode='INTERNAL_SIMULATION')
            order, _fill = sim.simulate(intent=intent, risk_decision=dict(approved_quantity=3, decision='APPROVE'), bars=[bar])
            self.assertEqual(order['participation_evidence']['previously_allocated'], expected_prior)
            self.assertEqual(order['participation_evidence']['eligible_quantity'], 5)


class ScenarioToolUsesRecordedCapacityTests(unittest.TestCase):
    def test_a_full_fill_with_recorded_capacity_is_evaluated_exactly_at_any_size(self):
        buffer = buffer_of(push(0, last=255.0, volume=294_000), push(30, last=255.2, volume=295_200))
        _decision, order, fill = execute(buffer, quantity=3, created_s=10)
        self.assertEqual(order['state'], 'FILLED')
        ledger_order = dict(order, fills=[fill], intent=dict(instrument=dict(instrument_kind='TRADABLE_SECURITY')))
        bound = sr.capacity_bound(ledger_order)
        self.assertEqual((bound['kind'], bound['capacity']), ('RECORDED', Decimal(12)))  # 1,200 shares x 1/100
        self.assertEqual(sr.credited_fill(bound, Decimal(19)), (Decimal(12), Decimal(0)))  # no unverified remainder
        self.assertEqual(sr.credited_fill(bound, Decimal(7)), (Decimal(7), Decimal(0)))


if __name__ == '__main__':
    unittest.main()
