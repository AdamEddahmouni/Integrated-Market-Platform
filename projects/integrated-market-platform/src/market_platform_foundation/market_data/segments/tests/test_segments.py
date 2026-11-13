"""Hermetic proofs for segmented SQLite rotation, routing, and recovery.

These tests open SQLite files only inside a temporary directory. They import
the new segments package and the standard library.
"""

from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

MARKET_DATA_ROOT = Path(__file__).resolve().parents[2]
if str(MARKET_DATA_ROOT) not in sys.path:
    sys.path.insert(0, str(MARKET_DATA_ROOT))

from segments.catalog import SegmentCatalog
from segments.errors import StorageCeilingExceeded
from segments.layout import RECORD_COLUMNS

_PRODUCTION_NAMES = {'imp-market-stream.sqlite3', 'imp-state.sqlite3'}
_CEILING = 4 * 1024 * 1024


def _record(record_id: str, received_ns: int, **overrides: object) -> dict:
    row = {
        'record_id': record_id,
        'provider': 'KRAKEN',
        'symbol': 'BTC/USD',
        'capability': 'CRYPTO_TRADES',
        'event_ns': received_ns,
        'provider_ns': None,
        'received_ns': received_ns,
        'normalized_ns': None,
        'persisted_ns': received_ns + 5,
        'source_identity': 'native:trade-1',
        'payload_json': '{}',
    }
    row.update(overrides)
    return row


class SegmentCatalogTests(unittest.TestCase):
    def test_rotate_keeps_sealed_file_and_routes_query(self) -> None:
        with tempfile.TemporaryDirectory(prefix='imp-s2-seg-') as temporary:
            with SegmentCatalog.create(temporary, ceiling_bytes=_CEILING) as catalog:
                self.assertTrue(catalog.insert_record(_record(
                    'rec-old', 1000, event_ns=None, payload_json='{"v":"old"}',
                )))
                sealed_before = catalog.writable_segment()
                self.assertIsNotNone(sealed_before)
                assert sealed_before is not None
                sealed_id = sealed_before['segment_id']
                sealed_path = Path(sealed_before['path'])
                new_id = catalog.rotate()
                new_segment = catalog.writable_segment()
                self.assertIsNotNone(new_segment)
                assert new_segment is not None
                new_path = Path(new_segment['path'])

                self.assertTrue(sealed_path.is_file())
                self.assertTrue(new_path.is_file())
                self.assertNotEqual(sealed_path.resolve(), new_path.resolve())
                names = {path.name for path in Path(temporary).glob('*.sqlite3')}
                self.assertEqual(names, {sealed_path.name, new_path.name})
                self.assertTrue(_PRODUCTION_NAMES.isdisjoint(names))

                sealed = catalog.sealed_segments()
                self.assertEqual([segment['segment_id'] for segment in sealed], [sealed_id])
                self.assertEqual(sealed[0]['state'], 'sealed')
                self.assertEqual(sealed[0]['role'], 'sealed')
                self.assertEqual(sealed[0]['stream_store_version'], 1)
                self.assertIsInstance(sealed[0]['sealed_at'], str)
                self.assertEqual(new_segment['segment_id'], new_id)
                self.assertEqual(new_segment['state'], 'open')
                self.assertIsNone(new_segment['sealed_at'])
                self.assertNotEqual(new_id, sealed_id)
                self.assertNotIn(sealed_id, 'rec-old')

                self.assertTrue(catalog.insert_record(_record('rec-new', 5000, payload_json='{"v":"new"}')))
                early = catalog.query(start_ns=0, end_ns=2000)
                self.assertEqual([row['record_id'] for row in early], ['rec-old'])
                self.assertEqual(early[0]['segment_id'], sealed_id)
                self.assertEqual(early[0]['segment_state'], 'sealed')
                self.assertEqual(early[0]['provider'], 'KRAKEN')
                self.assertEqual(early[0]['symbol'], 'BTC/USD')
                self.assertEqual(early[0]['source_identity'], 'native:trade-1')
                self.assertIsNone(early[0]['event_ns'])
                self.assertEqual(early[0]['payload_json'], '{"v":"old"}')
                self.assertIn(sealed_id, catalog.last_routed_segment_ids)
                late = catalog.query(start_ns=4000, end_ns=6000)
                self.assertEqual([row['record_id'] for row in late], ['rec-new'])
                self.assertEqual(late[0]['segment_id'], new_id)
                self.assertEqual(late[0]['segment_state'], 'open')
                catalog.close()
            self._assert_record_layout(sealed_path)

    def test_duplicate_record_id_is_ignored_inside_the_segment(self) -> None:
        with tempfile.TemporaryDirectory(prefix='imp-s2-seg-') as temporary:
            with SegmentCatalog.create(temporary, ceiling_bytes=_CEILING) as catalog:
                segment_id = catalog.writable_segment()['segment_id']
                self.assertTrue(catalog.insert_record(_record('same-id', 10, payload_json='{"n":1}')))
                self.assertFalse(catalog.insert_record(_record(
                    'same-id', 11, payload_json='{"n":2}', source_identity='native:trade-2',
                )))
                rows = catalog.query(start_ns=0, end_ns=100)
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]['record_id'], 'same-id')
                self.assertNotEqual(rows[0]['record_id'], segment_id)
                self.assertNotIn(segment_id, rows[0]['record_id'])
                self.assertEqual(rows[0]['payload_json'], '{"n":1}')
                self.assertEqual(rows[0]['received_ns'], 10)
                self.assertEqual(rows[0]['source_identity'], 'native:trade-1')
                self.assertEqual(rows[0]['segment_id'], segment_id)

    def test_interrupted_seal_stays_pending_verify(self) -> None:
        with tempfile.TemporaryDirectory(prefix='imp-s2-seg-') as temporary:
            with SegmentCatalog.create(temporary, ceiling_bytes=_CEILING) as catalog:
                self.assertTrue(catalog.insert_record(_record('rec-pending', 42)))
                pending_id = catalog.begin_rotation()
                pending_path = Path(catalog.pending_segments()[0]['path'])
                self.assertEqual(catalog.pending_segments()[0]['state'], 'pending_verify')
                self.assertEqual(catalog.sealed_segments(), [])
                self.assertEqual(catalog.report()['sealed'], [])
                self.assertTrue(pending_path.is_file())
            with SegmentCatalog.open(temporary, ceiling_bytes=_CEILING) as catalog:
                pending = catalog.pending_segments()
                self.assertEqual([segment['segment_id'] for segment in pending], [pending_id])
                self.assertEqual(pending[0]['state'], 'pending_verify')
                self.assertEqual(pending[0]['role'], 'writable')
                self.assertNotEqual(pending[0]['role'], 'sealed')
                self.assertIsNone(pending[0]['sealed_at'])
                self.assertEqual(catalog.sealed_segments(), [])
                self.assertEqual(catalog.report()['sealed'], [])
                self.assertIsNone(catalog.writable_segment())
                rows = catalog.query(start_ns=0, end_ns=100)
                self.assertEqual(rows[0]['record_id'], 'rec-pending')
                self.assertEqual(rows[0]['segment_id'], pending_id)
                self.assertEqual(rows[0]['segment_state'], 'pending_verify')
                recovery = catalog.recover()
                self.assertEqual(recovery['pending_verify'], [pending_id])
                self.assertEqual(recovery['sealed_segment_ids'], [])
                self.assertEqual(catalog.pending_segments()[0]['state'], 'pending_verify')
                self.assertEqual(catalog.sealed_segments(), [])
                self.assertEqual(catalog.report()['sealed'], [])
                writable = catalog.writable_segment()
                self.assertIsNotNone(writable)
                assert writable is not None
                self.assertEqual(writable['state'], 'open')
                self.assertNotEqual(writable['segment_id'], pending_id)
                self.assertTrue(pending_path.is_file())
                self.assertTrue(Path(writable['path']).is_file())

    def test_ceiling_refuses_write_and_rotation_without_deleting(self) -> None:
        with tempfile.TemporaryDirectory(prefix='imp-s2-seg-') as temporary:
            with SegmentCatalog.create(temporary, ceiling_bytes=_CEILING) as catalog:
                self.assertTrue(catalog.insert_record(_record('rec-keep', 10)))
                kept = catalog.writable_segment()
                assert kept is not None
                kept_path = Path(kept['path'])
                kept_id = kept['segment_id']
            with SegmentCatalog.open(temporary, ceiling_bytes=1) as catalog:
                with self.assertRaises(StorageCeilingExceeded) as write_error:
                    catalog.insert_record(_record('rec-new', 11, payload_json='x' * 1024))
                self.assertEqual(write_error.exception.code, 'STORAGE_BOUND_EXCEEDED')
                with self.assertRaises(StorageCeilingExceeded) as rotate_error:
                    catalog.rotate()
                self.assertEqual(rotate_error.exception.code, 'STORAGE_BOUND_EXCEEDED')
                self.assertTrue(kept_path.is_file())
                self.assertEqual(catalog.sealed_segments(), [])
                self.assertEqual(catalog.pending_segments(), [])
                writable = catalog.writable_segment()
                self.assertIsNotNone(writable)
                assert writable is not None
                self.assertEqual(writable['segment_id'], kept_id)
                self.assertEqual(writable['state'], 'open')
                rows = catalog.query(start_ns=0, end_ns=100)
                self.assertEqual([row['record_id'] for row in rows], ['rec-keep'])
                self.assertEqual(list(Path(temporary).glob('*.sqlite3')), [kept_path])

    def test_checkpoint_stream_id_is_not_rewritten(self) -> None:
        stream_id = 'KRAKEN:BTC/USD:CRYPTO_TRADES'
        other_id = 'MOOMOO_OPEND:US.AAPL:CURRENT_BAR_1M'
        with tempfile.TemporaryDirectory(prefix='imp-s2-seg-') as temporary:
            with SegmentCatalog.create(temporary, ceiling_bytes=_CEILING) as catalog:
                catalog.note_checkpoint(
                    stream_id, event_ns=10, received_ns=10, commit_ns=11, last_record_id='rec-old',
                )
                catalog.note_checkpoint(
                    other_id, event_ns=None, received_ns=12, commit_ns=13, last_record_id='rec-bar',
                )
                sealed_id = catalog.writable_segment()['segment_id']
                catalog.rotate()
                found = {row['stream_id']: row for row in catalog.checkpoints()}
                self.assertEqual(set(found), {stream_id, other_id})
                self.assertEqual(found[stream_id]['stream_id'], stream_id)
                self.assertNotEqual(found[stream_id]['stream_id'], stream_id.lower())
                self.assertEqual(found[stream_id]['segment_id'], sealed_id)
                self.assertEqual(found[stream_id]['segment_state'], 'sealed')
                self.assertEqual(found[other_id]['stream_id'], other_id)
                self.assertEqual(found[other_id]['event_ns'], None)
                watermark = catalog.sealed_segments()[0]['checkpoint_watermark']
                watermark_ids = [row['stream_id'] for row in watermark]
                self.assertEqual(watermark_ids, sorted([stream_id, other_id]))

    def _assert_record_layout(self, path: Path) -> None:
        connection = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)
        try:
            info = connection.execute('PRAGMA table_info(market_stream_records)').fetchall()
            self.assertEqual([row[1] for row in info], list(RECORD_COLUMNS))
            self.assertEqual(info[0][5], 1)
            index = connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' AND name = 'market_stream_history'"
            ).fetchone()
            self.assertIsNotNone(index)
            version = connection.execute(
                "SELECT value FROM stream_store_meta WHERE key = 'version'"
            ).fetchone()
            self.assertEqual(version[0], '1')
        finally:
            connection.close()


if __name__ == '__main__':
    unittest.main()
