"""Sizing research scenarios (founder Assignment B, 2026-11-03). SOFTWARE_CONTROLLED; synthetic fixtures only.

The tool must reproduce the baseline 1% NAV sizing exactly, never let a larger fraction pass any other cap, never
credit a fill the baseline evidence does not support, and stay isolated, reproducible and free of look-ahead.
"""
from __future__ import annotations

import copy
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from market_platform_foundation.execution.simulator import BarConservativeSimulator
from market_platform_foundation.market_data.execution_event_buffer import LIVE_L1_BAR_CONSTRUCTION
from market_platform_foundation.risk.policy import DEFAULT_RISK_POLICY
from tools.sizing_research import scenarios as sr

T0 = 1_793_640_000_000_000_000  # 2026-11-02T17:20:00Z
RISK = dict(allow_entries=True, allow_exits=True, allow_long=True, allow_short=True, allowed_universes=['US_EQUITIES', 'CRYPTO'],
            assumed_adverse_move_bps=200, max_aggregate_exposure_minor=7_500_000, max_daily_loss_minor=200_000,
            max_hold_sessions=5, max_open_positions=15, max_overnight_exposure_minor=2_500_000, max_overnight_positions=5,
            max_per_trade_risk_minor=50_000, max_position_notional_minor=500_000, order_types=['MARKET'])
POLICY = dict(policy_id='PAP-test', ledger_risk_policy_id='LRP-test', initial_capital_minor=10_000_000, risk=RISK)
EXPERIMENT = dict(experiment=dict(
    risk_limits=dict(max_open_orders=3, max_order_shares=100, max_position_shares=500,
                     short_terms=dict(short_initial_margin_bps=5000, short_borrow_fee_bps_per_year=50),
                     crypto_short_terms=dict(crypto_short_initial_margin_bps=10000),
                     crypto_notional_caps=dict(crypto_caps_version='paper-crypto-notional-caps/1.0.0',
                                               crypto_max_order_notional_minor=500_000, crypto_max_position_notional_minor=500_000)),
    cost_policy=dict(commission_minor_per_share=0, fee_minor_per_order=0, participation_cap_numerator=1,
                     participation_cap_denominator=100)), valuation={})
EQUITY = dict(asset_class='EQUITY', instrument_kind='TRADABLE_SECURITY', lot_size=1, contract_multiplier='1')
ZBCN = dict(asset_class='CRYPTO', instrument_kind='CRYPTO_PAIR', price_scale=1_000_000, quantity_step='0.00001',
            minimum_quantity='2000', minimum_notional='0.5', contract_multiplier='1', tick_size='0.000001', currency='USD',
            venue='KRAKEN')


def iso(ns):
    return sr._iso(ns)


def decision(did, iid, price, direction='SHORT', at=T0):
    return dict(decision_id=did, instrument_id=iid, action_state='ENTER', direction=direction, decision_time=iso(at),
                valid_until=iso(at + 60_000_000_000), rationale='fixture', model_proposal={},
                instrument=dict(symbol=iid), reference_quote=dict(source_value=price, as_of=iso(at)))


def state(cash=10_000_770, positions=None):
    return dict(t=T0, cash=cash, realized=0, positions=positions or {})


def size(fraction, price, *, iid='BFAM', st=None, instrument=None, direction='SHORT'):
    ledger_policy = sr.ledger_policy_from_experiment(EXPERIMENT)
    return sr.size_intent(Decimal(fraction), decision=decision('AD-x', iid, price, direction), instrument=instrument,
                          state=st or state(), at_ns=T0 + 5_000_000_000, automation_policy=POLICY, ledger_policy=ledger_policy)


class Capture:
    """A minimal captured evidence file: one automation entry with its ledger order, fill and EOD exit."""

    def __init__(self):
        self.events, self.intents, self.decisions = [], [], []
        self.event('PaperAccountCreated', T0 - 10**12, initial_cash_minor=10_000_000)

    def event(self, kind, at, **payload):
        self.events.append(dict(event_type=kind, event_time=at, sequence=len(self.events), payload_json=payload))

    def entry(self, iid, price, *, approved, filled, fill_price, direction='short', at, exit_price=None, construction=True,
              reasons=(), automation=91, cash_after=None):
        n = len(self.intents)
        aid, did, lid, oid = f'PAI-{n}', f'AD-{n}', f'LI-{n}', f'O-{n}'
        side = 'SELL' if direction == 'short' else 'BUY'
        self.decisions.append(dict(id=did, payload=decision(did, iid, price, direction.upper(), at - 5_000_000_000)))
        self.intents.append(dict(state='SUBMITTED', payload=dict(
            intent_id=aid, decision_id=did, action='ENTER', instrument_id=iid, side=side, created_at=iso(at - 4_000_000_000),
            sizing=dict(quantity=automation, binding='PRETRADE_RISK_ENGINE', bounds={}), reason_codes=[])))
        self.event('OrderIntentCreated', at, intent=dict(intent_id=lid, client_order_id=aid, created_time=at, desired_quantity=approved,
                                                          instrument=dict(EQUITY, instrument_id=iid), side=side, direction=direction))
        state_ = 'FILLED' if filled == approved else ('PARTIALLY_FILLED' if filled else 'REJECTED')
        self.event('OrderSubmitted', at + 1, order=dict(order_id=oid, intent_id=lid, direction=direction, submitted_quantity=approved,
                                                         state=state_, reason_codes=list(reasons)))
        if filled:
            fill = dict(fill_id=f'F-{n}', order_id=oid, instrument_id=iid, fill_quantity=filled, fill_price_minor=fill_price)
            if construction:
                fill['bar_construction'] = LIVE_L1_BAR_CONSTRUCTION
            self.event('FillRecorded', at + 2, fill=fill)
            signed = -filled if direction == 'short' else filled
            cash = cash_after if cash_after is not None else 10_000_000 - signed * fill_price
            self.event('PositionChanged', at + 3, fill_id=f'F-{n}', instrument_id=iid, position_shares=signed, cash_minor=cash,
                       realized_pnl_minor=0)
            if exit_price is not None:
                xi, xo = f'LX-{n}', f'OX-{n}'
                exit_side, exit_dir = ('BUY', 'long') if direction == 'short' else ('SELL', 'short')
                self.event('OrderIntentCreated', at + 10**12, intent=dict(intent_id=xi, client_order_id=f'PAI-EOD-{n}', created_time=at + 10**12,
                                                                          desired_quantity=filled, instrument=dict(EQUITY, instrument_id=iid),
                                                                          side=exit_side, direction=exit_dir))
                self.event('OrderSubmitted', at + 10**12 + 1, order=dict(order_id=xo, intent_id=xi, direction=exit_dir,
                                                                          submitted_quantity=filled, state='FILLED', reason_codes=[]))
                self.event('FillRecorded', at + 10**12 + 2, fill=dict(fill_id=f'FX-{n}', order_id=xo, instrument_id=iid, fill_quantity=filled,
                                                                       fill_price_minor=exit_price, bar_construction=LIVE_L1_BAR_CONSTRUCTION))
                gain = (fill_price - exit_price) * filled * (1 if direction == 'short' else -1)
                self.event('PositionChanged', at + 10**12 + 3, fill_id=f'FX-{n}', instrument_id=iid, position_shares=0,
                           cash_minor=10_000_000 + gain, realized_pnl_minor=gain)

    def evidence(self):
        return dict(ledger=self.events, intents=self.intents, decisions=self.decisions, policies=[dict(payload=POLICY)],
                    experiment=EXPERIMENT)


class BaselineSizingTests(unittest.TestCase):
    def test_baseline_reproduces_bfam_and_larger_fractions_stop_at_every_other_cap(self):
        # BFAM 2026-11-02: $100,007.70 flat, quote 54.745 -> automation 91 ($5,000 cap), BUILD 22 1% NAV -> 18.
        quantities = {f: size(f, 54.745) for f in ('0.01', '0.02', '0.03', '0.05', '0.10')}
        self.assertEqual(quantities['0.01']['automation_quantity'], 91)
        self.assertEqual(quantities['0.01']['automation_binding'], 'MAX_POSITION_NOTIONAL')
        self.assertEqual([quantities[f]['approved_quantity'] for f in ('0.01', '0.02', '0.03', '0.05')], [18, 36, 54, 91])
        # 10% NAV would target $10,000; the owner's $5,000 position cap still binds (allocation is a ceiling).
        self.assertEqual(quantities['0.10']['approved_quantity'], 91)

    def test_cheap_share_order_cap_binds_before_any_fraction(self):
        for fraction in ('0.01', '0.05'):
            sized = size(fraction, 3.77, iid='SION', direction='LONG')
            self.assertEqual(sized['automation_binding'], 'PAPER_ACCOUNT_MAX_ORDER_SHARES')
            self.assertEqual(sized['approved_quantity'], 100)
            self.assertIn('MAX_TRADE_NOTIONAL', sized['capped_by'])

    def test_high_price_share_is_refused_until_the_fraction_covers_one_share(self):
        # AZO 2026-11-02 at $3,232.94: 1-3% NAV cannot buy one share (ALLOCATION_QUANTITY_INVALID); 5% buys one.
        self.assertEqual(size('0.01', 3232.94, iid='AZO', direction='LONG')['risk_decision'], 'GATE_REFUSED')
        self.assertEqual(size('0.03', 3232.94, iid='AZO', direction='LONG')['approved_quantity'], 0)
        self.assertEqual(size('0.05', 3232.94, iid='AZO', direction='LONG')['approved_quantity'], 1)

    def test_aggregate_exposure_still_binds_at_five_percent(self):
        held = dict(H=dict(quantity=Decimal(100), mark_minor=74_500, instrument=dict(EQUITY)))
        sized = size('0.05', 54.745, st=state(cash=10_000_770 - 7_450_000, positions=held), direction='LONG')
        self.assertEqual(sized['automation_binding'], 'MAX_AGGREGATE_EXPOSURE')  # $75,000 - $74,500 -> 9 shares
        self.assertEqual(sized['automation_quantity'], 9)
        self.assertEqual(sized['approved_quantity'], 9)

    def test_short_reserve_is_the_ledger_formula(self):
        positions = dict(BFAM=dict(quantity=Decimal(-1), mark_minor=5470, instrument=dict(EQUITY)),
                         STLD=dict(quantity=Decimal(3), mark_minor=25521, instrument=dict(EQUITY)))
        self.assertEqual(sr.short_reserve_minor(positions, sr.ledger_policy_from_experiment(EXPERIMENT)), 8205)  # 150% of $54.70

    def test_subcent_pair_is_priced_at_one_ledger_cent_by_build22(self):
        """Characterizes demonstrated defect SZ-1: BUILD 22 rounds a crypto price UP to the ledger cent.

        ZBCN/USD at $0.001909 is sized as if it cost $0.01, so the 1% NAV target ($1,000) buys 100,007 units worth
        $190.91 (0.19% NAV). Conservative (smaller, never larger), unfixed by founder decision pending; a fix flips this."""
        sized = size('0.01', 0.001909, iid='XA01:B32D', instrument=dict(ZBCN, instrument_id='XA01:B32D'))
        self.assertEqual(sized['build22_price_minor'], 1)
        self.assertEqual(sized['approved_quantity'], Decimal('100007'))
        true_notional = sized['approved_quantity'] * Decimal('0.001909')
        self.assertLess(true_notional, Decimal('200'))


class ExecutionBoundTests(unittest.TestCase):
    """The capacity rule is checked against the real simulator, which is the only fill authority."""

    def simulate(self, approved, volume, *, recorded=False):
        """A ledger-shaped order. By default as recorded before 2026-11-03 (no ``participation_evidence``)."""
        sim = BarConservativeSimulator(policy=DEFAULT_RISK_POLICY)
        intent = dict(created_time=500, direction='short', instrument_id='BFAM', intent_id='i', execution_mode='INTERNAL_SIMULATION')
        bars = [dict(available_time=1000, bar_payload=dict(high='54.77', low='54.70', volume=volume))]
        order, fill = sim.simulate(intent=intent, risk_decision=dict(approved_quantity=approved, decision='APPROVE'), bars=bars)
        if not recorded:
            order.pop('participation_evidence', None)
        filled = fill['fill_quantity'] if fill else 0
        fills = [dict(fill_quantity=filled, bar_construction=LIVE_L1_BAR_CONSTRUCTION)] if filled else []
        return dict(order, submitted_quantity=approved, fills=fills, intent=dict(instrument=dict(EQUITY))), int(filled)

    def test_credited_fill_never_exceeds_what_the_simulator_would_fill(self):
        for volume, recorded in ((v, r) for v in (0, 99, 100, 199, 450, 1800, 5000) for r in (False, True)):
            for baseline, larger in ((18, 36), (18, 91), (3, 19), (100, 100)):
                order, _ = self.simulate(baseline, volume, recorded=recorded)
                bound = sr.capacity_bound(order)
                supported, extra = sr.credited_fill(bound, Decimal(larger))
                _, actual = self.simulate(larger, volume)
                self.assertLessEqual(supported, actual, (volume, baseline, larger))
                if bound['kind'] in ('EXACT', 'NONE_AT_BASELINE', 'RECORDED'):
                    self.assertEqual(supported, actual, (volume, baseline, larger))  # fully determined by the baseline
                    self.assertEqual(extra, 0)
                self.assertEqual(supported + extra, Decimal(larger) if bound['kind'] == 'AT_LEAST' else supported)

    def test_bfam_partial_fill_is_exact_capacity(self):
        order, filled = self.simulate(18, 150)  # 150 shares in the window, 1/100 participation -> 1 share
        self.assertEqual(filled, 1)
        self.assertEqual(sr.capacity_bound(order), dict(kind='EXACT', capacity=Decimal(1)))
        self.assertEqual(sr.credited_fill(sr.capacity_bound(order), Decimal(91)), (Decimal(1), Decimal(0)))

    def test_pre_fill_truth_and_missing_bar_are_never_credited(self):
        order, _ = self.simulate(100, 10_000)
        order['fills'][0].pop('bar_construction')
        self.assertEqual(sr.credited_fill(sr.capacity_bound(order), Decimal(100))[0], 0)
        no_bar = dict(order, fills=[], reason_codes=['SIM_NO_POST_SIGNAL_BAR'])
        self.assertEqual(sr.credited_fill(sr.capacity_bound(no_bar), Decimal(100)), (Decimal(0), Decimal(0)))


class EvaluationTests(unittest.TestCase):
    def capture(self):
        c = Capture()
        c.entry('BFAM', 54.745, approved=18, filled=1, fill_price=5470, at=T0 + 10_000_000_000, exit_price=5452, cash_after=10_005_470)
        return c

    def test_baseline_reproduces_and_scenarios_credit_only_supported_fills(self):
        evidence = self.capture().evidence()
        base = sr.evaluate(evidence, scenario_id='B', fraction='0.01')
        five = sr.evaluate(evidence, scenario_id='C', fraction='0.05')
        self.assertTrue(base['reproduction']['reproduced'], base['reproduction'])
        self.assertEqual(Decimal(base['rows'][0]['approved_quantity']), 18)  # rows are wire-encoded
        self.assertEqual(Decimal(five['rows'][0]['approved_quantity']), 91)
        self.assertEqual(five['totals']['filled_notional_supported_minor'], base['totals']['filled_notional_supported_minor'])
        self.assertEqual(five['totals']['realized_pnl_supported_minor'], '18.00')  # 1 share x ($54.70 - $54.52)

    def test_policy_and_evidence_are_not_mutated_and_runs_are_reproducible(self):
        evidence = self.capture().evidence()
        before = copy.deepcopy(evidence)
        first = sr.evaluate(evidence, scenario_id='C', fraction='0.05')
        second = sr.evaluate(evidence, scenario_id='C', fraction='0.05')
        self.assertEqual(evidence, before)
        self.assertEqual(json.dumps(first, sort_keys=True, default=str), json.dumps(second, sort_keys=True, default=str))

    def test_missing_decision_fails_visibly(self):
        evidence = self.capture().evidence()
        evidence['decisions'] = []
        with self.assertRaises(sr.EvidenceError):
            sr.evaluate(evidence, scenario_id='B', fraction='0.01')

    def test_irreproducible_baseline_is_reported_not_hidden(self):
        evidence = self.capture().evidence()
        evidence['ledger'][1]['payload_json']['intent']['desired_quantity'] = 17  # flat account: no calibration allowed
        result = sr.evaluate(evidence, scenario_id='B', fraction='0.01')
        self.assertFalse(result['reproduction']['reproduced'])

    def test_state_before_excludes_a_fill_at_the_same_instant(self):
        replay = sr.replay_ledger(self.capture().evidence()['ledger'])
        fill_time = replay['states'][1]['t']
        self.assertEqual(sr.state_before(replay, fill_time)['positions'], {})
        self.assertIn('BFAM', sr.state_before(replay, fill_time + 1)['positions'])

    def test_cli_writes_versioned_specs_and_refuses_the_serving_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            capture = root / 'capture.json'
            capture.write_text(json.dumps({k: v for k, v in self.capture().evidence().items() if k != 'experiment'}), encoding='utf-8')
            experiment = root / 'experiment.json'
            experiment.write_text(json.dumps(EXPERIMENT), encoding='utf-8')
            source = root / 'source'
            for rel in sr.SIZING_SOURCES:
                (source / rel).parent.mkdir(parents=True, exist_ok=True)
                (source / rel).write_text(rel, encoding='utf-8')
            args = ['--capture', str(capture), '--experiment', str(experiment), '--source-root', str(source), '--source-revision', 'abc']
            with self.assertRaises(SystemExit):
                sr.main(args + ['--out', str(root / 'state-normal' / 'x')])
            self.assertEqual(sr.main(args + ['--out', str(root / 'a')]), 0)
            self.assertEqual(sr.main(args + ['--out', str(root / 'b')]), 0)
            for name in ('BASELINE-1PCT-NAV.spec.json', 'ALT-C-5PCT-NAV.result.json', 'MANIFEST.json'):
                self.assertEqual((root / 'a' / name).read_bytes(), (root / 'b' / name).read_bytes(), name)
            spec = json.loads((root / 'a' / 'ALT-C-5PCT-NAV.spec.json').read_text(encoding='utf-8'))
            self.assertEqual(spec['label'], sr.LABEL)
            self.assertEqual(spec['allocation_rule']['value'], '0.05')
            self.assertEqual(spec['baseline_policy_ref']['build22_trade_fraction_nav'], '0.01')


if __name__ == '__main__':
    unittest.main()
