"""Founder decisions 1, 3 and 4 (2026-11-03): explicit entry sizing, native crypto sizing price, minimum-lot eligibility.

SOFTWARE_CONTROLLED. The production BUILD 22 policy builder, sizing, pre-trade engine and ``ScreenerActionService``
are used; the Paper ledger is a minimal in-memory stand-in with the projection methods BUILD 22 reads (cash, positions,
orders). These tests prove software behaviour only.
"""
from __future__ import annotations

import json
import random
import unittest
from decimal import Decimal
from types import SimpleNamespace

from market_platform_foundation.canonical import canonical_bytes, sha256_bytes
from market_platform_foundation.intelligence.contracts.common import IntelligenceScope, QualitySummary
from market_platform_foundation.intelligence.contracts.opportunity import OpportunityV1
from market_platform_foundation.intelligence.execution.identity import execution_policy_identity_payload
from market_platform_foundation.intelligence.execution.policy import build_execution_policy
from market_platform_foundation.intelligence.execution.serialization import (
    execution_policy_v1_from_dict, execution_policy_v1_to_dict,
)
from market_platform_foundation.intelligence.execution.sizing import size_fixed_fraction_nav_with_caps
from market_platform_foundation.intelligence.execution.snapshot import build_portfolio_snapshot, rescale_portfolio_snapshot
from market_platform_foundation.intelligence.execution.types import ExecutionPolicyV1, PaperPositionSnapshot
from market_platform_foundation.intelligence.persistence.memory import InMemoryIntelligenceRepository
from market_platform_foundation.paper.experiment import build_experiment_policy
from market_platform_foundation.risk.policy import (
    CRYPTO_SIZING_PRICE_VERSION, ENTRY_SIZING_VERSION, build_risk_policy, entry_sizing_terms,
)
from market_platform_foundation.ui_api.paper_experiment import experiment_view
from market_platform_foundation.ui_api.screener_action import ScreenerActionService

NOW = 1791208800.0
CAPS = dict(crypto_max_order_notional_minor=500_000, crypto_max_position_notional_minor=500_000)
# The serving account's frozen risk policy (experiment PPE-83027EB3..., created 2026-10-28), as recorded in
# D:\IMP\sizing-audit-20261103\evidence\experiment-current-20261103T183324Z.json.
PRODUCTION_RISK_POLICY_ID = '23D375E2FA546ECDF17B8FDA5C2128273611BA03DE5AA66F38139250DE013983'
ZBCN = dict(instrument_id='XA01:ZBCN', asset_class='CRYPTO', instrument_kind='CRYPTO_PAIR', price_scale=1_000_000,
            quantity_step='0.00001', minimum_quantity='2000', minimum_notional='0.5', contract_multiplier='1',
            tick_size='0.000001', currency='USD', venue='KRAKEN')


def production_policy(**extra):
    return build_experiment_policy(allow_short=True, crypto_caps=CAPS, allow_crypto_short=True, **extra)


class FakeLedger:
    """The projections BUILD 22 reads from a Paper ledger, nothing else."""
    data_mode = 'LIVE_OBSERVATIONAL'

    def __init__(self, policy, *, cash=10_000_770, positions=()):
        self.policy, self.cash, self.positions = policy, cash, list(positions)

    def allows_short(self):
        return bool(self.policy.get('allow_short'))

    def project_account(self):
        return dict(cash_minor=self.cash, realized_pnl_minor=0, reserved_cash_minor=0, currency='USD',
                    paper_account_id='ACCOUNT', session_id='SESSION')

    def project_positions(self):
        return list(self.positions)

    def project_orders(self):
        return []

    def _primary_instrument_id(self):
        return 'PORTFOLIO'

    def position_shares_for(self, instrument_id):
        return sum(p['quantity'] for p in self.positions if p['instrument_id'] == instrument_id)


def service(policy, **ledger):
    store = SimpleNamespace(paper_ledger=FakeLedger(policy, **ledger), strategy_repository=InMemoryIntelligenceRepository())
    for side in ('LONG', 'SHORT'):
        store.strategy_repository.put_opportunity(OpportunityV1('governed-' + side, '1', IntelligenceScope(('X',)), int((NOW - 1) * 1e9),
                                                                QualitySummary('GOOD'), side=side, valid_until_ns=int((NOW + 60) * 1e9)))
    return ScreenerActionService(store, repository=object(), clock=lambda: NOW)


def record(instrument_id, price, *, universe='US_EQUITIES', direction='LONG'):
    return dict(decision_id='AD-' + instrument_id, action_state='ENTER', instrument_id=instrument_id, direction=direction,
                opportunity_id='governed-' + direction, instrument=dict(universe=universe, symbol=instrument_id.split(':')[-1]),
                reference_quote=dict(source_value=price, as_of='2026-10-04T11:59:59Z'), evidence_snapshot={})


class ExplicitEntrySizingTests(unittest.TestCase):
    """Decision 1: the 1% target is explicit and versioned; the active account keeps its exact legacy identity."""

    def test_active_account_policy_bytes_and_identity_are_unchanged(self):
        policy = production_policy()
        self.assertEqual(policy['risk_policy_identity_hash'], PRODUCTION_RISK_POLICY_ID)
        self.assertFalse({'entry_sizing_version', 'entry_target_nav_bps', 'crypto_sizing_price_version'} & set(policy))
        terms = entry_sizing_terms(policy)
        self.assertEqual((terms['entry_target_nav_bps'], terms['source'], terms['explicit'], terms['is_loss_limit']),
                         (100, 'LEGACY_CODE_DEFAULT', False, False))
        self.assertEqual(terms['crypto_sizing_price'], 'LEDGER_MINOR_UNIT_CEILING')

    def test_writing_the_target_down_is_a_new_versioned_identity(self):
        explicit = production_policy(entry_target_nav_bps=100)
        self.assertEqual((explicit['entry_sizing_version'], explicit['entry_target_nav_bps']), (ENTRY_SIZING_VERSION, 100))
        self.assertNotEqual(explicit['risk_policy_identity_hash'], PRODUCTION_RISK_POLICY_ID)
        body = {k: v for k, v in explicit.items() if k != 'risk_policy_identity_hash'}
        self.assertEqual(sha256_bytes(canonical_bytes(json.loads(json.dumps(body)))), explicit['risk_policy_identity_hash'])
        terms = entry_sizing_terms(explicit)
        self.assertEqual((terms['source'], terms['explicit'], terms['semantics']),
                         ('ACCOUNT_RISK_POLICY', True, 'TARGET_INITIAL_ENTRY_NOTIONAL_FRACTION_OF_EQUITY'))

    def test_invalid_or_partial_terms_are_refused(self):
        for value in (0, 10_001, -1, True, 1.0, '100'):
            with self.assertRaises(ValueError, msg=repr(value)):
                build_risk_policy(entry_target_nav_bps=value)
        base = build_risk_policy()
        for broken in (dict(base, entry_target_nav_bps=100), dict(base, entry_sizing_version='paper-entry-sizing/9.9.9', entry_target_nav_bps=100),
                       dict(base, entry_sizing_version=ENTRY_SIZING_VERSION), dict(base, crypto_sizing_price_version='other/1')):
            with self.assertRaises(ValueError):
                entry_sizing_terms(broken)
        with self.assertRaises(ValueError):
            build_risk_policy(crypto_native_price_sizing='yes')

    def test_legacy_execution_policy_identity_and_wire_are_byte_identical(self):
        legacy = build_execution_policy()
        payload = execution_policy_identity_payload(legacy)
        self.assertNotIn('trade_fraction_nav_bps', payload)
        self.assertNotIn('trade_fraction_nav_bps', execution_policy_v1_to_dict(legacy))
        self.assertEqual(legacy.execution_policy_id,
                         'EXECPOL-' + __import__('hashlib').sha256(json.dumps(payload, sort_keys=True, separators=(',', ':'), default=str).encode()).hexdigest())
        explicit = build_execution_policy(trade_fraction_nav_bps=100)
        self.assertEqual(explicit.trade_fraction_nav, 0.01)
        self.assertNotEqual(explicit.execution_policy_id, legacy.execution_policy_id)
        restored = execution_policy_v1_from_dict(execution_policy_v1_to_dict(explicit))
        self.assertEqual((restored.trade_fraction_nav_bps, restored.execution_policy_id), (100, explicit.execution_policy_id))
        self.assertIsNone(execution_policy_v1_from_dict(execution_policy_v1_to_dict(legacy)).trade_fraction_nav_bps)
        with self.assertRaises(ValueError):
            ExecutionPolicyV1(execution_policy_id='EXECPOL-x', schema_version=legacy.schema_version, trade_fraction_nav=0.02,
                              trade_fraction_nav_bps=100)

    def test_exact_bps_equals_the_legacy_float_at_one_percent_and_avoids_float_error_elsewhere(self):
        rng = random.Random(20261103)
        equities = [1, 99, 100, 101, 9_999_999, 10_000_000, 10_000_770, 9_999_767, 10 ** 13 - 1] + [rng.randrange(1, 10 ** 12) for _ in range(20_000)]
        for equity in equities:
            self.assertEqual(equity * 100 // 10000, int(equity * 0.01), equity)
        # 29% of $1.00 in float is 28.999999999999996 cents; the explicit contract does not lose that cent.
        self.assertEqual((int(100 * 0.29), 100 * 2900 // 10000), (28, 29))

    def test_explicit_one_percent_sizes_every_baseline_entry_exactly_as_the_legacy_default(self):
        # The audited 2026-11-02/03 entries at their recorded reference prices and (flat) equity.
        cases = [('BFAM', '54.745', 'SELL', 18), ('STLD', '255.21', 'BUY', 3), ('PSX', '276.71', 'SELL', 3),
                 ('LNG', '311.99', 'SELL', 3), ('GOOG', '279.26', 'BUY', 3), ('SION', '3.77', 'BUY', 100), ('AZO', '3232.94', 'BUY', 0)]
        for instrument, price, side, expected in cases:
            results = []
            for policy in (production_policy(), production_policy(entry_target_nav_bps=100)):
                frame = service(policy)._build22_inputs(record(instrument, price), {}, now=int(NOW * 1e9))
                sizing = size_fixed_fraction_nav_with_caps(policy=frame['policy'], portfolio=frame['portfolio'],
                                                           instrument_id=instrument, symbol=instrument, side=side,
                                                           reference_price_minor=frame['price'])
                results.append((sizing.quantity, sizing.notional_minor))
            self.assertEqual(results[0], results[1], instrument)
            self.assertEqual(results[0][0], expected, instrument)  # SION: BUILD 22's own 100-share trade cap

    def test_assessed_entry_carries_its_sizing_terms_and_legacy_quantities_hold(self):
        legacy = service(production_policy()).assess_entry_risk(record('US:BFAM', '54.745', direction='SHORT'), dict(quantity=91))
        explicit = service(production_policy(entry_target_nav_bps=100)).assess_entry_risk(record('US:BFAM', '54.745', direction='SHORT'), dict(quantity=91))
        self.assertEqual((legacy['decision'], legacy['approved_quantity']), (explicit['decision'], explicit['approved_quantity']))
        self.assertEqual(legacy['entry_sizing']['source'], 'LEGACY_CODE_DEFAULT')
        self.assertEqual(explicit['entry_sizing']['source'], 'ACCOUNT_RISK_POLICY')
        self.assertNotEqual(legacy['execution_policy_id'], explicit['execution_policy_id'])
        five = service(production_policy(entry_target_nav_bps=500)).assess_entry_risk(record('US:BFAM', '54.745', direction='SHORT'), dict(quantity=91))
        self.assertGreater(five['approved_quantity'], legacy['approved_quantity'])  # a different value is a different account

    def test_inspection_shows_the_terms_without_editing_them(self):
        policy = production_policy()
        store = SimpleNamespace(paper_ledger=SimpleNamespace(experiment_id='PPE-x'))
        view = experiment_view(store, dict(experiment_id='PPE-x', risk_policy=policy))
        self.assertEqual(view['risk_limits']['entry_sizing']['entry_target_nav_bps'], 100)
        self.assertEqual(view['risk_limits']['entry_sizing']['source'], 'LEGACY_CODE_DEFAULT')
        self.assertEqual(policy, production_policy())


class NativeCryptoSizingPriceTests(unittest.TestCase):
    """Decision 3 / defect SZ-1: native-precision BUILD 22 sizing for sub-cent pairs, opt-in per account."""

    def assess(self, price, *, native, instrument=ZBCN, cash=10_000_770, bps=None, direction='LONG', quantity='2619172.34'):
        extra = dict(crypto_native_price_sizing=native, **({} if bps is None else dict(entry_target_nav_bps=bps)))
        svc = service(production_policy(**extra), cash=cash)
        return svc.assess_entry_risk(record(instrument['instrument_id'], price, universe='CRYPTO', direction=direction),
                                     dict(quantity=quantity, _instrument=instrument))

    def test_legacy_account_keeps_the_ledger_cent_price(self):
        legacy = self.assess('0.001909', native=False)
        self.assertEqual(legacy['entry_sizing']['sizing_reference_price_minor'], 1)
        self.assertEqual(Decimal(legacy['approved_quantity']), Decimal('100007'))

    def test_native_price_sizes_to_the_target_and_never_above_it(self):
        sized = self.assess('0.001909', native=True)
        evidence = sized['entry_sizing']
        self.assertEqual((evidence['sizing_price_scale'], evidence['sizing_reference_price_minor']), (1_000_000, 1909))
        quantity = Decimal(sized['approved_quantity'])
        self.assertEqual(quantity % Decimal('0.00001'), 0)
        notional = quantity * Decimal('0.001909')
        target = Decimal('100007.70') * Decimal('0.01')  # exactly 1% of equity, in dollars
        self.assertLessEqual(notional, target)
        self.assertGreater(notional, target - Decimal('0.00001') * Decimal('0.001909') - Decimal('0.000001'))
        self.assertEqual(quantity, Decimal('523874.80356'))  # vs 100,007 at the legacy $0.01

    def test_price_grid(self):
        fine = dict(ZBCN, price_scale=100_000_000, tick_size='0.00000001')
        # price -> (instrument, frame scale, frame price). 0.0019005 is between ZBCN ticks and is sized one tick up.
        cases = {'0.01': (fine, 100_000_000, 1_000_000), '0.0099': (ZBCN, 1_000_000, 9_900), '0.0019': (ZBCN, 1_000_000, 1_900),
                 '0.0001': (ZBCN, 1_000_000, 100), '0.000123': (ZBCN, 1_000_000, 123), '0.0019005': (ZBCN, 1_000_000, 1_901)}
        for price, (instrument, scale, frame_price) in cases.items():
            sized = self.assess(price, native=True, instrument=instrument, quantity='99999999')
            evidence = sized['entry_sizing']
            self.assertEqual((evidence['sizing_price_scale'], evidence['sizing_reference_price_minor']), (scale, frame_price), price)
            quantity = Decimal(sized['approved_quantity'])
            self.assertLessEqual(quantity * Decimal(frame_price) / scale, Decimal('1000.077'), price)
            self.assertEqual(quantity % Decimal(instrument['quantity_step']), 0, price)
        # On the ledger-cent grid the two contracts price alike. The native frame floors the 1% target at its own
        # precision rather than at the ledger cent, so it may size up to one ledger cent more, never above the exact 1%.
        native, legacy = (Decimal(self.assess('0.05', native=flag)['approved_quantity']) for flag in (True, False))
        self.assertGreaterEqual(native, legacy)
        self.assertLess((native - legacy) * Decimal('0.05'), Decimal('0.01') + Decimal('0.00001') * Decimal('0.05'))
        self.assertLessEqual(native * Decimal('0.05'), Decimal('1000.077'))

    def test_smaller_supported_prices_and_very_large_quantities_stay_exact(self):
        tiny = dict(ZBCN, price_scale=100_000_000, tick_size='0.00000001', quantity_step='1', minimum_quantity='1')
        sized = self.assess('0.00000123', native=True, instrument=tiny, quantity='4000000000')
        quantity = Decimal(sized['approved_quantity'])
        self.assertEqual(quantity % 1, 0)
        self.assertLessEqual(quantity * Decimal('0.00000123'), Decimal('1000.077'))
        self.assertGreater(quantity, Decimal('813000000'))  # ~$1,000 / $0.00000123

    def test_notional_cap_below_at_and_above(self):
        # 100% NAV target, so the $5,000 crypto order cap binds: never exceeded, reachable exactly on the grid.
        at = self.assess('0.002', native=True, bps=10000, quantity='9999999')
        self.assertEqual(Decimal(at['approved_quantity']) * Decimal('0.002'), Decimal('5000'))
        for price in ('0.001909', '0.001999', '0.002001'):
            capped = self.assess(price, native=True, bps=10000, quantity='9999999')
            notional = Decimal(capped['approved_quantity']) * Decimal(price)
            self.assertLessEqual(notional, Decimal('5000'), price)
            self.assertGreater(notional, Decimal('5000') - Decimal('0.00001') * Decimal(price) - Decimal('0.000001'), price)

    def test_cash_limit_binds_for_a_purchase_in_the_native_frame(self):
        sized = self.assess('0.001909', native=True, cash=50_000, bps=10000)  # $500 cash, nothing held
        self.assertLessEqual(Decimal(sized['approved_quantity']) * Decimal('0.001909'), Decimal('500'))

    def test_short_entry_sizes_in_the_same_frame_without_a_cash_cap(self):
        sized = self.assess('0.001909', native=True, direction='SHORT', quantity='2619172.34')
        self.assertEqual(Decimal(sized['approved_quantity']), Decimal('523874.80356'))

    def test_equities_and_coarse_pairs_are_untouched_by_the_crypto_flag(self):
        for native in (False, True):
            frame = service(production_policy(crypto_native_price_sizing=native))._build22_inputs(record('US:STLD', '255.21'), {}, now=int(NOW * 1e9))
            self.assertEqual((frame['factor'], frame['price']), (1, 25521))
        legacy_id = service(production_policy())._build22_inputs(record('US:STLD', '255.21'), {}, now=int(NOW * 1e9))['policy'].execution_policy_id
        flagged_id = service(production_policy(crypto_native_price_sizing=True))._build22_inputs(record('US:STLD', '255.21'), {}, now=int(NOW * 1e9))['policy'].execution_policy_id
        self.assertEqual(legacy_id, flagged_id)
        coarse = dict(ZBCN, price_scale=10, tick_size='0.1')
        frame = service(production_policy(crypto_native_price_sizing=True))._build22_inputs(record('XA01:ZBCN', '68012.3', universe='CRYPTO'), coarse, now=int(NOW * 1e9))
        self.assertEqual((frame['factor'], frame['price']), (1, 6801230))

    def test_rescaled_snapshot_is_exact_and_round_trips_through_policy_serialization(self):
        snapshot = build_portfolio_snapshot(captured_at_ns=1, cash_minor=9_914_566, equity_minor=9_999_767,
                                            positions=(PaperPositionSnapshot('GOOG', 'GOOG', 3, 83_769),
                                                       PaperPositionSnapshot('SION', 'SION', 4, 1_432)))
        scaled = rescale_portfolio_snapshot(snapshot, 10_000)
        self.assertEqual((scaled.cash_minor, scaled.equity_minor, scaled.price_scale), (99_145_660_000, 99_997_670_000, 1_000_000))
        self.assertEqual(scaled.exposure.gross_exposure_minor, snapshot.exposure.gross_exposure_minor * 10_000)
        with self.assertRaises(ValueError):
            rescale_portfolio_snapshot(snapshot, 0)
        policy = production_policy(crypto_native_price_sizing=True)
        self.assertEqual(policy['crypto_sizing_price_version'], CRYPTO_SIZING_PRICE_VERSION)
        self.assertEqual(json.loads(json.dumps(policy)), policy)
        frame = service(policy)._build22_inputs(record('XA01:ZBCN', '0.001909', universe='CRYPTO'), ZBCN, now=int(NOW * 1e9))
        wire = execution_policy_v1_to_dict(frame['policy'])
        self.assertEqual(execution_policy_v1_from_dict(json.loads(json.dumps(wire))).execution_policy_id, frame['policy'].execution_policy_id)
        self.assertEqual((wire['price_scale'], wire['minimum_trade_notional_minor'], wire['max_trade_notional_minor']),
                         (1_000_000, 1_000_000, 5_000_000_000))


class MinimumLotEligibilityTests(unittest.TestCase):
    """Decision 4: an entry whose minimum lot exceeds the risk-approved allocation is identified before any preview."""

    def refusal(self, price, *, side='BUY', policy=None, instrument=None, cash=10_000_000, positions=()):
        svc = service(policy or production_policy(), cash=cash, positions=positions)
        universe = 'CRYPTO' if instrument else 'US_EQUITIES'
        iid = (instrument or {}).get('instrument_id', 'US:AZO')
        return svc.entry_lot_refusal(record(iid, price, universe=universe, direction='LONG' if side == 'BUY' else 'SHORT'),
                                     instrument or {}, side)

    def test_high_priced_whole_share_entry_is_refused_with_its_threshold(self):
        refused = self.refusal('3232.94')
        self.assertEqual(refused['codes'], ['ENTRY_MINIMUM_LOT_EXCEEDS_ALLOCATION', 'TRADE_FRACTION_NAV'])
        evidence = refused['evidence']
        self.assertEqual((evidence['minimum_lot'], evidence['minimum_lot_notional_ledger_minor'], evidence['target_notional_ledger_minor'],
                          evidence['entry_target_nav_bps'], evidence['source']), ('1', 323_294, 100_000, 100, 'LEGACY_CODE_DEFAULT'))
        self.assertEqual(evidence['sized_quantity'], 0)

    def test_price_exactly_at_and_just_above_the_permitted_notional(self):
        self.assertIsNone(self.refusal('1000.00'))  # $100,000 equity, 1% = $1,000.00 = one share
        self.assertIsNotNone(self.refusal('1000.01'))
        self.assertIsNone(self.refusal('54.745'))  # ordinary prices are never pre-judged

    def test_short_sale_entries_use_the_same_threshold(self):
        self.assertEqual(self.refusal('3232.94', side='SELL')['evidence']['side'], 'SELL')
        self.assertIsNone(self.refusal('276.71', side='SELL'))

    def test_fractional_equity_is_never_assumed(self):
        # $1,500 for a $1,000 allocation: whole shares only, so no fraction of a share makes it executable.
        self.assertIsNotNone(self.refusal('1500.00'))

    def test_crypto_minimum_lot_uses_the_venue_minimum_and_the_same_price_frame(self):
        expensive_minimum = dict(ZBCN, minimum_quantity='600000')  # 600,000 units: $1,145 at $0.001909
        legacy = self.refusal('0.001909', instrument=expensive_minimum)
        native = self.refusal('0.001909', instrument=expensive_minimum, policy=production_policy(crypto_native_price_sizing=True))
        self.assertIsNotNone(legacy)
        self.assertIsNotNone(native)
        self.assertIsNone(self.refusal('0.001909', instrument=dict(ZBCN, minimum_quantity='400000'),
                                       policy=production_policy(crypto_native_price_sizing=True)))
        # At the legacy $0.01 sizing price 400,000 units cost a "$4,000" lot: refused under the legacy contract only.
        self.assertIsNotNone(self.refusal('0.001909', instrument=dict(ZBCN, minimum_quantity='400000')))

    def test_a_changed_nav_or_policy_is_re_evaluated_not_remembered(self):
        self.assertIsNotNone(self.refusal('1200.00', cash=10_000_000))
        self.assertIsNone(self.refusal('1200.00', cash=15_000_000))
        self.assertIsNotNone(self.refusal('3232.94'))
        self.assertIsNone(self.refusal('3232.94', policy=production_policy(entry_target_nav_bps=500)))

    def test_unevaluable_inputs_defer_to_the_canonical_preview(self):
        self.assertIsNone(self.refusal(None))
        self.assertIsNone(self.refusal('not-a-price'))
        self.assertIsNone(self.refusal('3232.94', cash=0))  # no equity: the preview's own refusal stands
        held = [dict(instrument_id='US:AZO', symbol='AZO', side='SHORT', quantity=-1, mark_minor=323_294)]
        self.assertIsNone(self.refusal('3232.94', positions=held))  # closing headroom is the engine's to decide
        svc = service(production_policy())
        self.assertIsNone(svc.entry_lot_refusal(dict(record('US:AZO', '3232.94'), action_state='EXIT'), {}, 'BUY'))

    def test_refusal_agrees_with_the_pre_trade_engine(self):
        """The precheck never refuses what BUILD 22 would approve, nor approves what it would refuse at size zero."""
        from market_platform_foundation.intelligence.execution.errors import OpportunityGateError
        for price in ('999.99', '1000.00', '1000.01', '3232.94', '54.745'):
            refused = self.refusal(price) is not None
            try:
                risk = service(production_policy(), cash=10_000_000).assess_entry_risk(record('US:AZO', price), dict(quantity=1))
                engine_refused = risk['decision'] not in ('APPROVE', 'REDUCE') or not risk['approved_quantity']
            except OpportunityGateError as exc:
                engine_refused = str(exc) == 'ALLOCATION_QUANTITY_INVALID'
            self.assertEqual(refused, engine_refused, price)


if __name__ == '__main__':
    unittest.main()
