"""Verified backups of the market stream store (Founder Decision 04-A, 2026-11-13).

A copy becomes a recovery point only after it matches its snapshot, survives an isolated restore through the stream
store's own reader and passes the integrity check; every other outcome is recorded and leaves nothing published.
Disposable stores only: no live store, collector or Paper ledger is touched.
"""
import hashlib
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from market_platform_foundation.local_state import integrity_receipt as receipts
from market_platform_foundation.local_state.payload_codec import PayloadCodec, stream_scope
from market_platform_foundation.market_data import stream_store
from tools.platform import backup_stream_store as backup
from tools.platform.backup_stream_store import BackupLock, Layout, Limits

UNSUPERVISED = {key: value for key, value in os.environ.items()
                if key not in ('IMP_PF01_SUPERVISOR_OWNER', 'IMP_STATE_VERIFY_MAX_AGE_HOURS')}
STREAMS = (('MOOMOO_OPEND', 'AAPL', 'US_EQUITY_L1'), ('MOOMOO_OPEND', 'MSFT', 'US_EQUITY_L1'),
           ('KRAKEN', 'BTC/USD', 'CRYPTO_TRADES'))
# The fixture is far smaller than the live store, so the copy runs in many small steps.
TEST_LIMITS = Limits(allow_same_volume=True, fixture=True, read_mib_s=0, step_pages=4, min_free_gib=0)


def eastern_epoch(year, month, day, hour, minute):
    from datetime import datetime

    try:
        from zoneinfo import ZoneInfo

        return datetime(year, month, day, hour, minute, tzinfo=ZoneInfo('America/New_York')).timestamp()
    except Exception:  # noqa: BLE001 - the tool falls back to local time the same way
        return datetime(year, month, day, hour, minute).timestamp()


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Writer:
    """The collector's part: inserts rows into the store on its own connection and commits each batch."""

    def __init__(self, path):
        self.db = sqlite3.connect(str(path), isolation_level=None)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.codec = PayloadCodec(self.db)
        self.serial = 0

    def insert(self, count, *, stream=0, body=''):
        provider, symbol, capability = STREAMS[stream]
        self.db.execute('BEGIN IMMEDIATE')
        last = None
        for _ in range(count):
            self.serial += 1
            payload = json.dumps({'symbol': symbol, 'price': 100 + self.serial % 7, 'n': self.serial, 'pad': body,
                                  'bid': 'N/A', 'ask': 'N/A'}, sort_keys=True)
            last = hashlib.sha256(f'{stream}:{self.serial}'.encode()).hexdigest()
            stored = self.codec.encode(stream_scope(provider, capability), payload)
            ns = 1_800_000_000_000_000_000 + self.serial
            self.db.execute('INSERT INTO market_stream_records VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                            (last, provider, symbol, capability, ns, ns, ns + 5, ns + 6, ns + 9,
                             f'receipt:{ns}', stored))
        self.db.execute('INSERT INTO market_stream_checkpoints VALUES (?,?,?,?,?) ON CONFLICT(stream_id) DO UPDATE '
                        'SET event_ns=excluded.event_ns, received_ns=excluded.received_ns, '
                        'commit_ns=excluded.commit_ns, last_record_id=excluded.last_record_id',
                        (f'{provider}:{symbol}:{capability}', ns, ns + 5, ns + 9, last))
        self.db.execute('COMMIT')

    def dictionary(self, stream):
        provider, _, capability = STREAMS[stream]
        rows = self.db.execute('SELECT payload_json FROM market_stream_records WHERE provider=? AND capability=? '
                               "AND typeof(payload_json)='text' ORDER BY rowid", (provider, capability)).fetchall()
        self.db.execute('BEGIN IMMEDIATE')
        self.codec.create(stream_scope(provider, capability), [str(row[0]) for row in rows])
        self.db.execute('COMMIT')

    def close(self):
        self.db.close()


def make_store(path, rows_per_stream=120):
    stream_store.create_stream_store(path)
    writer = Writer(path)
    for stream in range(len(STREAMS)):
        writer.insert(40, stream=stream)
    for stream in (0, 2):  # two scopes store compressed payloads from here on, one stays plain
        writer.dictionary(stream)
    for stream in range(len(STREAMS)):
        writer.insert(rows_per_stream - 40, stream=stream)
    writer.db.execute("INSERT INTO market_stream_runs VALUES ('run-1', 1, 2, 3, NULL)")
    writer.db.execute("INSERT INTO market_stream_gaps VALUES ('run-1', 'KRAKEN:BTC/USD:CRYPTO_TRADES', "
                      "'QUEUE_OVERFLOW', 1, 2, 3)")
    return writer


class BackupCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        base = Path(folder.name)
        environment = patch.dict('os.environ', UNSUPERVISED, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        (base / 'state').mkdir()
        self.source = base / 'state' / stream_store.STREAM_STORE_NAME
        self.dest = base / 'backups'
        self.writer = make_store(self.source)
        self.addCleanup(self.writer.close)
        self.layout = Layout(self.dest.absolute())
        self.sleeps = []

    def run_backup(self, limits=TEST_LIMITS, **kwargs):
        kwargs.setdefault('sleep', self.sleeps.append)
        kwargs.setdefault('processes', lambda: [])
        return backup.run(self.source, self.dest, limits=limits, **kwargs)

    def states(self, body):
        return [entry['state'] for entry in body['history']]

    def points(self):
        root = self.dest / 'points'
        return sorted(path.name for path in root.iterdir()) if root.is_dir() else []

    def work_left(self):
        root = self.dest / 'work'
        return sorted(path.name for path in root.iterdir()) if root.is_dir() else []

    def live_max_rowid(self):
        return self.writer.db.execute('SELECT max(rowid) FROM market_stream_records').fetchone()[0]


class AcceptedBackupTests(BackupCase):
    def test_a_point_is_accepted_only_after_consistency_restore_and_integrity(self):
        code, body = self.run_backup()
        self.assertEqual(code, backup.EXIT_ACCEPTED, body.get('reason'))
        self.assertEqual(self.states(body), ['SCHEDULED', 'RUNNING', 'COPY_COMPLETE', 'RESTORE_VERIFIED', 'ACCEPTED'])
        [entry] = backup.load_index(self.layout)
        stored = self.dest / entry['file']
        self.assertEqual(entry['sha256'], sha256(stored))
        self.assertEqual(self.points(), [body['attempt_id']])
        self.assertEqual(self.work_left(), [])  # the drill's restored copy and the work folder are gone
        self.assertEqual(entry['record_count'], 3 * 120)
        self.assertEqual(entry['snapshot_max_rowid'], self.live_max_rowid())
        restore = body['restore']
        self.assertEqual(restore['verification']['mode'], 'RECEIPT')  # the reader trusted the drill's own check
        self.assertEqual(restore['streams'], 3)
        self.assertGreater(restore['payloads_decoded'], 0)
        self.assertIn('sqlite_autoindex_market_stream_records', restore['query_plans']['by_record_id'])
        self.assertIn('market_stream_history', restore['query_plans']['by_stream'])
        self.assertEqual(body['integrity']['result'], 'ok')
        self.assertTrue(all(body['live_store_untouched'].values()))
        self.assertEqual(json.loads((stored.parent / 'ATTEMPT.json').read_text(encoding='utf-8'))['state'],
                         'ACCEPTED')
        self.assertEqual(backup.verify_command(self.dest, body['attempt_id'])[0], backup.EXIT_ACCEPTED)
        with closing(sqlite3.connect(stored.as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')

    def test_the_live_store_is_only_read_and_its_receipt_is_not_renewed(self):
        self.writer.db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        before = sha256(self.source)
        code, body = self.run_backup()
        self.assertEqual(code, backup.EXIT_ACCEPTED, body.get('reason'))
        self.assertEqual(sha256(self.source), before)
        self.assertIsNone(receipts.read_receipt(self.source))  # only verify_state_store.py renews the live receipt

    def test_the_copy_is_one_snapshot_while_the_writer_keeps_committing(self):
        snapshot_top, steps = self.live_max_rowid(), []

        def collector_writes(done, total):
            steps.append((done, total))
            if len(steps) <= 5:
                self.writer.insert(25, stream=len(steps) % 3)

        code, body = self.run_backup(on_step=collector_writes)
        self.assertEqual(code, backup.EXIT_ACCEPTED, body.get('reason'))
        [entry] = backup.load_index(self.layout)
        self.assertEqual(entry['snapshot_max_rowid'], snapshot_top)
        self.assertEqual(entry['record_count'], 3 * 120)
        self.assertEqual(self.live_max_rowid(), snapshot_top + 5 * 25)
        done = [step[0] for step in steps]
        self.assertGreater(len(done), 5)
        self.assertEqual(done, sorted(done))  # the backup never restarted from page one
        self.assertEqual(done[-1], steps[-1][1])

    def test_accepted_points_are_kept_and_a_full_destination_defers_the_next(self):
        first = self.run_backup()[1]['attempt_id']
        self.writer.insert(10)
        second = self.run_backup()[1]['attempt_id']
        self.assertEqual(self.points(), sorted([first, second]))
        with patch.object(backup, '_free', return_value=1024):
            code, body = self.run_backup()
        self.assertEqual((code, body['state'], body['reason']), (backup.EXIT_NOT_TAKEN, 'DEFERRED', 'DEST_LOW_SPACE'))
        self.assertEqual(self.points(), sorted([first, second]))  # no rotation: nothing is deleted to make room
        self.assertEqual(len(backup.load_index(self.layout)), 2)
        for point in (first, second):
            self.assertEqual(backup.verify_command(self.dest, point)[0], backup.EXIT_ACCEPTED)


class AbortTests(BackupCase):
    def assert_nothing_published(self):
        self.assertEqual(self.points(), [])
        self.assertEqual(self.work_left(), [])
        self.assertEqual(backup.load_index(self.layout), [])

    def test_a_growing_wal_releases_the_snapshot_and_publishes_nothing(self):
        limits = Limits(**{**TEST_LIMITS.__dict__, 'max_wal_growth_mib': 0.01})
        code, body = self.run_backup(limits=limits, on_step=lambda done, total: self.writer.insert(60, body='x' * 400))
        self.assertEqual((code, body['state'], body['reason']), (backup.EXIT_NOT_TAKEN, 'ABORTED', 'SOURCE_WAL_GROWTH'))
        self.assert_nothing_published()

    def test_a_stop_file_or_the_deadline_ends_the_copy(self):
        def stop(done, total):
            self.layout.stop.write_text('owner', encoding='utf-8')

        code, body = self.run_backup(on_step=stop)
        self.assertEqual((body['state'], body['reason']), ('ABORTED', 'STOP_FILE'))
        self.layout.stop.unlink()
        clock = {'now': 1_800_000_000.0}

        def late(done, total):
            clock['now'] += 3600

        code, body = self.run_backup(on_step=late, clock=lambda: clock['now'])
        self.assertEqual((code, body['state'], body['reason']), (backup.EXIT_NOT_TAKEN, 'ABORTED', 'DEADLINE_REACHED'))
        self.assert_nothing_published()

    def test_a_full_disk_during_the_copy_fails_cleanly(self):
        def disk_full(done, total):
            raise sqlite3.OperationalError('database or disk is full')

        code, body = self.run_backup(on_step=disk_full)
        self.assertEqual((code, body['state']), (backup.EXIT_FAILED, 'FAILED'))
        self.assertIn('disk is full', body['reason'])
        self.assert_nothing_published()

    def test_an_unwritable_destination_fails_before_anything_is_read(self):
        with patch.object(Path, 'mkdir', side_effect=PermissionError('access denied')):
            code, body = self.run_backup()
        self.assertEqual((code, body['reason']), (backup.EXIT_FAILED, 'DEST_UNWRITABLE'))
        self.assertFalse(self.dest.exists())

    def test_a_locked_source_is_retried_a_bounded_number_of_times(self):
        locker = sqlite3.connect(str(self.source), isolation_level=None)
        self.addCleanup(locker.close)

        def lock_the_store(name, layout, attempt_id):
            if name == 'COPY':
                locker.execute('PRAGMA locking_mode=EXCLUSIVE')
                locker.execute('BEGIN EXCLUSIVE')

        self.writer.close()
        with patch.object(backup, 'SOURCE_BUSY_TIMEOUT_SECONDS', 0.05):
            code, body = self.run_backup(on_phase=lock_the_store)
        self.assertEqual((code, body['state'], body['reason']), (backup.EXIT_NOT_TAKEN, 'DEFERRED', 'SOURCE_LOCKED'))
        self.assertEqual(body['detail']['tries'], backup.SOURCE_OPEN_TRIES)
        self.assertEqual(self.sleeps, [backup.SOURCE_RETRY_SECONDS] * (backup.SOURCE_OPEN_TRIES - 1))
        self.assert_nothing_published()

    def test_a_copy_that_fails_its_integrity_check_is_never_accepted(self):
        def damage(name, layout, attempt_id):
            if name == 'RESTORE_INTEGRITY':
                restored = layout.restore(attempt_id)
                size = restored.stat().st_size
                with open(restored, 'r+b') as handle:
                    handle.seek(size // 2 // 4096 * 4096)
                    handle.write(os.urandom(4096))

        code, body = self.run_backup(on_phase=damage)
        self.assertEqual((code, body['state']), (backup.EXIT_FAILED, 'VERIFICATION_FAILED'))
        self.assertEqual(body['reason'], 'INTEGRITY_CHECK_FAILED')
        self.assertNotEqual(body['detail']['integrity']['result'], 'ok')
        self.assert_nothing_published()

    def test_a_copy_that_differs_from_its_snapshot_is_never_accepted(self):
        def tamper(name, layout, attempt_id):
            if name == 'CONSISTENCY':
                with closing(sqlite3.connect(str(layout.copy(attempt_id)), isolation_level=None)) as db:
                    db.execute("INSERT INTO stream_store_meta VALUES ('tampered', '1')")

        code, body = self.run_backup(on_phase=tamper)
        self.assertEqual((body['state'], body['reason']), ('VERIFICATION_FAILED', 'BACKUP_DIFFERS_FROM_SNAPSHOT'))
        self.assertIn('tables', body['detail']['differences'])
        self.assert_nothing_published()


class PreflightTests(BackupCase):
    def deferred(self, reason, *, limits=TEST_LIMITS, **kwargs):
        code, body = self.run_backup(limits=limits, **kwargs)
        self.assertEqual((code, body['state']), (backup.EXIT_NOT_TAKEN, 'DEFERRED'))
        self.assertIn(reason, body['preflight']['problems'])
        self.assertEqual(self.points(), [])
        self.assertEqual(self.work_left(), [])
        return body

    def test_the_protected_hours_and_the_time_left_before_them_are_enforced(self):
        nightly = Limits(allow_same_volume=True, min_free_gib=0)
        self.deferred('PROTECTED_HOURS', limits=nightly, clock=lambda: eastern_epoch(2026, 11, 16, 10, 0))
        self.deferred('NOT_ENOUGH_TIME_BEFORE_PROTECTED_HOURS', limits=nightly,
                      clock=lambda: eastern_epoch(2026, 11, 16, 3, 50))
        code, body = self.run_backup(limits=nightly, clock=lambda: eastern_epoch(2026, 11, 13, 21, 0))
        self.assertEqual(code, backup.EXIT_ACCEPTED, body.get('reason'))  # Friday night, the weekend ahead
        self.assertIn('T08:45:00', body['preflight']['deadline'])  # Monday 04:00 ET less the margin, in UTC

    def test_window_arithmetic(self):
        cases = [((2026, 11, 16, 3, 59), False), ((2026, 11, 16, 4, 0), True), ((2026, 11, 16, 19, 59), True),
                 ((2026, 11, 16, 20, 0), False), ((2026, 11, 14, 10, 0), False)]
        for when, protected in cases:
            self.assertEqual(backup.in_protected_hours(eastern_epoch(*when)), protected, when)
        self.assertEqual(backup.next_protected_start(eastern_epoch(2026, 11, 13, 21, 0)),
                         eastern_epoch(2026, 11, 16, 4, 0))
        self.assertEqual(backup.next_protected_start(eastern_epoch(2026, 11, 17, 1, 0)),
                         eastern_epoch(2026, 11, 17, 4, 0))

    def test_heavy_jobs_running_or_waiting_defer_the_backup(self):
        nightly = Limits(allow_same_volume=True, min_free_gib=0)
        friday_night = lambda: eastern_epoch(2026, 11, 13, 21, 0)  # noqa: E731
        launcher = [(22212, r'D:\IMP\runtime\python.exe -B full_validation_20261114.py')]
        body = self.deferred('VALIDATION_RUNNING_OR_SCHEDULED', limits=nightly, clock=friday_night,
                             processes=lambda: launcher)
        self.assertEqual(body['preflight']['conflicting_processes'][0]['pid'], 22212)

        def unreadable():
            raise OSError('PROCESS_LIST_TIMEOUT')

        self.deferred('PROCESS_LIST_UNAVAILABLE', limits=nightly, clock=friday_night, processes=unreadable)
        found = backup.conflicts([(1, 'python tools/platform/verify_state_store.py --store x'),
                                  (2, 'python tools/imp.py validate full'), (3, 'python bench/run_matrix.py ssd'),
                                  (4, 'python tools/platform/archive_stream_store.py run'),
                                  (5, 'pythonw imp_keeper.py run'), (os.getpid(), 'python tools/imp.py test x')],
                                 own_pid=os.getpid())
        self.assertEqual([item['reason'] for item in found],
                         ['INTEGRITY_CHECK_RUNNING', 'VALIDATION_RUNNING_OR_SCHEDULED', 'BENCHMARK_RUNNING',
                          'STORE_MAINTENANCE_RUNNING'])

    def test_an_undrained_ingress_a_running_check_a_stop_file_and_the_same_volume_defer(self):
        nightly = Limits(allow_same_volume=True, min_free_gib=0)
        friday_night = lambda: eastern_epoch(2026, 11, 13, 21, 0)  # noqa: E731
        journal = self.source.parent / 'imp-state.sqlite3.market-ingress.sqlite3'
        with closing(sqlite3.connect(str(journal), isolation_level=None)) as db:
            db.execute('CREATE TABLE counters (singleton INTEGER PRIMARY KEY, pending INTEGER NOT NULL)')
            db.execute('INSERT INTO counters VALUES (1, 22400)')
        body = self.deferred('MARKET_INGRESS_BACKLOG', limits=nightly, clock=friday_night)
        self.assertEqual(body['preflight']['ingress_pending'], 22400)
        journal.unlink()
        with receipts.VerifyHeartbeat(self.source, label='nightly'):
            self.deferred('INTEGRITY_CHECK_RUNNING')
        self.dest.mkdir(exist_ok=True)
        self.layout.stop.write_text('owner', encoding='utf-8')
        self.deferred('STOP_FILE')
        self.layout.stop.unlink()
        self.deferred('DEST_ON_SOURCE_VOLUME', limits=Limits(fixture=True, min_free_gib=0))
        with patch.object(backup, 'FIXTURE_MAX_BYTES', 1):
            self.deferred('FIXTURE_TOO_LARGE')

    def test_a_destination_inside_the_state_directory_is_refused_before_anything_is_written(self):
        inside = self.source.parent / 'backups'
        code, body = backup.run(self.source, inside, limits=TEST_LIMITS, processes=lambda: [],
                                sleep=self.sleeps.append)
        self.assertEqual((code, body['reason']), (backup.EXIT_FAILED, 'DEST_INSIDE_STATE_DIRECTORY'))
        self.assertFalse(inside.exists())
        report = backup.preflight(self.source, inside, TEST_LIMITS, now=1_800_000_000.0)
        self.assertIn('DEST_INSIDE_STATE_DIRECTORY', report['problems'])

    def test_a_missing_source_is_reported_as_missing(self):
        code, body = backup.run(self.source.with_name('absent.sqlite3'), self.dest, limits=TEST_LIMITS)
        self.assertEqual((code, body['reason']), (backup.EXIT_MISSING, 'SOURCE_MISSING'))


class OverlapAndRecoveryTests(BackupCase):
    def test_a_second_run_while_one_holds_the_lock_is_deferred_and_recorded(self):
        holder = BackupLock(self.layout.lock)
        self.assertTrue(holder.acquire())
        try:
            code, body = self.run_backup()
        finally:
            holder.release()
        self.assertEqual((code, body['state'], body['reason']),
                         (backup.EXIT_NOT_TAKEN, 'DEFERRED', 'ANOTHER_BACKUP_RUNNING'))
        self.assertTrue(self.layout.attempt(body['attempt_id']).is_file())
        self.assertEqual(self.run_backup()[0], backup.EXIT_ACCEPTED)  # the lock is free again

    def test_an_interrupted_run_records_it_and_leaves_no_work(self):
        def interrupt(done, total):
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            self.run_backup(on_step=interrupt)
        [attempt] = list(self.layout.attempts.glob('*.json'))
        body = json.loads(attempt.read_text(encoding='utf-8'))
        self.assertEqual((body['state'], body['reason']), ('ABORTED', 'INTERRUPTED_BY_SIGNAL'))
        self.assertEqual(self.work_left(), [])

    def test_a_killed_run_is_settled_by_the_next_and_never_becomes_a_point(self):
        dead = 'SB-20261114T061500Z-deadbeef'
        backup._write_json(self.layout.attempt(dead), {'schema': backup.ATTEMPT_SCHEMA, 'attempt_id': dead,
                                                       'state': 'RUNNING', 'phase': 'COPY',
                                                       'history': [{'state': 'RUNNING', 'at': 'x'}]})
        partial = self.layout.copy(dead)
        partial.parent.mkdir(parents=True)
        partial.write_bytes(b'SQLite format 3\x00 half a copy')
        code, body = self.run_backup()
        self.assertEqual(code, backup.EXIT_ACCEPTED, body.get('reason'))
        self.assertEqual(body['recovered'], [{'attempt_id': dead, 'was': 'RUNNING', 'phase': 'COPY',
                                              'now': 'INTERRUPTED'}])
        settled = json.loads(self.layout.attempt(dead).read_text(encoding='utf-8'))
        self.assertEqual((settled['state'], settled['reason']), ('INTERRUPTED', 'PROCESS_ENDED_IN_COPY'))
        self.assertEqual(self.work_left(), [])
        self.assertEqual(self.points(), [body['attempt_id']])

    def test_a_point_renamed_before_a_crash_is_listed_only_when_its_bytes_match(self):
        code, body = self.run_backup()
        [entry] = backup.load_index(self.layout)
        good, bad = 'SB-20261114T070000Z-0000600d', 'SB-20261114T070000Z-00000bad'
        for attempt_id, digest in ((good, entry['sha256']), (bad, '0' * 64)):
            point = self.layout.point(attempt_id)
            point.mkdir(parents=True)
            (point / stream_store.STREAM_STORE_NAME).write_bytes((self.dest / entry['file']).read_bytes())
            backup._write_json(self.layout.attempt(attempt_id), {
                'schema': backup.ATTEMPT_SCHEMA, 'attempt_id': attempt_id, 'state': 'RESTORE_VERIFIED',
                'phase': 'PUBLISH', 'history': [],
                'index_entry': {**entry, 'attempt_id': attempt_id, 'sha256': digest,
                                'file': f'points/{attempt_id}/{stream_store.STREAM_STORE_NAME}'}})
        code, result = backup.recover_command(self.dest)
        self.assertEqual(code, backup.EXIT_ACCEPTED)
        listed = [point['attempt_id'] for point in backup.load_index(self.layout)]
        self.assertEqual(listed, [body['attempt_id'], good])
        self.assertEqual(json.loads(self.layout.attempt(bad).read_text(encoding='utf-8'))['state'], 'INTERRUPTED')
        self.assertTrue(self.layout.point(bad).is_dir())  # an unlisted folder is kept, never deleted
        self.assertEqual(backup.verify_command(self.dest, good)[0], backup.EXIT_ACCEPTED)


if __name__ == '__main__':
    unittest.main()
