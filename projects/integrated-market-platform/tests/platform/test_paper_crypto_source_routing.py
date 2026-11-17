"""Checked crypto observations reach the real Screener/AI across process boundaries."""
from __future__ import annotations

import json
import socket
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from market_platform_foundation.local_state.schema import MARKET_STREAM_V13
from market_platform_foundation.ui_api.paper_market_evidence import PaperMarketEvidence
from market_platform_foundation.ui_api.screener_ai import ScreenerAiService
from market_platform_foundation.ui_api.screener_crypto import CryptoScreener
from market_platform_foundation.ui_api.screener_query import parse_query
from tests.platform.test_paper_market_evidence import ID, INSTRUMENT, NOW, NS, iso, runtime


class PublicClient:
    def asset_pairs(self):
        return {'error': [], 'result': {'BTC/USD': dict(base='BTC', quote='USD', aclass_base='currency',
            aclass_quote='currency', status='online', tick_size='0.0001', pair_decimals=4, lot_decimals=8,
            cost_decimals=4)}}

    def ticker(self, pair=None):
        return {'error': [], 'result': {'BTC/USD': {'c': ['99'], 'b': ['98'], 'a': ['100'],
            'v': ['1', '2'], 'p': ['99', '99'], 'o': '98'}}}


class CryptoSourceRoutingTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(socket.socket, 'connect', side_effect=AssertionError('NETWORK_FORBIDDEN')))
        self.enterContext(patch('socket.create_connection', side_effect=AssertionError('NETWORK_FORBIDDEN')))
        self.enterContext(patch('market_platform_foundation.crypto_market.kraken_stream._RUNTIME', None))
        self.temp = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(self.temp) / 'imp-state.sqlite3'

    def service(self, adapter):
        service = CryptoScreener(client=PublicClient(), env={'IMP_CRYPTO_LIVE': '1'},
            now=lambda: iso(NOW), clock=lambda: 0, market_evidence=adapter)
        # Keep the catalog projection real; use its canonical identifier for the owned stream.
        key = service._catalog()[0][0]['instrument']['instrument_id']
        return service, key

    def test_real_screener_rows_and_ai_current_quote_use_checked_event_time_without_rest_relabeling(self):
        stream = runtime()
        adapter = PaperMarketEvidence(kraken_runtime=stream, clock=lambda: NOW)
        service, key = self.service(adapter)
        for mapping in (stream._pairs, stream._symbols, stream._books, stream._trades):
            mapping[key] = mapping.pop(ID)
        stream._books[key].engine.instrument_id = key
        stream._by_symbol['BTC/USD'] = key
        page = service.read(parse_query(universe='CRYPTO'))
        row = page['rows'][0]
        self.assertEqual((row['fields']['price']['value'], row['fields']['price']['state']), (100.1235, 'LIVE'))
        self.assertEqual(row['snapshot_fields']['price']['value'], 99)
        self.assertEqual(row['fields']['price']['event_time_ns'], (NOW - 2) * NS)
        self.assertEqual(row['fields']['price']['received_ns'], (NOW - 1) * NS)
        candidates, _rows = ScreenerAiService(reader=object(), news=object(), clock=lambda: NOW)._candidates(
            'CRYPTO', page, [row], market=None, now=iso(NOW), include_flow=False)
        quotes = [item for item in candidates[0]['current_market_evidence'] if item['capability'] == 'QUOTE']
        self.assertTrue(any(item['facts'].get('price') == 100.1235 and item['source'] == 'KRAKEN' for item in quotes))
        self.assertEqual(service.window([key])['quotes'][key]['state'], 'LIVE')

    def test_missing_owned_stream_preserves_snapshot_and_exact_execution_blocker(self):
        adapter = PaperMarketEvidence(clock=lambda: NOW, store_path=self.path)
        service, key = self.service(adapter)
        page = service.read(parse_query(universe='CRYPTO'))
        row = page['rows'][0]
        self.assertEqual(row['fields']['price']['state'], 'SNAPSHOT')
        self.assertFalse(row['execution_quote']['admissible'])
        self.assertIsNone(row['execution_quote']['event_time_ns'])
        window = service.window([key])['quotes'][key]
        self.assertEqual(window['state'], 'SNAPSHOT')
        self.assertFalse(window['execution_quote']['admissible'])
        self.assertFalse(self.path.exists())

    def database(self, *, book=True, gap=False, lease=True, checksum=True, subscription='kraken:1790510515000000000:BTC/USD'):
        stream = runtime()
        view = stream.state.book_engine_for(ID)
        from market_platform_foundation.crypto_market.kraken_book import book_checksum
        raw = dict(symbol='BTC/USD', bids=[dict(price='100.1234', qty='2')],
                   asks=[dict(price='100.1236', qty='3')], timestamp=iso(NOW - 2),
                   checksum=book_checksum(view.bids, view.asks, price_decimals=4, qty_decimals=8) if checksum else -1)
        db = sqlite3.connect(self.path)
        for statement in MARKET_STREAM_V13:
            db.execute(statement)
        db.execute('INSERT INTO market_stream_runs VALUES (?,?,?,?,NULL)',
                   ('run', (NOW - 100) * NS, (NOW - 1) * NS, (NOW + 100 if lease else NOW - 100) * NS))
        records = [('CRYPTO_TRADES', dict(symbol='BTC/USD', price='100.1235', qty='0.002',
                    side='buy', trade_id=1, timestamp=iso(NOW - 2)), {})]
        if book:
            records.append(('CRYPTO_BOOK', raw, dict(message_type='snapshot', message_index=0,
                subscription_id=subscription, persistence_quality={'checksum': 'VALID'})))
        for index, (capability, payload, extra) in enumerate(records):
            envelope = dict(provider='KRAKEN', instrument_id=ID, provider_symbol='BTC/USD', capability=capability,
                clocks=dict(event_time_ns=(NOW - 2) * NS, provider_time_ns=None, received_time_ns=(NOW - 1) * NS),
                raw_payload=payload, **extra)
            db.execute('INSERT INTO market_stream_records VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                (str(index), 'KRAKEN', ID, capability, (NOW - 2) * NS, None, (NOW - 1) * NS,
                 None, NOW * NS, 'identity', json.dumps(envelope)))
        if gap:
            db.execute('INSERT INTO market_stream_gaps VALUES (?,?,?,?,?,?)',
                ('run', f'KRAKEN:{ID}:CRYPTO_BOOK', 'QUEUE_OVERFLOW', (NOW - 1) * NS, NOW * NS, 1))
        db.commit()
        db.close()

    def test_collector_book_and_trade_are_read_with_original_clocks_without_local_runtime(self):
        self.database()
        before = self.path.read_bytes()
        adapter = PaperMarketEvidence(store_path=self.path, clock=lambda: NOW)
        quote = adapter.quote(ID, universe='CRYPTO', instrument={**INSTRUMENT, 'price_decimals': 4, 'base_decimals': 8})
        self.assertTrue(quote['admissible'], quote)
        self.assertEqual((quote['bid_price_minor'], quote['last_price_minor']), (1001234, 1001235))
        self.assertEqual(quote['event_time_ns'], (NOW - 2) * NS)
        self.assertEqual(quote['received_time_ns'], (NOW - 1) * NS)
        self.assertEqual(quote['persisted_time_ns'], NOW * NS)
        self.assertEqual(quote['observation_basis'], 'COMMITTED_COLLECTOR_OBSERVATION')
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(adapter.session('CRYPTO', ID, instrument={**INSTRUMENT, 'price_decimals': 4, 'base_decimals': 8})['label'], 'CONTINUOUS')

    def test_trade_only_collector_cannot_be_mistaken_for_execution_quote(self):
        self.database(book=False)
        quote = PaperMarketEvidence(store_path=self.path, clock=lambda: NOW).quote(ID, universe='CRYPTO', instrument=INSTRUMENT)
        self.assertEqual(quote['reason'], 'CRYPTO_BOOK_NOT_COLLECTED')
        self.assertIsNone(quote['event_time_ns'])

    def test_health_distinguishes_collector_transport_from_missing_book_capability(self):
        self.database(book=False)
        health = PaperMarketEvidence(store_path=self.path, clock=lambda: NOW).health(universe='CRYPTO')
        self.assertEqual(health['provider'], 'KRAKEN')
        self.assertEqual(health['state'], 'BLOCKED')
        self.assertIn('CRYPTO_BOOK_NOT_COLLECTED', health['reasons'])
        self.assertEqual(health['transport_state'], 'COLLECTING')

    def test_execution_bars_preserve_display_prices_volume_identity_and_end_separately_from_receipt(self):
        from tests.platform.test_paper_market_evidence import CryptoSource
        source = CryptoSource()
        adapter = PaperMarketEvidence(crypto=source, kraken_runtime=runtime(), clock=lambda: NOW)
        bar = adapter.execution_bars(ID, universe='CRYPTO', instrument=INSTRUMENT)['bars'][-1]
        self.assertEqual(bar['bar_payload'], {'open': '101', 'high': '103', 'low': '100', 'close': '102', 'volume': '2'})
        self.assertEqual(bar['instrument_id'], ID)
        self.assertEqual(bar['normalized_event_id'], bar['bar_id'])
        self.assertEqual((bar['end_time'], bar['available_time']), ((NOW - 5) * NS, (NOW - 1) * NS))

    def test_collector_gaps_dead_writer_and_checksum_defects_cannot_become_live_quotes(self):
        for options, reason in [({'gap': True}, 'CRYPTO_COLLECTOR_GAP'), ({'lease': False}, 'CRYPTO_COLLECTOR_NOT_ACTIVE'),
                                ({'checksum': False}, 'CRYPTO_BOOK_INVALID')]:
            with self.subTest(options=options):
                if self.path.exists():
                    self.path.unlink()
                self.database(**options)
                quote = PaperMarketEvidence(store_path=self.path, clock=lambda: NOW).quote(
                    ID, universe='CRYPTO', instrument={**INSTRUMENT, 'price_decimals': 4, 'base_decimals': 8})
                self.assertEqual(quote['reason'], reason)
                self.assertFalse(quote['admissible'])


if __name__ == '__main__':
    unittest.main()
