"""Stream store archive and trim (2026-11-06): old rows move to verified archive files; the live file never shrinks."""
import datetime
import json
import os
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from zoneinfo import ZoneInfo

from market_platform_foundation.local_state import integrity_receipt as receipts
from market_platform_foundation.local_state import payload_codec as codec
from market_platform_foundation.local_state.connection import LocalStateConnection
from market_platform_foundation.market_data import stream_store
from tools.platform import archive_stream_store as archive

DAY_NS = 86_400 * 10**9


def quote(i, received_ns, symbol='AAPL'):
    return {'provider': 'moomoo', 'instrument_id': symbol, 'provider_symbol': f'US.{symbol}',
            'capability': 'US_EQUITY_L1',
            'clocks': {'event_time_ns': received_ns - 1_000, 'provider_time_ns': None, 'received_time_ns': received_ns},
            'raw_payload': {'code': f'US.{symbol}', 'last_price': 190 + i / 100, 'bid_price': 189.9, 'ask_price': 190.1,
                            'volume': 1000 + i, 'delta': 'N/A', 'gamma': 'N/A', 'vega': 'N/A', 'theta': 'N/A',
                            'data_time': f'16:00:{i % 60:02d}'}}


def quiet(*args, **kwargs):
    pass


class StreamArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        self.state = self.dir / 'state' / 'imp-state.sqlite3'
        self.state.parent.mkdir()
        with LocalStateConnection(self.state):
            pass
        self.stream = stream_store.stream_store_path(self.state)
        stream_store.create_stream_store(self.stream)
        self.archive_dir = self.dir / 'archive'
        self.now_ns = time.time_ns()

    def tearDown(self):
        self.temp.cleanup()

    def fill(self, old=300, recent=100):
        from market_platform_foundation.market_data.persistence import MarketStreamWriter

        writer = MarketStreamWriter(self.state, sources=('moomoo',), symbols=('AAPL', 'MSFT'))
        try:
            for i in range(old):
                writer.submit(quote(i, self.now_ns - 30 * DAY_NS + i * 10**9, 'AAPL' if i % 3 else 'MSFT'))
                if i % 100 == 99:
                    writer.flush()
            for i in range(recent):
                writer.submit(quote(10_000 + i, self.now_ns - DAY_NS + i * 10**9))
            while writer.flush():
                pass
        finally:
            writer.stop()
        stream_store.open_stream_store(self.stream, verify=True).close()  # a fresh receipt, as in production

    def rows(self, path=None):
        with closing(sqlite3.connect(path or self.stream)) as db:
            return db.execute('SELECT rowid,* FROM market_stream_records ORDER BY rowid').fetchall()

    def run_archive(self, **kwargs):
        return archive.run(self.stream, self.archive_dir, keep_days=14, any_time=True, log=quiet, pause=0, **kwargs)

    def test_archives_old_rows_verified_and_trims_them_without_shrinking_the_file(self):
        self.fill()
        before = self.rows()
        cutoff = archive.cutoff_ns(14)
        old = [r for r in before if r[7] < cutoff]
        self.assertEqual(len(old), 300)
        self.assertTrue(any(isinstance(r[11], bytes) for r in old))  # compressed rows are archived as stored
        identity, size = (self.stream.stat().st_dev, self.stream.stat().st_ino), self.stream.stat().st_size
        self.assertIsNone(receipts.receipt_problem(self.stream))

        evidence = self.dir / 'evidence.json'
        result = self.run_archive(evidence=evidence)

        self.assertEqual(result['stage'], 'COMPLETE')
        self.assertEqual(json.loads(evidence.read_text())['stage'], 'COMPLETE')
        path = Path(result['archive']['path'])
        self.assertEqual(self.rows(path), old)  # same rowids, same bytes
        self.assertEqual(self.rows(), [r for r in before if r[7] >= cutoff])
        self.assertEqual(result['trim']['deleted'], 300)
        with closing(sqlite3.connect(path)) as db:
            reader = codec.PayloadCodec(db)
            for row in db.execute('SELECT payload_json FROM market_stream_records'):
                self.assertEqual(json.loads(reader.decode(row[0]))['capability'], 'US_EQUITY_L1')
            meta = dict(db.execute('SELECT key, value FROM stream_store_meta'))
            self.assertEqual((meta['kind'], meta['rows']), ('archive', '300'))
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
        self.assertEqual((self.stream.stat().st_dev, self.stream.stat().st_ino), identity)
        self.assertGreaterEqual(self.stream.stat().st_size, size)
        self.assertIsNone(receipts.receipt_problem(self.stream))  # the receipt still stands: no restart full scan
        index = json.loads((self.archive_dir / archive.INDEX_NAME).read_text())['archives']
        self.assertEqual([(a['file'], a['rows'], a['trimmed']) for a in index], [(path.name, 300, True)])
        self.assertEqual(index[0]['sha256'], archive._file_sha256(path))
        self.assertFalse(list(self.archive_dir.glob('*.partial.sqlite3')))

    def test_freed_pages_are_reused_so_the_file_stops_growing(self):
        self.fill(old=600, recent=0)
        self.run_archive()
        size = self.stream.stat().st_size
        from market_platform_foundation.market_data.persistence import MarketStreamWriter

        writer = MarketStreamWriter(self.state, sources=('moomoo',), symbols=('AAPL', 'MSFT'))
        try:
            for i in range(300):
                writer.submit(quote(20_000 + i, self.now_ns + i))
            while writer.flush():
                pass
        finally:
            writer.stop()
        with closing(sqlite3.connect(self.stream)) as db:
            db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        self.assertEqual(self.stream.stat().st_size, size)

    def test_restore_puts_every_row_back_with_its_rowid(self):
        self.fill()
        before = self.rows()
        result = self.run_archive()
        restored = archive.restore(self.stream, Path(result['archive']['path']), log=quiet)
        self.assertEqual((restored['rows'], restored['inserted'], restored['present']), (300, 300, 300))
        self.assertEqual(self.rows(), before)

    def test_nothing_old_enough_leaves_no_files(self):
        self.fill(old=0, recent=50)
        result = self.run_archive()
        self.assertEqual(result['stage'], 'NOTHING_TO_ARCHIVE')
        self.assertEqual(len(self.rows()), 50)
        self.assertFalse(list(self.archive_dir.glob('*.sqlite3*')))

    def test_trim_never_deletes_a_live_row_whose_record_id_differs(self):
        self.fill()
        cutoff = archive.cutoff_ns(14)
        partial = self.archive_dir / 'x.partial.sqlite3'
        self.archive_dir.mkdir()
        built = archive.build(self.stream, partial, cutoff, log=quiet)
        published = archive._publish(partial, self.archive_dir, built, cutoff)
        rowid = built['first_rowid'] + 150
        with closing(sqlite3.connect(self.stream)) as db:
            db.execute("UPDATE market_stream_records SET record_id='tampered' WHERE rowid=?", (rowid,))
            db.commit()
        before = self.rows()
        with self.assertRaisesRegex(archive.ArchiveError, 'TRIM_ROW_MISMATCH'):
            archive.trim(self.stream, Path(published['path']), log=quiet, pause=0)
        remaining = self.rows()
        self.assertIn(rowid, [r[0] for r in remaining])  # the mismatching batch rolled back
        self.assertEqual(remaining, [r for r in before if r[0] >= remaining[0][0]])

    def test_trim_pauses_at_the_window_end_and_resumes(self):
        self.fill()
        cutoff = archive.cutoff_ns(14)
        self.archive_dir.mkdir()
        partial = self.archive_dir / 'x.partial.sqlite3'
        built = archive.build(self.stream, partial, cutoff, log=quiet)
        path = Path(archive._publish(partial, self.archive_dir, built, cutoff)['path'])
        paused = archive.trim(self.stream, path, log=quiet, pause=0, until=time.time() - 1)
        self.assertEqual((paused['stopped_at_window_end'], paused['deleted']), (True, 0))
        done = archive.resume_trim(self.stream, path, any_time=True, log=quiet, pause=0)
        self.assertEqual(done['trim']['deleted'], 300)
        self.assertTrue(json.loads((self.archive_dir / archive.INDEX_NAME).read_text())['archives'][0]['trimmed'])
        again = archive.resume_trim(self.stream, path, any_time=True, log=quiet, pause=0)  # idempotent
        self.assertEqual(again['trim']['deleted'], 0)

    def test_refuses_another_drive_the_state_dir_and_a_running_check(self):
        self.fill(old=10, recent=0)
        if os.name == 'nt':  # drive letters exist only on Windows, where the tool runs
            with self.assertRaisesRegex(archive.ArchiveError, 'NOT_ON_THE_STORE_DRIVE'):
                archive.run(self.stream, Path('Q:/imp-archive'), any_time=True, log=quiet)
        with self.assertRaisesRegex(archive.ArchiveError, 'ARCHIVE_DIR_IS_THE_STATE_DIR'):
            archive.run(self.stream, self.stream.parent, any_time=True, log=quiet)
        lock = receipts.VerifyLock(self.stream)
        self.assertTrue(lock.acquire(blocking=False))
        try:
            with self.assertRaisesRegex(archive.ArchiveError, 'INTEGRITY_CHECK_LOCK_HELD'):
                self.run_archive()
        finally:
            lock.release()
        receipts.status_path(self.stream).write_text(json.dumps(
            {'state': receipts.VERIFYING, 'pid': 1, 'heartbeat_epoch': time.time(), 'started_epoch': time.time(),
             'schema': receipts.STATUS_SCHEMA}), encoding='utf-8')
        with self.assertRaisesRegex(archive.ArchiveError, 'INTEGRITY_CHECK_RUNNING'):
            self.run_archive()
        self.assertEqual(len(self.rows()), 10)

    def test_the_writer_keeps_committing_while_rows_are_trimmed(self):
        import threading
        from market_platform_foundation.market_data.persistence import MarketStreamWriter

        self.fill(old=2_000, recent=0)
        writer = MarketStreamWriter(self.state, sources=('moomoo',), symbols=('AAPL', 'MSFT'))
        writer.start()
        outcome = {}
        trimmer = threading.Thread(target=lambda: outcome.update(self.run_archive()))
        try:
            trimmer.start()
            for i in range(400):
                self.assertTrue(writer.submit(quote(30_000 + i, self.now_ns + i)))
                time.sleep(0.002)
            trimmer.join(60)
        finally:
            writer.stop()
        self.assertEqual(outcome.get('stage'), 'COMPLETE')
        self.assertEqual(outcome['trim']['deleted'], 2_000)
        live = self.rows()
        self.assertEqual(len(live), 400)  # every new receipt committed; every old row archived and gone
        self.assertTrue(all(r[7] >= archive.cutoff_ns(14) for r in live))

    def test_window_is_closed_market_days_04_to_20_new_york(self):
        ny = ZoneInfo('America/New_York')
        saturday, monday = datetime.date(2026, 11, 7), datetime.date(2026, 11, 9)
        at = lambda day, h, m=0: datetime.datetime(day.year, day.month, day.day, h, m, tzinfo=ny)
        self.assertTrue(archive.in_window(at(saturday, 10)))
        self.assertTrue(archive.in_window(at(saturday, 4)))
        self.assertFalse(archive.in_window(at(saturday, 3, 59)))
        self.assertFalse(archive.in_window(at(saturday, 20)))
        self.assertFalse(archive.in_window(at(monday, 10)))  # a trading day: the collector is busy
        self.assertTrue(archive.in_window(at(datetime.date(2026, 11, 26), 12)))  # Thanksgiving: market closed

    def test_plan_estimates_without_writing(self):
        self.fill()
        mtime = self.stream.stat().st_mtime
        result = archive.plan(self.stream, keep_days=14)
        self.assertEqual(result['estimated_rows_to_archive'], 300)
        self.assertEqual(self.stream.stat().st_mtime, mtime)


if __name__ == '__main__':
    unittest.main()
