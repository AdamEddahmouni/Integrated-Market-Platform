"""The market stream store: raw Moomoo/Kraken receipts in their own SQLite file beside the state store.

The stream rows were about 8.4 of the state store's 10 GB (2026-10-27) and nothing reads them at run time, yet every
whole-store integrity scan read them too, and the store grew 2.2 GB a trading day. They now live in
``imp-market-stream.sqlite3`` next to ``imp-state.sqlite3``, with compressed payloads (local_state/payload_codec.py):

* The file holds the four ``market_stream_*`` tables of schema v13 unchanged, ``payload_dictionaries`` and
  ``stream_store_meta``. It is created only by ``create_stream_store`` (the one-time split, tools/platform/
  split_stream_store.py, or a test); an open never creates it, so a missing file fails closed.
* ``auto_vacuum=INCREMENTAL`` is set before the first table, so a later retention policy can return space to the disk
  without rewriting the file.
* Until the split has run, ``stream_data_path`` is the state store itself and everything behaves as before. The state
  store keeps its (then empty) stream tables, so older code still opens it and a code rollback needs no data restore.
* The writer's owner lock stays beside the state store (``imp-state.sqlite3.market-writer.lock``).
"""
from __future__ import annotations

import os
import sqlite3
import threading
import time
from pathlib import Path

from ..local_state.connection import LocalStateConnection
from ..local_state.payload_codec import TABLE_DDL as DICTIONARY_DDL
from ..local_state.schema import MARKET_STREAM_V13

STREAM_STORE_NAME = 'imp-market-stream.sqlite3'
STREAM_STORE_VERSION = 1
META_DDL = 'CREATE TABLE stream_store_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)'
# Checked on every open that trusts a receipt; the records table is covered by the per-boot full scan.
CRITICAL_TABLES = ('stream_store_meta', 'payload_dictionaries', 'market_stream_runs', 'market_stream_checkpoints')
STREAM_TABLES = ('market_stream_records', 'market_stream_checkpoints', 'market_stream_runs', 'market_stream_gaps')


class StreamCheckpointWorker:
    """Coalesced PASSIVE checkpoints on a separate connection, never the row writer's lock.

    The writer retains a foreground automatic-checkpoint fallback and its existing
    storage ceiling. This worker owns no rows, lease, queue acknowledgements or
    migrations. WAL/NORMAL durability semantics remain unchanged.
    """

    def __init__(self, path: Path, identity: tuple[int, int]) -> None:
        self.path, self.identity = Path(path), identity
        self._wake, self._stop = threading.Event(), threading.Event()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._attempts = self._failures = 0
        self._last_seconds = self._max_seconds = 0.0
        self._error: str | None = None
        self._frames: tuple[int, int, int] | None = None

    def request(self) -> None:
        with self._lock:
            if self._stop.is_set():
                return
            if self._thread is None:
                thread = threading.Thread(target=self._run, name='imp-market-checkpoint', daemon=True)
                try:
                    thread.start()
                except RuntimeError:
                    self._failures += 1
                    self._error = 'CHECKPOINT_WORKER_START_FAILED'
                    return  # Row COMMIT already succeeded; never change its acknowledgement.
                self._thread = thread
            self._wake.set()

    def _check_identity(self) -> None:
        stat = self.path.stat()  # A missing file is never created by this worker.
        if (stat.st_dev, stat.st_ino) != self.identity:
            raise ValueError('MARKET_STORAGE_REPLACED')

    def _checkpoint(self, db: sqlite3.Connection) -> tuple[int, int, int]:
        return tuple(db.execute('PRAGMA wal_checkpoint(PASSIVE)').fetchone())

    def _run(self) -> None:
        db = None
        try:
            while not self._stop.is_set():
                self._wake.wait()
                self._wake.clear()
                if self._stop.is_set():
                    break
                started = time.perf_counter()
                try:
                    self._check_identity()
                    if db is None:
                        db = sqlite3.connect(self.path.resolve().as_uri() + '?mode=rw', uri=True,
                                             timeout=0, isolation_level=None)
                        self._check_identity()
                        db.execute('PRAGMA synchronous=NORMAL')
                    frames = self._checkpoint(db)
                    with self._lock:
                        self._frames, self._error = frames, None
                except Exception as exc:  # noqa: BLE001 - foreground fallback remains enabled
                    with self._lock:
                        self._failures += 1
                        self._error = str(exc) if str(exc).startswith('MARKET_') else type(exc).__name__
                finally:
                    with self._lock:
                        self._attempts += 1
                        self._last_seconds = time.perf_counter() - started
                        self._max_seconds = max(self._max_seconds, self._last_seconds)
                # Commit notifications during a checkpoint coalesce into one next
                # attempt. Never turn one tiny receipt into one synchronous fsync.
                self._stop.wait(1.0)
        finally:
            if db is not None:
                db.close()  # The writer connection stays open until this thread joins.

    def request_stop(self) -> None:
        self._stop.set()
        self._wake.set()

    def join(self, timeout: float) -> bool:
        with self._lock:
            thread = self._thread
        if thread is not None:
            thread.join(timeout=max(0.0, timeout))
        return thread is None or not thread.is_alive()

    def status(self) -> dict:
        with self._lock:
            return {'mode': 'BACKGROUND_PASSIVE_WITH_FOREGROUND_FALLBACK',
                    'worker_alive': bool(self._thread and self._thread.is_alive()),
                    'attempts': self._attempts, 'failures': self._failures, 'error': self._error,
                    'last_seconds': self._last_seconds, 'max_seconds': self._max_seconds,
                    'last_result': self._frames}


def stream_store_path(state_path: Path) -> Path:
    """Where the stream store of this state store lives (it may not exist yet).

    ``IMP_MARKET_STREAM_DIR`` lets a writer keep its own state store while still writing the
    market stream beside the canonical one (2026-11-16: the collector writes its news ledger to
    ``state-collector`` but the platform must keep reading the same market stream).
    """
    override = os.environ.get('IMP_MARKET_STREAM_DIR')
    base = Path(override) if override else Path(state_path).parent
    return base / STREAM_STORE_NAME


def stream_data_path(state_path: Path) -> Path:
    """The file that holds the stream tables: the stream store once split, else the state store."""
    split = stream_store_path(state_path)
    return split if split.is_file() else Path(state_path)


def _file_bytes(path: Path) -> int:
    wal = Path(str(path) + '-wal')
    return path.stat().st_size + (wal.stat().st_size if wal.exists() else 0)


def footprint_bytes(state_path: Path) -> int:
    """State store plus stream store, each with its WAL: what the owner-approved storage ceiling bounds."""
    state_path = Path(state_path)
    total = _file_bytes(state_path)
    from .ingress_journal import journal_path
    ingress = journal_path(state_path)
    if ingress.is_file():
        total += _file_bytes(ingress)
    split = stream_store_path(state_path)
    if split.is_file():
        total += _file_bytes(split)
    return total


def create_stream_store(path: Path) -> None:
    """A new, empty stream store. Refuses to touch an existing file."""
    path = Path(path)
    if path.exists():
        raise FileExistsError('MARKET_STREAM_STORE_EXISTS')
    db = sqlite3.connect(str(path), isolation_level=None)
    try:
        db.execute('PRAGMA auto_vacuum=INCREMENTAL')  # only takes effect before the first table
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('BEGIN IMMEDIATE')
        for statement in (*MARKET_STREAM_V13, DICTIONARY_DDL, META_DDL):
            db.execute(statement)
        db.execute('INSERT INTO stream_store_meta VALUES (?,?)', ('version', str(STREAM_STORE_VERSION)))
        db.execute('COMMIT')
    except BaseException:
        db.close()
        path.unlink(missing_ok=True)
        raise
    db.close()


def open_stream_store(path: Path, *, verify: bool | None = None) -> LocalStateConnection:
    """An existing stream store, integrity-checked like the state store (one full scan per boot, recorded in its own
    receipt) but never migrated into a state store."""
    connection = LocalStateConnection(Path(path), require_existing=True, verify=verify, migrate=False,
                                      critical_tables=CRITICAL_TABLES)
    try:
        row = connection.execute("SELECT value FROM stream_store_meta WHERE key='version'").fetchone()
        if row is None or int(row[0]) != STREAM_STORE_VERSION:
            raise ValueError('MARKET_STREAM_STORE_VERSION_UNKNOWN')
    except sqlite3.DatabaseError as exc:
        connection.close()
        raise ValueError('MARKET_STREAM_STORE_INVALID') from exc
    except Exception:
        connection.close()
        raise
    return connection
