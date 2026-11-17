"""Actual UI boundary regressions; injected catalog values are controlled fixtures."""
import copy
import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from market_platform_foundation.ui_api import paper_projections as projections
from market_platform_foundation.ui_api.paper_automation import PaperAutomationService
from tests.trading_correctness.test_paper_exact_execution import crypto, ledger

TARGET = 'market_platform_foundation.ui_api.'


class MultiAssetUiTests(unittest.TestCase):
    def store(self):
        return SimpleNamespace(paper_ledger=ledger(), data_mode='REPLAY', prediction_cutoff=lambda: 100)

    def test_parser_preserves_fractional_text_and_rejects_binary_float(self):
        store = self.store()
        instrument = crypto('canonical-crypto')
        value = projections._parse_order_body(dict(quantity='0.12500', side='BUY', client_order_id='test'), store,
                                             instrument=instrument)
        self.assertEqual(value['quantity'], '0.125')
        for bad in (0.125, True, 'NaN', 'Infinity', '-1', '1e-1000'):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'ORDER_QUANTITY_INVALID'):
                projections._parse_order_body(dict(quantity=bad, side='BUY'), store, instrument=instrument)

    def catalog(self):
        ref = crypto('canonical-crypto')
        row = dict(instrument=dict(instrument_id='canonical-crypto'), symbol='BTC/USD', provider_symbol='BTC/USD',
                   status='ONLINE', product_type='SPOT', venue='KRAKEN', quote_asset='USD',
                   price_increment='0.0001', base_increment='0.00001', min_order_size='0.0001',
                   min_order_notional='1', price_decimals=4)
        return ref, row

    def test_real_admission_keeps_asset_economics_and_verified_product_rules(self):
        ref, row = self.catalog()
        service = SimpleNamespace(row_for=lambda _: (row, None))
        with patch(TARGET+'paper_projections.admit_order_instrument', return_value=ref), patch(
                TARGET+'screener_crypto.crypto_screener_service', return_value=service):
            result = projections._admit_focus_instrument(self.store(), 'canonical-crypto')
        for key in ('instrument_kind', 'asset_class', 'venue', 'currency', 'contract_multiplier'):
            self.assertEqual(result[key], ref[key])
        self.assertEqual(result['quantity_step'], '0.00001')
        self.assertEqual(result['price_scale'], 10000)
        self.assertEqual(result['minimum_notional'], '1')
        self.assertTrue(result['economics_revision'])

    def test_unknown_product_precision_and_non_usd_funding_fail_closed(self):
        for field, value in [('quote_asset', 'USDT'), ('base_increment', None), ('status', 'MAINTENANCE')]:
            ref, row = self.catalog()
            row[field] = value
            service = SimpleNamespace(row_for=lambda _: (row, None))
            with self.subTest(field=field), patch(TARGET+'paper_projections.admit_order_instrument', return_value=ref), patch(
                    TARGET+'screener_crypto.crypto_screener_service', return_value=service), self.assertRaises(ValueError):
                projections._admit_focus_instrument(self.store(), 'canonical-crypto')

    def test_preview_binds_economics_and_exact_quantity(self):
        store = self.store()
        ref, _ = self.catalog()
        parsed = dict(side='BUY', quantity='0.125', order_type='MARKET', limit_price_minor=None, instrument=ref)
        left = projections._preview_binding_context(store, focus='canonical-crypto', parsed=parsed)
        parsed['instrument'] = dict(ref, tick_size='0.001')
        right = projections._preview_binding_context(store, focus='canonical-crypto', parsed=parsed)
        self.assertNotEqual(left['intent_digest'], right['intent_digest'])
        self.assertNotEqual(left['risk_policy_revision'], right['risk_policy_revision'])
        self.assertEqual(left['quantity'], '0.125')

    def test_crypto_observation_uses_live_clock_without_equity_runtime(self):
        store = self.store()
        store.data_mode = 'LIVE_OBSERVATIONAL'
        ref, _ = self.catalog()
        with patch(TARGET+'paper_projections._admit_focus_instrument', return_value=ref):
            self.assertGreater(projections._paper_observation_time(store, instrument_id='canonical-crypto'), 100)

    def test_crypto_health_reads_existing_runtime_without_nonexistent_api(self):
        store = self.store()
        runtime = SimpleNamespace(lifecycle=SimpleNamespace(connection_state='CONNECTED'))
        with patch('market_platform_foundation.crypto_market.kraken_stream._RUNTIME', runtime):
            health = PaperAutomationService(store).provider_health(dict(universe='CRYPTO'))
        self.assertEqual(health['reasons'], [])
        self.assertEqual(health['provider'], 'KRAKEN')
