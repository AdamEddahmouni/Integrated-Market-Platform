"""Bounded durable capture inbox, independent of stream-store write contention.

All producers share SQLite serialization; only the existing fenced stream writer
drains it. Stream COMMIT precedes inbox acknowledgement, so interruption replays
the original immutable record IDs through INSERT OR IGNORE. No trading state.

Producers never touch SQLite: a receipt is staged in bounded memory and a journal
thread group-commits the stage every STAGE_COMMIT_SECONDS. Per-receipt commits
blocked provider callbacks for up to 20 s behind drain-side checkpoints (Nov 5
isolated load test), which only moves loss upstream into the provider feed.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sqlite3
import threading
from uuid import uuid4

MAX_JOURNAL_BYTES = 128 * 1024 * 1024
DEFAULT_JOURNAL_BYTES = 64 * 1024 * 1024
CHECKPOINT_WAL_BYTES = 4 * 1024 * 1024
STAGE_COMMIT_SECONDS = .05  # accepted -> durable within this; process death loses at most this window
STAGE_MAX_ROWS = 8192  # a stalled journal disk refuses beyond this instead of growing memory
STAGE_MAX_BYTES = 16 * 1024 * 1024
MAX_GAP_CLASSES = 256
SUFFIX = '.market-ingress.sqlite3'


def journal_path(state_path):
    return Path(str(state_path) + SUFFIX)


#: One journal per state path per process. Producers stage into one bounded buffer and one
#: group-commit thread, so the fenced owner drains receipts from every producer in the process
#: instead of only the ones that happen to share its own staging memory.
_JOURNALS: dict[str, "IngressJournal"] = {}
_JOURNALS_LOCK = threading.Lock()
_JOURNAL_INIT_LOCKS: dict[str, threading.Lock] = {}


class IngressJournal:
    def __new__(cls, state_path, *, memory_rows, batch_bytes, max_bytes=DEFAULT_JOURNAL_BYTES):
        key = str(journal_path(state_path).resolve())
        with _JOURNALS_LOCK:
            shared = _JOURNALS.get(key)
            if shared is not None and not shared._closed:
                shared._users += 1
                return shared
            init_lock = _JOURNAL_INIT_LOCKS.setdefault(key, threading.Lock())
        init_lock.acquire()
        with _JOURNALS_LOCK:
            shared = _JOURNALS.get(key)
            if shared is not None and not shared._closed:
                shared._users += 1
                init_lock.release()
                return shared
        journal = super().__new__(cls)
        journal._key, journal._init_lock = key, init_lock
        return journal

    def __init__(self, state_path, *, memory_rows, batch_bytes, max_bytes=DEFAULT_JOURNAL_BYTES):
        if getattr(self, "_initialised", False):
            return  # a live journal for this path is shared, never reopened
        try:
            self._open(state_path, memory_rows=memory_rows, batch_bytes=batch_bytes, max_bytes=max_bytes)
        finally:
            self._init_lock.release()
        self._users = 1
        self._initialised = True
        with _JOURNALS_LOCK:
            _JOURNALS[self._key] = self
            _JOURNAL_INIT_LOCKS.pop(self._key, None)

    def _open(self, state_path, *, memory_rows, batch_bytes, max_bytes=DEFAULT_JOURNAL_BYTES):
        if type(max_bytes) is not int or not 4096 <= max_bytes <= MAX_JOURNAL_BYTES:
            raise ValueError('MARKET_INGRESS_LIMIT_INVALID')
        self.path = journal_path(state_path)
        self.memory_rows, self.batch_bytes, self.max_bytes = memory_rows, batch_bytes, max_bytes
        self._lock = threading.RLock()  # SQLite; never taken by a producer
        self._stage_lock = threading.Lock()  # in-memory stage only
        self._closed = False
        self._cached = {}
        self._staged, self._staged_bytes, self._staged_duplicates, self._staged_gaps = [], 0, 0, {}
        self._stage_refused = 0
        self._inflight = (0, 0, 0)  # swapped out of the stage, not yet visible in _durable
        self._durable = dict(pending=0, bytes=0, gap_classes=0)
        self._physical = 0
        self.error = None
        self.db = sqlite3.connect(str(self.path), isolation_level=None, check_same_thread=False, timeout=2)
        try:
            version = self.db.execute('PRAGMA user_version').fetchone()[0]
            if version not in (0, 2) or (version == 0 and self.db.execute('SELECT 1 FROM sqlite_master LIMIT 1').fetchone()):
                raise ValueError('MARKET_INGRESS_SCHEMA_UNSUPPORTED')
            self.db.execute('PRAGMA journal_mode=WAL')
            # Match the stream store's WAL/NORMAL durability contract: process
            # death preserves committed ingress; power loss has an explicitly
            # unverified tail.
            self.db.execute('PRAGMA synchronous=NORMAL')
            self.db.execute('PRAGMA busy_timeout=2000')
            # Only the draining writer checkpoints (acknowledge): a checkpoint fsync on a
            # stalled disk must never block the stage commit or a producer.
            self.db.execute('PRAGMA wal_autocheckpoint=0')
            self.db.execute('PRAGMA journal_size_limit=4194304')
            self.db.execute('PRAGMA cache_size=-2048')
            page_size = self.db.execute('PRAGMA page_size').fetchone()[0]
            self.db.execute(f'PRAGMA max_page_count={MAX_JOURNAL_BYTES // page_size}')
            self.db.execute('BEGIN IMMEDIATE')
            self.db.execute('CREATE TABLE IF NOT EXISTS inbox (sequence INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT NOT NULL, digest TEXT NOT NULL, bytes INTEGER NOT NULL)')
            self.db.execute('CREATE TABLE IF NOT EXISTS counters (singleton INTEGER PRIMARY KEY CHECK(singleton=1), accepted INTEGER NOT NULL, committed INTEGER NOT NULL, duplicates INTEGER NOT NULL, pending INTEGER NOT NULL, bytes INTEGER NOT NULL, refused INTEGER NOT NULL, suppressed INTEGER NOT NULL)')
            self.db.execute('INSERT OR IGNORE INTO counters VALUES (1,0,0,0,0,0,0,0)')
            self.db.execute('CREATE TABLE IF NOT EXISTS gaps (stream TEXT, reason TEXT, low INTEGER, high INTEGER, count INTEGER, total INTEGER, PRIMARY KEY(stream,reason))')
            self.db.execute('CREATE TABLE IF NOT EXISTS identity (singleton INTEGER PRIMARY KEY CHECK(singleton=1), id TEXT NOT NULL)')
            self.db.execute('INSERT OR IGNORE INTO identity VALUES (1,?)', (uuid4().hex,))
            self.identity = self.db.execute('SELECT id FROM identity WHERE singleton=1').fetchone()[0]
            self.db.execute('PRAGMA user_version=2')
            self.db.execute('COMMIT')
            self._refresh()
        except BaseException:
            self.db.close()
            raise
        self._wake, self._stop = threading.Event(), threading.Event()
        self._thread = threading.Thread(target=self._run, name='market-ingress-journal', daemon=True)
        self._thread.start()

    # -- durable side (journal lock) -------------------------------------------------------------

    def _begin(self):
        self.db.execute('BEGIN IMMEDIATE')

    def _rollback(self):
        if self.db.in_transaction:
            self.db.execute('ROLLBACK')

    def physical_bytes(self):
        return sum(path.stat().st_size for path in (self.path, Path(str(self.path) + '-wal'),
                                                   Path(str(self.path) + '-shm')) if path.exists())

    def _refresh(self):
        pending, size, classes = self.db.execute(
            'SELECT pending,bytes,(SELECT COUNT(*) FROM gaps WHERE count>0) FROM counters WHERE singleton=1').fetchone()
        physical = self.physical_bytes()
        with self._stage_lock:
            self._durable = dict(pending=pending, bytes=size, gap_classes=classes)
            self._inflight = (0, 0, 0)
            self._physical = physical

    def _run(self):
        while not self._stop.is_set():
            self._wake.wait(STAGE_COMMIT_SECONDS)
            self._wake.clear()
            try:
                self.sync()
            except Exception:  # noqa: BLE001 - kept staged, reported by status, retried next tick
                self._stop.wait(.25)

    def sync(self):
        """Group-commit everything staged. Staged rows stay staged if the commit fails."""
        with self._lock:
            if self._closed:
                return 0
            with self._stage_lock:
                rows, size, duplicates, gaps, refused = (self._staged, self._staged_bytes, self._staged_duplicates,
                                                         self._staged_gaps, self._stage_refused)
                self._staged, self._staged_bytes, self._staged_duplicates, self._staged_gaps = [], 0, 0, {}
                self._stage_refused = 0
                # Counted until _refresh: a backlog that reads 0 mid-commit ends batch formation early.
                self._inflight = (len(rows), size, len(gaps))
            if not rows and not duplicates and not gaps:
                return 0
            try:
                self._begin()
                try:
                    if rows:
                        self.db.executemany('INSERT INTO inbox(payload,digest,bytes) VALUES (?,?,?)', rows)
                    self.db.execute('UPDATE counters SET accepted=accepted+?,pending=pending+?,bytes=bytes+?,'
                                    'duplicates=duplicates+?,suppressed=suppressed+?,refused=refused+? WHERE singleton=1',
                                    (len(rows) + duplicates, len(rows), size, duplicates, duplicates, refused))
                    for (stream, reason), (low, high, count) in gaps.items():
                        if self.db.execute('SELECT COUNT(*) FROM gaps').fetchone()[0] >= MAX_GAP_CLASSES and not self.db.execute(
                                'SELECT 1 FROM gaps WHERE stream=? AND reason=?', (stream, reason)).fetchone():
                            stream, reason = '*', 'MULTIPLE_CAPTURE_GAPS'
                        self.db.execute('INSERT INTO gaps VALUES (?,?,?,?,?,?) ON CONFLICT(stream,reason) DO UPDATE SET low=CASE WHEN count=0 THEN excluded.low ELSE MIN(low,excluded.low) END,high=CASE WHEN count=0 THEN excluded.high ELSE MAX(high,excluded.high) END,count=count+excluded.count,total=total+excluded.total',
                                        (stream, reason, low, high, count, count))
                    self.db.execute('COMMIT')
                except BaseException:
                    self._rollback()
                    raise
            except Exception as exc:
                with self._stage_lock:  # put it back in front, in order; nothing is dropped
                    self._inflight = (0, 0, 0)
                    self._staged[:0] = rows
                    self._staged_bytes += size
                    self._staged_duplicates += duplicates
                    self._stage_refused += refused
                    for key, value in gaps.items():
                        self._merge_gap(key, *value)
                self.error = 'MARKET_INGRESS_WRITE_FAILED' if not isinstance(exc, ValueError) else str(exc)[:80]
                raise
            self.error = None
            self._refresh()
            return len(rows)

    def status(self):
        with self._lock:
            if self._closed:
                return dict(self._cached)
            row = self.db.execute('SELECT accepted,committed,duplicates,pending,bytes,refused FROM counters WHERE singleton=1').fetchone()
            self._cached = dict(zip(('accepted', 'committed', 'duplicates', 'pending', 'bytes', 'refused'), row))
            with self._stage_lock:
                staged, staged_bytes, duplicates = len(self._staged), self._staged_bytes, self._staged_duplicates
                staged_refused, staged_gaps = self._stage_refused, len(self._staged_gaps)
            # Staged receipts are accepted and pending: the reconciliation identity holds at every instant.
            self._cached.update(accepted=self._cached['accepted'] + staged + duplicates, duplicates=self._cached['duplicates'] + duplicates,
                                pending=self._cached['pending'] + staged, bytes=self._cached['bytes'] + staged_bytes,
                                refused=self._cached['refused'] + staged_refused, staged=staged, staged_limit_rows=STAGE_MAX_ROWS,
                                journal_id=self.identity, max_bytes=self.max_bytes, physical_bytes=self.physical_bytes(),
                                physical_limit_bytes=MAX_JOURNAL_BYTES, durability='SQLITE_WAL_NORMAL_PROCESS_CRASH',
                                stage_commit_seconds=STAGE_COMMIT_SECONDS,
                                power_loss_tail='UNVERIFIED_UNCLEAN_RESTART_GAP',
                                recovery='REPLAY_ORIGINAL_IDS_AFTER_STREAM_COMMIT', error=self.error,
                                memory_rows=self.memory_rows,
                                pending_gap_classes=self.db.execute('SELECT COUNT(*) FROM gaps WHERE count>0').fetchone()[0] + staged_gaps)
            return dict(self._cached)

    # -- producer side (stage lock only, no I/O) -------------------------------------------------

    def backlog(self):
        """(pending rows, pending bytes, pending gap classes) without I/O: the per-receipt hot path."""
        with self._stage_lock:
            rows, size, gaps = self._inflight
            return (self._durable['pending'] + rows + len(self._staged), self._durable['bytes'] + size + self._staged_bytes,
                    self._durable['gap_classes'] + gaps + len(self._staged_gaps))

    def __len__(self):
        return self.backlog()[0]

    def append(self, row):
        encoded = json.dumps(row, sort_keys=True, separators=(',', ':'), allow_nan=False)
        data = encoded.encode('utf-8')
        size = len(data)
        digest = hashlib.sha256(data).hexdigest()
        with self._stage_lock:
            if self._closed:
                raise ValueError('MARKET_INGRESS_CLOSED')
            if len(self._staged) >= STAGE_MAX_ROWS or self._staged_bytes + size > STAGE_MAX_BYTES:
                raise ValueError('MARKET_INGRESS_STALLED')
            # The page-level WAL roughly doubles small rows before the drain checkpoints.
            if (self._durable['bytes'] + self._staged_bytes + size > self.max_bytes
                    or self._physical + 2 * (self._staged_bytes + size) + 4 * 1024 * 1024 > MAX_JOURNAL_BYTES):
                raise ValueError('MARKET_INGRESS_FULL')
            self._staged.append((encoded, digest, size))
            self._staged_bytes += size
        self._wake.set()

    def duplicate(self):
        with self._stage_lock:
            if self._closed:
                raise ValueError('MARKET_INGRESS_CLOSED')
            self._staged_duplicates += 1

    def _merge_gap(self, key, low, high, count):
        if key not in self._staged_gaps and len(self._staged_gaps) >= MAX_GAP_CLASSES:
            key = ('*', 'MULTIPLE_CAPTURE_GAPS')
        current = self._staged_gaps.get(key)
        self._staged_gaps[key] = [low, high, count] if current is None else [min(current[0], low), max(current[1], high), current[2] + count]

    def gap(self, stream, reason, low, high, count=1, *, rejected=False):
        with self._stage_lock:
            if self._closed:
                raise ValueError('MARKET_INGRESS_CLOSED')
            self._merge_gap((stream, reason), low, high, count)
            if rejected:
                self._stage_refused += count
        self._wake.set()

    # -- drain side (the fenced stream writer) ---------------------------------------------------

    def __iter__(self):
        with self._lock:
            rows = self.db.execute('SELECT sequence,payload,digest,bytes FROM inbox ORDER BY sequence LIMIT ?', (self.memory_rows,))
            result, size = [], 0
            try:
                for sequence, payload, digest, encoded_bytes in rows:
                    if type(encoded_bytes) is not int or encoded_bytes <= 0 or encoded_bytes != len(payload.encode('utf-8')):
                        raise ValueError('MARKET_INGRESS_RECORD_CORRUPT')
                    if size + encoded_bytes > self.batch_bytes:
                        if not result:
                            raise ValueError('MARKET_INGRESS_RECORD_CORRUPT')
                        break
                    if hashlib.sha256(payload.encode('utf-8')).hexdigest() != digest:
                        raise ValueError('MARKET_INGRESS_RECORD_CORRUPT')
                    row = json.loads(payload)
                    row['_ingress_sequence'] = sequence
                    result.append(row)
                    size += encoded_bytes
            finally:
                rows.close()
        return iter(result)

    def acknowledge(self, batch, *, committed, duplicates):
        if not batch:
            return
        sequence = batch[-1]['_ingress_sequence']
        with self._lock:
            self._begin()
            try:
                count, size = self.db.execute('SELECT COUNT(*),COALESCE(SUM(bytes),0) FROM inbox WHERE sequence<=?', (sequence,)).fetchone()
                # A previous owner may have drained an initially observed batch.
                # Never count its acknowledgement again.
                if count:
                    if count != len(batch):
                        raise ValueError('MARKET_INGRESS_ACK_CHANGED')
                    self.db.execute('DELETE FROM inbox WHERE sequence<=?', (sequence,))
                    self.db.execute('UPDATE counters SET pending=pending-?,bytes=bytes-?,committed=?,duplicates=?+suppressed WHERE singleton=1',
                                    (count, size, committed, duplicates))
                self.db.execute('COMMIT')
            except BaseException:
                self._rollback()
                raise
            self.checkpoint()
            self._refresh()

    def checkpoint(self):
        """Drain-side WAL reuse; PASSIVE never waits on producers. Returns whether a checkpoint ran."""
        with self._lock:
            wal = Path(str(self.path) + '-wal')
            if self._closed or not wal.exists() or wal.stat().st_size < CHECKPOINT_WAL_BYTES:
                return False
            self.db.execute('PRAGMA wal_checkpoint(PASSIVE)')
            return True

    def gaps(self):
        with self._lock:
            return {(stream, reason): [low, high, count] for stream, reason, low, high, count in self.db.execute('SELECT stream,reason,low,high,count FROM gaps WHERE count>0')}

    def gap_receipts(self):
        with self._lock:
            return {(stream, reason): [low, high, count, total] for stream, reason, low, high, count, total in self.db.execute('SELECT * FROM gaps WHERE count>0')}

    def acknowledge_gaps(self, gaps):
        with self._lock:
            self._begin()
            try:
                for (stream, reason), (_, _, count) in gaps.items():
                    self.db.execute('UPDATE gaps SET count=count-? WHERE stream=? AND reason=?', (count, stream, reason))
                self.db.execute('COMMIT')
            except BaseException:
                self._rollback()
                raise
            self._refresh()

    def close(self):
        if self._closed:
            return
        with _JOURNALS_LOCK:
            self._users = max(0, self._users - 1)
            still_shared = self._users > 0
        if still_shared:
            return  # another writer in this process still produces into the same journal
        self._stop.set()
        self._wake.set()
        if self._thread is not threading.current_thread():
            self._thread.join(5)
        with self._lock:
            if not self._closed:
                try:
                    self.sync()  # a normal stop leaves nothing staged
                except Exception:  # noqa: BLE001 - a failing disk at shutdown: status keeps the error and the staged count
                    pass
                finally:
                    self.status()
                    with self._stage_lock:
                        self._closed = True
                    self.db.close()
        with _JOURNALS_LOCK:
            if _JOURNALS.get(self._key) is self:
                del _JOURNALS[self._key]
