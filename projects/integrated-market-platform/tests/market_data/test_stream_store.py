"""Market stream store split (2026-10-27): its own compressed file, readers that follow it, and the one-time split."""
import json
import os
import sqlite3
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from market_platform_foundation.local_state import integrity_receipt as receipts
from market_platform_foundation.local_state import payload_codec as codec
from market_platform_foundation.local_state.ai_screener_coverage import CoverageLedger
from market_platform_foundation.local_state.connection import LocalStateConnection
from market_platform_foundation.local_state.schema import SCHEMA_VERSION
from market_platform_foundation.market_data import stream_store
from tools.platform import split_stream_store as split


def quote(i, symbol='AAPL'):
    return {'provider': 'moomoo', 'instrument_id': symbol, 'provider_symbol': f'US.{symbol}',
            'capability': 'US_EQUITY_L1',
            'clocks': {'event_time_ns': 1700000000000000000 + i, 'provider_time_ns': None,
                       'received_time_ns': 1700000001000000000 + i},
            'raw_payload': {'code': f'US.{symbol}', 'last_price': 190 + i / 100, 'bid_price': 189.9, 'ask_price': 190.1,
                            'volume': 1000 + i, 'delta': 'N/A', 'gamma': 'N/A', 'vega': 'N/A', 'theta': 'N/A',
                            'data_time': f'16:00:{i % 60:02d}'}}


class StreamStoreTestBase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        self.state = self.dir / 'imp-state.sqlite3'
        with LocalStateConnection(self.state):
            pass
        self.writer = None

    def tearDown(self):
        if self.writer is not None:
            self.writer.stop()
        self.temp.cleanup()

    def open_writer(self, **kwargs):
        from market_platform_foundation.market_data.persistence import MarketStreamWriter
        self.writer = MarketStreamWriter(self.state, sources=('moomoo',), symbols=('AAPL', 'MSFT'), **kwargs)
        return self.writer

    def rows(self, path):
        with closing(sqlite3.connect(path)) as db:
            return db.execute('SELECT rowid, record_id, payload_json FROM market_stream_records ORDER BY rowid').fetchall()


class StreamStoreFileTests(StreamStoreTestBase):
    def test_open_never_creates_and_checks_version(self):
        path = stream_store.stream_store_path(self.state)
        self.assertEqual(path.name, 'imp-market-stream.sqlite3')
        self.assertEqual(stream_store.stream_data_path(self.state), self.state)  # not split yet: the state store
        with self.assertRaises(FileNotFoundError):
            stream_store.open_stream_store(path)
        self.assertFalse(path.exists())
        stream_store.create_stream_store(path)
        with self.assertRaises(FileExistsError):
            stream_store.create_stream_store(path)
        self.assertEqual(stream_store.stream_data_path(self.state), path)
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute('PRAGMA auto_vacuum').fetchone()[0], 2)  # INCREMENTAL
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertNotIn('paper_events', tables)
            db.execute("UPDATE stream_store_meta SET value='99' WHERE key='version'")
            db.commit()
        with self.assertRaises(ValueError):
            stream_store.open_stream_store(path, verify=False)

    def test_open_does_not_migrate_state_schema_into_it(self):
        path = stream_store.stream_store_path(self.state)
        stream_store.create_stream_store(path)
        stream_store.open_stream_store(path, verify=True).close()
        with closing(sqlite3.connect(path)) as db:
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertEqual(tables, {*stream_store.STREAM_TABLES, 'payload_dictionaries', 'stream_store_meta'})
        self.assertEqual(receipts.read_receipt(path)['result'], 'ok')

    def test_footprint_counts_both_stores(self):
        alone = stream_store.footprint_bytes(self.state)
        stream_store.create_stream_store(stream_store.stream_store_path(self.state))
        self.assertGreater(stream_store.footprint_bytes(self.state), alone)


class SplitWriterTests(StreamStoreTestBase):
    def test_flush_stage_identifies_blocked_commit_without_acknowledging_rows(self):
        stream_store.create_stream_store(stream_store.stream_store_path(self.state))
        writer = self.open_writer(encode_payloads=False)
        self.assertTrue(writer.submit(quote(1)))
        entered, release = threading.Event(), threading.Event()
        raw = writer.connection._conn

        class BlockCommit:
            def __getattr__(self, name):
                return getattr(raw, name)

            def execute(self, sql, *args):
                if sql == 'COMMIT':
                    entered.set()
                    if not release.wait(3):
                        raise RuntimeError('FIXTURE_COMMIT_WAIT_EXCEEDED')
                return raw.execute(sql, *args)

        worker = threading.Thread(target=writer.flush)
        with patch.object(writer.connection, '_conn', BlockCommit()):
            worker.start()
            try:
                self.assertTrue(entered.wait(2))
                status = writer.status()
                self.assertIn('flush_timing', status)
                timing = status['flush_timing']
                self.assertEqual(timing['active_stage'], 'commit')
                self.assertGreaterEqual(timing['active_seconds'], 0)
                self.assertEqual((status['committed'], status['backlog'], status['unreconciled']), (0, 1, 0))
            finally:
                release.set()
                worker.join(3)
            self.assertFalse(worker.is_alive())
        status = writer.status()
        self.assertEqual((status['committed'], status['backlog'], status['unreconciled']), (1, 0, 0))
        timing = status['flush_timing']
        self.assertIsNone(timing['active_stage'])
        self.assertEqual(timing['active_seconds'], 0)
        self.assertEqual(timing['last_outcome'], 'committed')
        self.assertGreaterEqual(timing['last_seconds']['commit'], 0)
        self.assertEqual(len(self.rows(writer.connection.path)), 1)
        timing['last_seconds']['commit'] = -1
        timing['max_seconds']['commit'] = -1
        self.assertGreaterEqual(writer.status()['flush_timing']['last_seconds']['commit'], 0)
        self.assertGreaterEqual(writer.status()['flush_timing']['max_seconds']['commit'], 0)

    def test_failed_flush_finishes_stage_and_preserves_retry_accounting(self):
        stream_store.create_stream_store(stream_store.stream_store_path(self.state))
        writer = self.open_writer(encode_payloads=False)
        self.assertTrue(writer.submit(quote(2)))
        writer.gap('FIXTURE_BEGIN_GAP')
        with patch.object(writer.connection, 'transaction', side_effect=sqlite3.OperationalError('database is locked')):
            self.assertEqual(writer.flush(), 0)
        status = writer.status()
        self.assertIn('flush_timing', status)
        timing = status['flush_timing']
        self.assertIsNone(timing['active_stage'])
        self.assertEqual(timing['last_outcome'], 'failed')
        self.assertEqual(timing['last_failure_stage'], 'begin')
        self.assertGreaterEqual(timing['last_seconds']['begin'], 0)
        self.assertEqual((status['committed'], status['backlog'], status['unreconciled']), (0, 1, 0))
        self.assertEqual(status['pending_gap_classes'], 1)
        self.assertEqual(writer.flush(), 1)
        self.assertEqual(writer.status()['pending_gap_classes'], 0)
        self.assertEqual(writer.connection.execute("SELECT observations FROM market_stream_gaps WHERE reason='FIXTURE_BEGIN_GAP'").fetchone()[0], 1)
        timing = writer.status()['flush_timing']
        self.assertEqual(timing['last_outcome'], 'committed')
        self.assertEqual(timing['last_failure_stage'], 'begin')
        self.assertGreaterEqual(timing['max_seconds']['begin'], timing['last_seconds']['begin'])

    def test_commit_failure_records_stage_without_acknowledging_rows_or_gaps(self):
        stream_store.create_stream_store(stream_store.stream_store_path(self.state))
        writer = self.open_writer(encode_payloads=False)
        self.assertTrue(writer.submit(quote(3)))
        writer.gap('FIXTURE_GAP')
        raw = writer.connection._conn

        class FailCommit:
            def __getattr__(self, name):
                return getattr(raw, name)

            def execute(self, sql, *args):
                if sql == 'COMMIT':
                    raise sqlite3.OperationalError('database is locked')
                return raw.execute(sql, *args)

        with patch.object(writer.connection, '_conn', FailCommit()):
            self.assertEqual(writer.flush(), 0)
        status = writer.status()
        self.assertEqual(status['flush_timing']['last_failure_stage'], 'commit')
        self.assertEqual(status['flush_timing']['last_outcome'], 'failed')
        self.assertIsNone(status['flush_timing']['active_stage'])
        self.assertEqual((status['committed'], status['backlog'], status['pending_gap_classes'], status['unreconciled']), (0, 1, 1, 0))
        self.assertEqual(self.rows(writer.connection.path), [])
        self.assertEqual(writer.flush(), 1)
        self.assertEqual(writer.status()['pending_gap_classes'], 0)
        self.assertEqual(writer.connection.execute("SELECT observations FROM market_stream_gaps WHERE reason='FIXTURE_GAP'").fetchone()[0], 1)

    def test_full_batch_ends_formation_wait_early(self):
        from market_platform_foundation.market_data import persistence
        stream_store.create_stream_store(stream_store.stream_store_path(self.state))
        writer = self.open_writer(batch_limit=4, encode_payloads=False)
        with patch.object(persistence, 'BATCH_WAIT_SECONDS', 30):
            writer.start()
            for i in range(4): self.assertTrue(writer.submit(quote(i)))
            deadline = time.monotonic() + 3
            while writer.status()['committed'] < 4 and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertEqual(writer.status()['committed'], 4)

    def test_stop_drains_partial_batch_without_waiting_for_formation_deadline(self):
        from market_platform_foundation.market_data import persistence
        stream_store.create_stream_store(stream_store.stream_store_path(self.state))
        writer = self.open_writer(encode_payloads=False)
        entered = threading.Event()
        original_wait = writer._wake.wait
        def wait(timeout=None):
            if timeout is not None and timeout > 1: entered.set()
            return original_wait(timeout)
        with patch.object(persistence, 'BATCH_WAIT_SECONDS', 30), patch.object(writer._wake, 'wait', wait):
            writer.start()
            self.assertTrue(writer.submit(quote(1)))
            self.assertTrue(entered.wait(3))
            writer.stop()
            self.assertTrue(writer._closed)
            self.assertEqual(len(self.rows(writer.connection.path)), 1)
            self.assertEqual(writer.status()['unreconciled'], 0)

    def test_gap_ends_partial_batch_formation_immediately(self):
        from market_platform_foundation.market_data import persistence
        stream_store.create_stream_store(stream_store.stream_store_path(self.state))
        writer = self.open_writer(encode_payloads=False)
        entered = threading.Event()
        original_wait = writer._wake.wait
        def wait(timeout=None):
            if timeout is not None and timeout > 1: entered.set()
            return original_wait(timeout)
        with patch.object(persistence, 'BATCH_WAIT_SECONDS', 30), patch.object(writer._wake, 'wait', wait):
            writer.start(); self.assertTrue(writer.submit(quote(1)))
            self.assertTrue(entered.wait(3))
            writer.gap('FIXTURE_GAP')
            deadline = time.monotonic() + 3
            while writer.status()['committed'] < 1 and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertEqual(writer.status()['committed'], 1)
            self.assertEqual(writer.connection.execute("SELECT observations FROM market_stream_gaps WHERE reason='FIXTURE_GAP'").fetchone()[0], 1)

    def test_byte_budget_ends_formation_before_record_count_limit(self):
        from market_platform_foundation.market_data import persistence
        stream_store.create_stream_store(stream_store.stream_store_path(self.state))
        writer = self.open_writer(encode_payloads=False)
        # A small fixture byte budget exercises the same early-exit condition
        # without constructing multi-MiB records or changing production limits.
        with patch.object(persistence, 'BATCH_WAIT_SECONDS', 30), patch.object(persistence, 'MAX_BATCH_BYTES', 4096):
            writer.start()
            for i in range(2):
                row = quote(i); row['raw_payload']['padding'] = 'x' * 2200
                self.assertTrue(writer.submit(row))
            deadline = time.monotonic() + 3
            while writer.status()['committed'] < 2 and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertEqual(writer.status()['committed'], 2)

    def test_paced_receipts_share_transactions_without_coalescing_records(self):
        stream_store.create_stream_store(stream_store.stream_store_path(self.state))
        writer = self.open_writer(encode_payloads=False)
        raw = writer.connection._conn
        commits = []
        class Proxy:
            def __getattr__(self, name): return getattr(raw, name)
            def execute(self, sql, *args):
                result = raw.execute(sql, *args)
                if sql == 'COMMIT': commits.append(1)
                return result
        writer.connection._conn = Proxy()
        writer.start()
        for i in range(20):
            self.assertTrue(writer.submit(quote(i)))
            time.sleep(.01)
        deadline = time.monotonic() + 3
        while writer.status()['backlog'] and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertEqual(writer.status()['committed'], 20)
        self.assertLessEqual(len(commits), 2, 'one-receipt transactions amplify WAL/checkpoint I/O')
        self.assertEqual(len(self.rows(writer.connection.path)), 20)
        self.assertEqual(writer.status()['unreconciled'], 0)

    def test_slow_checkpoint_does_not_block_row_commits_or_change_identity(self):
        stream_store.create_stream_store(stream_store.stream_store_path(self.state))
        entered, release = threading.Event(), threading.Event()
        original = stream_store.StreamCheckpointWorker._checkpoint
        def slow(worker, db):
            entered.set()
            if not release.wait(4):
                raise RuntimeError('TEST_CHECKPOINT_BARRIER_TIMEOUT')
            return original(worker, db)
        with patch.object(stream_store.StreamCheckpointWorker, '_checkpoint', slow):
            writer = self.open_writer(encode_payloads=False)
            try:
                self.assertTrue(writer.submit(quote(1)))
                self.assertEqual(writer.flush(), 1)
                self.assertTrue(entered.wait(2))
                for i in range(2, 130):
                    self.assertTrue(writer.submit(quote(i)))
                self.assertEqual(writer.flush(), 128)
                self.assertFalse(release.is_set())
                rows = self.rows(writer.connection.path)
                self.assertEqual(len(rows), 129)
                self.assertEqual(len({r[1] for r in rows}), 129)
                self.assertEqual(writer.status()['unreconciled'], 0)
                self.assertEqual(writer.status()['backlog'], 0)
                self.assertTrue(writer.submit(quote(1)))
                self.assertEqual(writer.flush(), 0)
                self.assertEqual(writer.status()['duplicates'], 1)
            finally:
                release.set()
                writer.stop()
            self.assertFalse(writer.status()['checkpoint']['worker_alive'])

    def test_checkpoint_failure_is_visible_without_rejecting_committed_rows(self):
        stream_store.create_stream_store(stream_store.stream_store_path(self.state))
        failed, recovered = threading.Event(), threading.Event()
        original = stream_store.StreamCheckpointWorker._checkpoint
        def fail_once(worker, db):
            if not failed.is_set():
                failed.set()
                raise sqlite3.OperationalError('injected checkpoint failure')
            result = original(worker, db)
            recovered.set()
            return result
        with patch.object(stream_store.StreamCheckpointWorker, '_checkpoint', fail_once):
            writer = self.open_writer(encode_payloads=False)
            writer.submit(quote(1)); self.assertEqual(writer.flush(), 1)
            deadline = time.monotonic() + 2
            while not writer.status()['checkpoint']['failures'] and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertEqual(writer.status()['checkpoint']['failures'], 1)
            self.assertEqual(writer.status()['checkpoint']['error'], 'OperationalError')
            self.assertEqual(writer.status()['committed'], 1)
            self.assertEqual(writer.status()['rejected'], 0)
            writer.submit(quote(2)); self.assertEqual(writer.flush(), 1)
            self.assertTrue(recovered.wait(3))
            self.assertEqual(len(self.rows(writer.connection.path)), 2)
            writer.stop()

    def test_checkpoint_inflight_shutdown_retains_owner_until_joined(self):
        from market_platform_foundation.market_data import persistence
        stream_store.create_stream_store(stream_store.stream_store_path(self.state))
        entered, release = threading.Event(), threading.Event()
        original = stream_store.StreamCheckpointWorker._checkpoint
        def slow(worker, db):
            entered.set()
            if not release.wait(4):
                raise RuntimeError('TEST_CHECKPOINT_BARRIER_TIMEOUT')
            return original(worker, db)
        with patch.object(stream_store.StreamCheckpointWorker, '_checkpoint', slow):
            writer = self.open_writer(encode_payloads=False)
            try:
                writer.submit(quote(1)); self.assertEqual(writer.flush(), 1)
                self.assertTrue(entered.wait(2))
                with patch.object(persistence, 'WORKER_JOIN_SECONDS', .02):
                    writer.stop()
                self.assertEqual(writer.status()['error'], 'SHUTDOWN_INCOMPLETE')
                self.assertFalse(writer._closed)
                with self.assertRaisesRegex(ValueError, 'MARKET_CAPTURE_OWNER_ACTIVE'):
                    persistence.MarketStreamWriter(self.state, sources=('moomoo',), symbols=('AAPL',))
            finally:
                release.set()
                self.assertTrue(writer._checkpoint_worker.join(3))
                writer.stop()
            self.assertTrue(writer._closed)

    def test_checkpoint_worker_never_creates_missing_or_opens_replaced_store(self):
        path = stream_store.stream_store_path(self.state)
        stream_store.create_stream_store(path)
        for candidate, identity in [(path, (-1, -1)), (self.dir / 'missing.sqlite3', (-1, -1))]:
            worker = stream_store.StreamCheckpointWorker(candidate, identity)
            try:
                with patch.object(worker, '_checkpoint') as checkpoint:
                    worker.request()
                    deadline = time.monotonic() + 2
                    while not worker.status()['attempts'] and time.monotonic() < deadline:
                        time.sleep(.01)
                    self.assertEqual(worker.status()['failures'], 1)
                    checkpoint.assert_not_called()
                    if candidate == path:
                        self.assertEqual(worker.status()['error'], 'MARKET_STORAGE_REPLACED')
                    else:
                        self.assertFalse(candidate.exists())
            finally:
                worker.request_stop()
                self.assertTrue(worker.join(2))

    def test_split_checkpoint_fallback_is_bounded_and_off_the_normal_commit_path(self):
        from market_platform_foundation.market_data.persistence import WAL_SIZE_LIMIT_BYTES
        stream_store.create_stream_store(stream_store.stream_store_path(self.state))
        writer = self.open_writer()
        pages = writer.connection.execute('PRAGMA wal_autocheckpoint').fetchone()[0]
        page_bytes = writer.connection.execute('PRAGMA page_size').fetchone()[0]
        self.assertGreater(pages, 1000, 'ordinary commits still perform the slow automatic checkpoint')
        self.assertLessEqual(32 + pages * (page_bytes + 24), WAL_SIZE_LIMIT_BYTES)
        self.assertEqual(writer.connection.execute('PRAGMA synchronous').fetchone()[0], 1)
        self.assertEqual(writer.connection.execute('PRAGMA journal_mode').fetchone()[0], 'wal')

    def test_unsplit_writer_keeps_its_existing_checkpoint_policy(self):
        writer = self.open_writer()
        self.assertEqual(writer.connection.execute('PRAGMA wal_autocheckpoint').fetchone()[0], 1000)
        self.assertEqual(writer.status()['batch_wait_seconds'], 0.0)

    def test_dictionary_sample_work_is_bounded_by_recent_rowid_window(self):
        """A missing rare scope must not walk the provider's entire history index."""
        from market_platform_foundation.market_data.persistence import DICTIONARY_SAMPLE_WINDOW_ROWS
        path = stream_store.stream_store_path(self.state)
        stream_store.create_stream_store(path)
        writer = self.open_writer()
        # A small payload keeps this scale regression below a few MiB. These older
        # rows have the same provider but a different capability from the sample.
        with writer.connection.transaction():
            writer.connection.executemany(
                'INSERT INTO market_stream_records VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                [(f'old-{i}', 'moomoo', 'AAPL', 'US_EQUITY_TICKS', i, None, i+1,
                  None, i+1, str(i), '{}') for i in range(60000)])
        # No plain L1 rows: the sampler must examine at most its rowid window.
        row = {'provider': 'moomoo', 'capability': 'US_EQUITY_L1'}
        vm_calls = 0
        def progress():
            nonlocal vm_calls
            vm_calls += 1
            return 0
        writer.connection._conn.set_progress_handler(progress, 100)
        try:
            # Pin SELECTs to this instrumented connection instead of a pooled
            # connection. Query text/planner and returned samples are unchanged.
            with writer.connection._lock:
                writer._prepare_dictionaries([row])
        finally:
            writer.connection._conn.set_progress_handler(None, 0)
        # Seven VM instructions per recent row plus setup; old history must not
        # affect this bound. A provider-index scan exceeds it on this fixture.
        self.assertLess(vm_calls * 100, DICTIONARY_SAMPLE_WINDOW_ROWS * 8)
        self.assertIsNone(writer._codec.for_scope('market_stream:moomoo:US_EQUITY_L1'))

    def test_dictionary_samples_preserve_recent_scope_order_and_exact_payload(self):
        from market_platform_foundation.market_data.persistence import DICTIONARY_SAMPLE_WINDOW_ROWS
        path = stream_store.stream_store_path(self.state)
        stream_store.create_stream_store(path)
        writer = self.open_writer()
        # Sparse rowids stand for aged-out history without a large fixture. Only
        # the most recent same-provider/capability plain rows may train the codec.
        rows = [(1, 'old', 'moomoo', 'AAPL', 'US_EQUITY_L1', '{}')]
        rows += [(DICTIONARY_SAMPLE_WINDOW_ROWS+i, f'valid-{i}', 'moomoo', 'AAPL',
                  'US_EQUITY_L1', json.dumps(quote(i))) for i in range(100, 170)]
        rows += [(DICTIONARY_SAMPLE_WINDOW_ROWS+200, 'other', 'moomoo', 'MSFT',
                  'US_EQUITY_TICKS', '{}')]
        with writer.connection.transaction():
            for rid, identity, provider, symbol, capability, payload in rows:
                writer.connection.execute('INSERT INTO market_stream_records '
                    '(rowid,record_id,provider,symbol,capability,event_ns,received_ns,persisted_ns,source_identity,payload_json) '
                    'VALUES (?,?,?,?,?,1,1,1,?,?)',
                    (rid, identity, provider, symbol, capability, identity, payload))
        writer._prepare_dictionaries([{'provider':'moomoo', 'capability':'US_EQUITY_L1'}])
        found = writer._codec.for_scope('market_stream:moomoo:US_EQUITY_L1')
        expected = codec.build_dictionary([json.dumps(quote(i)) for i in range(106, 170)])
        self.assertEqual(found[1], expected)
        self.assertTrue(writer.submit(quote(1000)))
        self.assertEqual(writer.flush(), 1)
        value = self.rows(path)[-1][2]
        self.assertTrue(codec.is_encoded(value))
        self.assertEqual(json.loads(writer._codec.decode(value))['raw_payload'], quote(1000)['raw_payload'])

    def test_unsplit_store_keeps_plain_rows_in_state_store(self):
        writer = self.open_writer()
        self.assertFalse(writer.split)
        self.assertTrue(writer.submit(quote(1)))
        self.assertEqual(writer.flush(), 1)
        self.assertIsInstance(self.rows(self.state)[0][2], str)

    def test_split_store_compresses_after_dictionary_and_decodes_exactly(self):
        path = stream_store.stream_store_path(self.state)
        stream_store.create_stream_store(path)
        writer = self.open_writer()
        self.assertTrue(writer.split)
        self.assertEqual(writer.connection.path, path)
        for i in range(codec.SAMPLE_ROWS):
            self.assertTrue(writer.submit(quote(i)))
        while writer.flush():
            pass
        self.assertEqual(self.rows(self.state), [])  # nothing lands in the state store
        self.assertTrue(all(isinstance(r[2], str) for r in self.rows(path)))  # no dictionary yet: plain
        for i in range(100, 140):
            self.assertTrue(writer.submit(quote(i)))
        while writer.flush():
            pass
        rows = self.rows(path)
        compressed = [r for r in rows if isinstance(r[2], bytes)]
        self.assertEqual(len(compressed), 40)
        writer.stop()
        self.writer = None
        with closing(sqlite3.connect(path)) as db:
            reader = codec.PayloadCodec(db)
            for _, record_id, value in compressed:
                text = reader.decode(value)
                body = json.loads(text)
                self.assertEqual(body['capability'], 'US_EQUITY_L1')
                self.assertLess(len(value), len(text.encode()))
        # The same receipt written plain has the same record_id: identity never depends on storage.
        plain_writer_dir = tempfile.TemporaryDirectory()
        try:
            other = Path(plain_writer_dir.name) / 'imp-state.sqlite3'
            with LocalStateConnection(other):
                pass
            from market_platform_foundation.market_data.persistence import MarketStreamWriter
            w = MarketStreamWriter(other, sources=('moomoo',), symbols=('AAPL',))
            w.submit(quote(120))
            w.flush()
            w.stop()
            plain_id = self.rows(other)[0][1]
        finally:
            plain_writer_dir.cleanup()
        self.assertIn(plain_id, {r[1] for r in rows})

    def test_codec_switch_off_keeps_split_rows_plain(self):
        stream_store.create_stream_store(stream_store.stream_store_path(self.state))
        with patch.dict(os.environ, {'IMP_MARKET_PAYLOAD_CODEC': '0'}):
            writer = self.open_writer()
        for i in range(codec.SAMPLE_ROWS + 10):
            writer.submit(quote(i))
        while writer.flush():
            pass
        rows = self.rows(stream_store.stream_store_path(self.state))
        self.assertEqual(len(rows), codec.SAMPLE_ROWS + 10)
        self.assertTrue(all(isinstance(r[2], str) for r in rows))

    def test_failed_dictionary_commit_leaves_rows_plain_and_decodable(self):
        stream_store.create_stream_store(stream_store.stream_store_path(self.state))
        writer = self.open_writer()
        for i in range(codec.SAMPLE_ROWS):
            writer.submit(quote(i))
        while writer.flush():
            pass
        with patch.object(codec.PayloadCodec, 'create', side_effect=sqlite3.OperationalError('disk I/O error')):
            for i in range(100, 110):
                writer.submit(quote(i))
            while writer.flush():
                pass
        self.assertTrue(all(isinstance(r[2], str) for r in self.rows(stream_store.stream_store_path(self.state))))


class CoverageDecodeTests(unittest.TestCase):
    def test_coverage_reader_decodes_compressed_and_plain_records(self):
        with tempfile.TemporaryDirectory() as tmp, LocalStateConnection(Path(tmp) / 'imp-state.sqlite3') as conn:
            ledger = CoverageLedger(conn)
            ledger.append('r1', 'run', {'scope': 'CRYPTO', 'rows': 621})
            pc = codec.PayloadCodec(conn)
            samples = [json.dumps({'kind': 'batch', 'i': i, 'evidence': 'x' * 200}) for i in range(40)]
            with conn.transaction():
                pc.create('coverage', samples)
                blob = pc.encode('coverage', json.dumps({'kind': 'batch', 'i': 99, 'evidence': 'x' * 200},
                                                        sort_keys=True, separators=(',', ':')))
                self.assertTrue(codec.is_encoded(blob))
                conn.execute('INSERT INTO ai_screener_coverage_records VALUES (?,?,?,?)', ('r1', 1, 'batch', blob))
            records = CoverageLedger(conn).records('r1')
        self.assertEqual([r['kind'] for r in records], ['run', 'batch'])
        self.assertEqual(records[1]['i'], 99)

    def fill_ledger(self, conn, runs=40):
        ledger = CoverageLedger(conn)
        expected = {}
        for n in range(runs):
            run = f'run-{n}'
            expected[run] = [{'scope': 'CRYPTO', 'n': n, 'evidence': ['BTC/USD', 'ETH/USD'] * 20},
                             {'batch': n, 'rows': [{'instrument_id': f'X{i}', 'class': 'AI_EVALUATED'} for i in range(30)]}]
            ledger.append(run, 'run', expected[run][0])
            ledger.append(run, 'batch', expected[run][1])
        return ledger, expected

    def stored_types(self, conn):
        return dict(conn.execute("SELECT typeof(payload), COUNT(*) FROM ai_screener_coverage_records "
                                 "GROUP BY typeof(payload)").fetchall())

    def test_coverage_writes_are_compressed_once_a_kind_has_samples_and_read_back_exactly(self):
        with tempfile.TemporaryDirectory() as tmp, LocalStateConnection(Path(tmp) / 'imp-state.sqlite3') as conn:
            ledger, expected = self.fill_ledger(conn, runs=80)
            types = self.stored_types(conn)
            self.assertGreater(types.get('blob', 0), 0)
            self.assertGreater(types.get('text', 0), 0)  # the first records of each kind, before its dictionary
            for run, payloads in expected.items():
                got = [{k: v for k, v in r.items() if k not in ('seq', 'kind')} for r in CoverageLedger(conn).records(run)]
                self.assertEqual(got, payloads)

    def test_coverage_codec_switch_off_keeps_records_plain(self):
        with tempfile.TemporaryDirectory() as tmp, LocalStateConnection(Path(tmp) / 'imp-state.sqlite3') as conn, \
                patch.dict('os.environ', {'IMP_COVERAGE_PAYLOAD_CODEC': '0'}):
            self.fill_ledger(conn, runs=80)
            self.assertEqual(set(self.stored_types(conn)), {'text'})

    def test_a_failing_dictionary_never_fails_the_append(self):
        with tempfile.TemporaryDirectory() as tmp, LocalStateConnection(Path(tmp) / 'imp-state.sqlite3') as conn, \
                patch.object(codec.PayloadCodec, 'create', side_effect=RuntimeError('boom')):
            ledger, expected = self.fill_ledger(conn, runs=80)
            self.assertEqual(set(self.stored_types(conn)), {'text'})
            self.assertEqual(len(CoverageLedger(conn).records('run-79')), 2)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sqlite_schema WHERE name='payload_dictionaries'")
                             .fetchone()[0], 0)


class SplitToolTests(StreamStoreTestBase):
    def fill(self, count=300):
        writer = self.open_writer()
        for i in range(count):
            writer.submit(quote(i, 'AAPL' if i % 3 else 'MSFT'))
            if i % 200 == 199:
                writer.flush()
        while writer.flush():
            pass
        writer.stop()
        self.writer = None
        with closing(sqlite3.connect(self.state)) as db:
            self.source = db.execute('SELECT rowid,* FROM market_stream_records ORDER BY rowid').fetchall()
            self.small = {t: db.execute(f'SELECT * FROM {t} ORDER BY rowid').fetchall() for t in split.SMALL_TABLES}
        LocalStateConnection(self.state, verify=True).close()  # a fresh receipt, as the night tool requires

    def test_split_moves_rows_compressed_and_compacts_state_in_place(self):
        self.check_split()

    def test_in_memory_split_gives_the_same_result_and_keeps_wal(self):
        result = self.check_split(in_memory=True)
        self.assertEqual(result['shrink']['journal_mode'], 'wal')
        self.assertEqual(result['load']['bytes'], result['shrink']['bytes_before'])
        self.assertGreater(result['shrink']['table_counts']['schema_meta'], 0)

    def test_in_memory_split_can_reuse_an_untouched_backup(self):
        self.fill(120)
        backup = split._copy_with_hash(self.state, self.dir / 'earlier' / self.state.name)
        result = split.run(self.state, backup_dir=None, evidence=None, any_time=True, log=lambda *a, **k: None,
                           in_memory=True, reuse_backup=Path(backup['path']), reuse_backup_sha256=backup['sha256'])
        self.assertTrue(result['backup']['reused'])
        self.assertEqual(result['copy']['rows'], len(self.source))

    def test_reused_backup_is_refused_once_the_store_was_written_after_it(self):
        self.fill(30)
        copy = self.dir / 'earlier' / self.state.name
        split._copy_with_hash(self.state, copy)
        stat = copy.stat()
        os.utime(self.state, (stat.st_atime, stat.st_ctime + 10))
        with self.assertRaisesRegex(split.SplitError, 'STATE_STORE_WRITTEN_AFTER_BACKUP'):
            split.run(self.state, backup_dir=None, evidence=None, any_time=True, log=lambda *a, **k: None,
                      in_memory=True, reuse_backup=copy)

    def test_in_memory_verify_mismatch_leaves_the_file_untouched(self):
        self.fill(120)
        before = self.state.read_bytes()
        real = codec.PayloadCodec.decode

        def damaged(self_, value):
            return real(self_, value).replace('N/A', 'n/a', 1)

        with patch.object(codec.PayloadCodec, 'decode', damaged):
            with self.assertRaises(split.SplitError):
                split.run(self.state, backup_dir=None, evidence=None, any_time=True, log=lambda *a, **k: None,
                          in_memory=True)
        self.assertEqual(self.state.read_bytes(), before)
        self.assertFalse(stream_store.stream_store_path(self.state).exists())

    def check_split(self, **options):
        self.fill()
        identity = split._identity(self.state)
        evidence = self.dir / 'evidence.json'
        result = split.run(self.state, backup_dir=self.dir / 'backup', evidence=evidence, any_time=True,
                           log=lambda *a, **k: None, **options)
        self.assertEqual(json.loads(evidence.read_text())['stage'], 'COMPLETE')
        self.assertEqual(result['copy']['rows'], len(self.source))
        self.assertGreater(result['copy']['encoded_rows'], 0)
        stream = stream_store.stream_store_path(self.state)
        self.assertFalse((self.dir / split.PARTIAL_NAME).exists())
        with closing(sqlite3.connect(stream)) as db:
            copied = db.execute('SELECT rowid,* FROM market_stream_records ORDER BY rowid').fetchall()
            small = {t: db.execute(f'SELECT * FROM {t} ORDER BY rowid').fetchall() for t in split.SMALL_TABLES}
            reader = codec.PayloadCodec(db)
            decoded = [(*row[:11], reader.decode(row[11])) for row in copied]
        self.assertEqual(decoded, self.source)  # every column, every rowid, byte-exact payloads
        self.assertEqual(small, self.small)
        with closing(sqlite3.connect(self.state)) as db:
            for table in stream_store.STREAM_TABLES:
                self.assertEqual(db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0], 0)
        self.assertEqual(split._identity(self.state), identity)  # same file: the collector's pin still holds
        with LocalStateConnection(self.state, require_existing=True) as conn:
            self.assertEqual(conn.schema_version(), SCHEMA_VERSION)
            self.assertEqual(conn.verification['mode'], 'RECEIPT')
        self.assertIsNone(receipts.receipt_problem(stream))
        backup = Path(result['backup']['path'])
        with closing(sqlite3.connect(backup)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM market_stream_records').fetchone()[0], len(self.source))
        # The writer now follows the split file and keeps the rowid series going.
        writer = self.open_writer()
        self.assertTrue(writer.split)
        writer.submit(quote(999))
        writer.flush()
        self.assertGreater(self.rows(stream)[-1][0], self.source[-1][0])
        self.assertTrue(codec.is_encoded(self.rows(stream)[-1][2]))
        return result

    def test_verify_mismatch_aborts_before_state_store_changes(self):
        self.fill(120)
        real = codec.PayloadCodec.decode

        def damaged(self_, value):
            text = real(self_, value)
            return text.replace('N/A', 'n/a', 1)

        with patch.object(codec.PayloadCodec, 'decode', damaged):
            with self.assertRaises(split.SplitError):
                split.run(self.state, backup_dir=None, evidence=None, any_time=True, log=lambda *a, **k: None)
        self.assertFalse(stream_store.stream_store_path(self.state).exists())
        with closing(sqlite3.connect(self.state)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM market_stream_records').fetchone()[0], len(self.source))

    def test_refuses_without_fresh_receipt_or_with_running_writer(self):
        self.fill(10)
        receipts.invalidate(self.state, 'TEST')
        with self.assertRaisesRegex(split.SplitError, 'STATE_RECEIPT_NOT_FRESH'):
            split.run(self.state, backup_dir=None, evidence=None, any_time=True, log=lambda *a, **k: None)
        LocalStateConnection(self.state, verify=True).close()
        writer = self.open_writer()
        writer.submit(quote(500))
        writer.flush()  # holds the owner lock and an open run
        with self.assertRaises(split.SplitError):
            split.run(self.state, backup_dir=None, evidence=None, any_time=True, log=lambda *a, **k: None)

    def test_night_window(self):
        import datetime
        self.assertTrue(split.in_night_window(datetime.datetime(2026, 10, 27, 20, 1)))
        self.assertTrue(split.in_night_window(datetime.datetime(2026, 10, 28, 3, 44)))
        self.assertFalse(split.in_night_window(datetime.datetime(2026, 10, 28, 3, 45)))
        self.assertFalse(split.in_night_window(datetime.datetime(2026, 10, 27, 19, 59)))


class CoverageCompactionToolTests(unittest.TestCase):
    def test_existing_plain_records_are_compressed_exactly_in_place(self):
        from tools.platform import compact_coverage_ledger as compact
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / 'imp-state.sqlite3'
            with LocalStateConnection(state) as conn, patch.dict('os.environ', {'IMP_COVERAGE_PAYLOAD_CODEC': '0'}):
                _, expected = CoverageDecodeTests.fill_ledger(None, conn, runs=60)
            LocalStateConnection(state, verify=True).close()
            identity = split._identity(state)
            result = compact.run(state, backup_dir=Path(tmp) / 'backup', evidence=Path(tmp) / 'e.json', any_time=True,
                                 log=lambda *a, **k: None)
            self.assertEqual(result['compress']['rows'], 120)
            self.assertGreater(result['compress']['converted'], 100)
            self.assertEqual(split._identity(state), identity)
            self.assertIsNone(receipts.receipt_problem(state))
            with LocalStateConnection(state, require_existing=True) as conn:
                self.assertEqual(conn.verification['mode'], 'RECEIPT')
                kinds = dict(conn.execute("SELECT typeof(payload), COUNT(*) FROM ai_screener_coverage_records "
                                          "GROUP BY 1").fetchall())
                self.assertGreater(kinds.get('blob', 0), 100)
                for run, payloads in expected.items():
                    got = [{k: v for k, v in r.items() if k not in ('seq', 'kind')}
                           for r in CoverageLedger(conn).records(run)]
                    self.assertEqual(got, payloads)
                # The live ledger reuses the tool's dictionaries for new records.
                CoverageLedger(conn).append('run-new', 'run', {'scope': 'CRYPTO', 'n': 1,
                                                               'evidence': ['BTC/USD', 'ETH/USD'] * 20})
                self.assertEqual(conn.execute("SELECT typeof(payload) FROM ai_screener_coverage_records "
                                              "WHERE run_id='run-new'").fetchone()[0], 'blob')

    def test_a_verify_mismatch_leaves_the_file_untouched(self):
        from tools.platform import compact_coverage_ledger as compact
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / 'imp-state.sqlite3'
            with LocalStateConnection(state) as conn, patch.dict('os.environ', {'IMP_COVERAGE_PAYLOAD_CODEC': '0'}):
                CoverageDecodeTests.fill_ledger(None, conn, runs=40)
            LocalStateConnection(state, verify=True).close()
            before = state.read_bytes()
            real = codec.PayloadCodec.decode
            calls = {'n': 0}

            def damaged(self_, value):
                text = real(self_, value)
                if not isinstance(value, str):
                    calls['n'] += 1
                    return text.replace('CRYPTO', 'crypto', 1)
                return text

            with patch.object(codec.PayloadCodec, 'decode', damaged):
                with self.assertRaises(split.SplitError):
                    compact.run(state, backup_dir=None, evidence=None, any_time=True, log=lambda *a, **k: None)
            self.assertGreater(calls['n'], 0)
            self.assertEqual(state.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
