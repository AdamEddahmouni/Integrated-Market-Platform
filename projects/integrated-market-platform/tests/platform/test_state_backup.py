"""State store backup (2026-11-06): verified, compressed, rotated copies on another drive; the store is only read."""
import gzip
import json
import os
import sqlite3
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from market_platform_foundation.local_state import integrity_receipt as receipts
from market_platform_foundation.local_state.connection import LocalStateConnection
from tools.platform import backup_state_store as backup

SAME_DRIVE = backup._same_drive  # the real rule, before setUp stubs it


def quiet(*args, **kwargs):
    pass


class StateBackupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        self.state = self.dir / 'state' / 'imp-state.sqlite3'
        self.state.parent.mkdir()
        with LocalStateConnection(self.state):
            pass
        self.dest = self.dir / 'backups'
        self.events = 0
        self.add_events(500)
        drive = mock.patch.object(backup, '_same_drive', return_value=False)  # temp dirs share C:; the rule is tested below
        drive.start()
        self.addCleanup(drive.stop)

    def tearDown(self):
        self.temp.cleanup()

    def add_events(self, n, db=None):
        own = db is None
        db = db or sqlite3.connect(self.state)
        try:
            for _ in range(n):
                self.events += 1
                db.execute('INSERT INTO paper_events VALUES (?,?,?,?,?,?,?,?,?)',
                           (f'E{self.events}', 'S1', 'OrderSubmitted', self.events, self.events, None,
                            json.dumps({'order': {'order_id': f'O{self.events}'}, 'pad': 'x' * 200}), 1, self.events))
            db.commit()
        finally:
            if own:
                db.close()

    def run_backup(self, **kwargs):
        return backup.run(self.state, self.dest, log=quiet, **kwargs)

    def test_backup_is_verified_compressed_and_identical(self):
        mtime = self.state.stat().st_mtime
        evidence = self.dir / 'evidence.json'
        result = self.run_backup(evidence=evidence)
        self.assertEqual(result['stage'], 'COMPLETE')
        path = self.dest / result['backup']['file']
        self.assertTrue(path.name.startswith('imp-state-') and path.name.endswith('.sqlite3.gz'))
        self.assertEqual(result['backup']['counts']['paper_events'], 500)
        self.assertLess(path.stat().st_size, self.state.stat().st_size)
        restored = self.dir / 'restored' / 'imp-state.sqlite3'  # the documented restore: decompress to a file
        restored.parent.mkdir()
        with gzip.open(path) as gz:
            restored.write_bytes(gz.read())
        with closing(sqlite3.connect(restored)) as copy, closing(sqlite3.connect(self.state)) as live:
            self.assertEqual(copy.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(copy.execute('PRAGMA journal_mode').fetchone()[0], 'wal')
            self.assertEqual(copy.execute('SELECT * FROM paper_events ORDER BY sequence').fetchall(),
                             live.execute('SELECT * FROM paper_events ORDER BY sequence').fetchall())
        self.assertEqual(backup.verify(path)['status'], 'OK')
        self.assertEqual(json.loads(evidence.read_text())['stage'], 'COMPLETE')
        self.assertEqual([e['file'] for e in backup._load_index(self.dest)], [path.name])
        self.assertFalse(list(self.dest.glob('*.partial')))
        self.assertEqual(self.state.stat().st_mtime, mtime)  # read only

    def test_rotation_keeps_the_newest_and_touches_nothing_else(self):
        other = self.dest / 'notes.txt'
        self.dest.mkdir()
        other.write_text('keep me')
        names = []
        for _ in range(3):
            self.add_events(10)
            names.append(self.run_backup(keep=2)['backup']['file'])
        files = sorted(p.name for p in self.dest.glob('imp-state-*'))
        self.assertEqual(files, sorted(names[1:]))
        self.assertEqual([e['file'] for e in backup._load_index(self.dest)], names[1:])
        self.assertEqual(backup._load_index(self.dest)[-1]['counts']['paper_events'], 530)
        self.assertEqual(other.read_text(), 'keep me')

    def test_verify_detects_a_changed_file(self):
        path = self.dest / self.run_backup()['backup']['file']
        data = bytearray(path.read_bytes())
        data[len(data) // 2] ^= 0xFF
        path.write_bytes(bytes(data))
        with self.assertRaisesRegex(backup.BackupError, 'FILE_SHA256_MISMATCH'):
            backup.verify(path)

    def test_refusals_leave_no_files(self):
        with mock.patch.object(backup, '_same_drive', return_value=True):
            with self.assertRaisesRegex(backup.BackupError, 'DEST_ON_THE_STORE_DRIVE'):
                self.run_backup()
        with self.assertRaisesRegex(backup.BackupError, 'DEST_LOW_SPACE'):
            self.run_backup(min_free_gib=10**6)
        lock = receipts.VerifyLock(self.state)
        self.assertTrue(lock.acquire(blocking=False))
        try:
            with self.assertRaisesRegex(backup.BackupError, 'INTEGRITY_CHECK_LOCK_HELD'):
                self.run_backup()
        finally:
            lock.release()
        receipts.status_path(self.state).write_text(json.dumps(
            {'state': receipts.VERIFYING, 'pid': 1, 'heartbeat_epoch': time.time(), 'started_epoch': time.time(),
             'schema': receipts.STATUS_SCHEMA}), encoding='utf-8')
        with self.assertRaisesRegex(backup.BackupError, 'INTEGRITY_CHECK_RUNNING'):
            self.run_backup()
        self.assertFalse(list(self.dest.glob('imp-state-*')))

    def test_same_drive_rule(self):
        self.assertTrue(SAME_DRIVE(self.state, self.dir / 'elsewhere'))
        if os.name == 'nt':  # drive letters exist only on Windows, where the tool runs
            self.assertFalse(SAME_DRIVE(self.state, Path('Q:/imp-backups')))

    def test_a_writer_keeps_committing_during_the_backup(self):
        db = sqlite3.connect(self.state, check_same_thread=False, timeout=10)
        db.execute('PRAGMA journal_mode=WAL')
        stop = threading.Event()

        def write():
            while not stop.is_set():
                self.add_events(5, db)

        writer = threading.Thread(target=write)
        writer.start()
        try:
            result = self.run_backup()
        finally:
            stop.set()
            writer.join(10)
            db.close()
        copied = result['backup']['counts']['paper_events']
        self.assertGreaterEqual(copied, 500)
        self.assertGreater(self.events, 500)
        self.assertEqual(backup.verify(self.dest / result['backup']['file'])['status'], 'OK')


if __name__ == '__main__':
    unittest.main()
