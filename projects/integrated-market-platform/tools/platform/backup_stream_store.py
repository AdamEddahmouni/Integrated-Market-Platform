"""Verified backups of the market stream store (Founder Decision 04-A, 2026-11-13).

  backup_stream_store.py run       --source <imp-market-stream.sqlite3> --dest <dir> [--scheduled-by L] [limits]
  backup_stream_store.py preflight --source <imp-market-stream.sqlite3> --dest <dir> [limits]   checks; writes nothing
  backup_stream_store.py recover   --dest <dir>                     settles attempts whose process died
  backup_stream_store.py list      --dest <dir>                     accepted recovery points and recent attempts
  backup_stream_store.py verify    --dest <dir> --point <attempt id>  re-hashes one accepted point

The stream store (8.76 GB and about 10.4 million rows on 2026-11-13, on the D: hard drive) had no copy: the newest
file holding stream rows was the pre-split state store of 2026-10-27, without the ~7.1 million rows since. A copied
file is not a backup. ``run`` publishes a recovery point only after every step below has passed, each one failing
closed, and records every attempt, taken or not, in ``<dest>/attempts/<attempt id>.json``:

1. Preflight. A refusal is DEFERRED and copies nothing. The run must be outside the protected collection hours
   (Monday-Friday 04:00-20:00 America/New_York), with time to finish before the next ones. No whole-store check,
   FULL validation, benchmark or store maintenance may be running or waiting. The market ingress must be drained.
   The destination must be on another volume than the store (unless ``--allow-same-volume``) and keep
   ``--min-free-gib`` after both the copy and the restore drill. The store's volume must keep
   ``--source-min-free-gib``. One backup runs at a time (``stream-backup.lock``), and never while ``STOP`` exists.
2. Copy. One read transaction on the store, opened read-only (``mode=ro``), and the SQLite online backup API run in
   steps inside it. Every page comes from that one snapshot while the collector keeps writing: a WAL reader never
   blocks the writer, whose checkpoints are all PASSIVE. The steps are paced to ``--read-mib-s``. The copy stops
   (ABORTED) at the deadline, on a ``STOP`` file, or when the held snapshot has let the store's WAL grow by
   ``--max-wal-growth-mib``. The store's verify lock is held meanwhile, so no whole-store check starts beside it.
   The copy is written to ``work/<attempt id>/copy`` and flushed once.
3. Consistency. The same facts are read from the snapshot (inside the transaction, before and after the copy) and
   from the copy, and must be equal: page size and count, freelist, schema digest, the small tables' digests
   (metadata, dictionaries, checkpoints, runs, gaps), the first and last rowid, and a digest of rows sampled
   across the rowid range. The records table is never counted on the live store.
4. Restore drill, isolated. The copy is copied again into ``work/<attempt id>/restore`` (SHA-256 identical) and
   checked with the nightly procedure: an in-order read, a page cache from ``verify_cache_kib``, then
   ``PRAGMA integrity_check``. It gets its own receipt there and is opened through the stream store's own reader
   (``open_stream_store``), which trusts that receipt only after its critical-table check. Through that reader the
   drill checks the schema version, every checkpointed stream's last record by primary key, the history index
   (query plan and per-stream event ranges), the sampled rows with their payloads decoded, and the row count. The
   drill never opens the live store or the state store.
5. Publish. The copy's folder is renamed to ``points/<attempt id>`` and listed in ``STREAM-BACKUP-INDEX.json``. Only
   then is it an accepted recovery point. This tool deletes nothing in the destination except its own unaccepted
   work folders. There is no rotation: when the destination has no room for one more point, the run is DEFERRED.

States: SCHEDULED and RUNNING; then DEFERRED, ABORTED, FAILED or VERIFICATION_FAILED; or COPY_COMPLETE,
RESTORE_VERIFIED and ACCEPTED. The next run (or ``recover``) marks an attempt whose process died INTERRUPTED and
removes its work folder; such an attempt never becomes a recovery point. A point renamed but not yet listed when
its process died is listed by that recovery only when its SHA-256 still matches the attempt's receipt.

Exit codes: 0 ACCEPTED (``preflight``: would proceed), 2 FAILED or VERIFICATION_FAILED, 3 DEFERRED or ABORTED,
4 the store does not exist.

The live store is only read. A check of the copy does not renew the live store's integrity receipt: that receipt is
bound to the live file's identity, and only verify_state_store.py renews it.

A restore is the owner's decision and never automatic. Stop IMP through the keeper and keep the damaged stream store
aside with its -wal and -shm. Copy ``points/<id>/imp-market-stream.sqlite3`` into the state directory and start IMP
through the keeper. The open runs a full check, because the new file has no receipt. Rows captured after the point's
snapshot are not in it.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import uuid
from contextlib import closing
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
for _entry in (ROOT / "src", ROOT):
    if str(_entry) not in sys.path:
        sys.path.insert(0, str(_entry))

from market_platform_foundation.local_state import integrity_receipt as receipts  # noqa: E402
from market_platform_foundation.local_state.connection import corruption_error  # noqa: E402
from market_platform_foundation.local_state.payload_codec import PayloadCodec  # noqa: E402
from market_platform_foundation.market_data import stream_store  # noqa: E402
from market_platform_foundation.market_data.ingress_journal import journal_path  # noqa: E402

ATTEMPT_SCHEMA = "imp-stream-backup-attempt/1.0.0"
INDEX_SCHEMA = "imp-stream-backup-index/1.0.0"
INDEX_NAME = "STREAM-BACKUP-INDEX.json"
LOCK_NAME = "stream-backup.lock"
STOP_NAME = "STOP"
STORE_NAME = stream_store.STREAM_STORE_NAME
STATE_NAME = "imp-state.sqlite3"
RECORDS = "market_stream_records"
SMALL_TABLES = ("stream_store_meta", "payload_dictionaries", "market_stream_checkpoints", "market_stream_runs",
                "market_stream_gaps")
DRILL_LABEL = "stream-backup-restore-drill"

EXIT_ACCEPTED, EXIT_FAILED, EXIT_NOT_TAKEN, EXIT_MISSING = 0, 2, 3, 4
EXIT_CODES = {"ACCEPTED": EXIT_ACCEPTED, "FAILED": EXIT_FAILED, "VERIFICATION_FAILED": EXIT_FAILED,
              "DEFERRED": EXIT_NOT_TAKEN, "ABORTED": EXIT_NOT_TAKEN}
NON_TERMINAL = ("SCHEDULED", "RUNNING", "COPY_COMPLETE", "RESTORE_VERIFIED")

# Monday-Friday, America/New_York: the collector's protected hours (no heavy work on the store's drive).
PROTECTED_HOURS = ((4, 0), (20, 0))
DEADLINE_MARGIN_SECONDS = 15 * 60
DEFAULT_MIN_FREE_GIB = 15.0
DEFAULT_SOURCE_MIN_FREE_GIB = 5.0
DEFAULT_MAX_WAL_GROWTH_MIB = 256.0
DEFAULT_READ_MIB_S = 16.0
DEFAULT_MAX_INGRESS_PENDING = 1000
# The time estimate assumes the slowest rates measured on 2026-11-13: the D: read beside the collector ran at
# 4.0 MB/s during the 11-13 nightly prewarm; the check of a copy on C: is assumed no faster.
ESTIMATE_SOURCE_MIB_S = 4.0
ESTIMATE_DEST_MIB_S = 50.0
ESTIMATE_CHECK_MIB_S = 4.0
STEP_PAGES = 1024
HEARTBEAT_SECONDS = 30
SOURCE_BUSY_TIMEOUT_SECONDS = 30.0
SOURCE_OPEN_TRIES = 3
SOURCE_RETRY_SECONDS = 10.0
SAMPLE_POINTS = 48
SAMPLE_TAIL = 16
COPY_CHUNK_BYTES = 8 * 1024 * 1024
WORK_OVERHEAD_BYTES = 64 * 1024 * 1024
# ``--fixture`` (isolated rehearsal only): a source this small may be copied in protected hours beside other jobs.
FIXTURE_MAX_BYTES = 64 * 1024 * 1024
PROCESS_LIST_TIMEOUT_SECONDS = 60
NO_WINDOW = int(getattr(subprocess, "CREATE_NO_WINDOW", 0) or 0)

# Command lines that must not share the storage with a backup: heavy readers or writers of the same files, and the
# FULL launcher that waits for its start time (scheduled counts as running).
CONFLICTS = (
    ("INTEGRITY_CHECK_RUNNING", re.compile(r"verify_state_store\.py", re.IGNORECASE)),
    ("VALIDATION_RUNNING_OR_SCHEDULED", re.compile(
        r"full_validation\w*\.py|imp\.py\"?\s+(validate|test)\b|validate\.py\"?\s+(full|changed|fast)\b",
        re.IGNORECASE)),
    ("BENCHMARK_RUNNING", re.compile(r"run_matrix\.py|run_ssd_matrix|run_d_matrix|capture_load_bench\.py",
                                     re.IGNORECASE)),
    ("STORE_MAINTENANCE_RUNNING", re.compile(
        r"(archive|split)_stream_store\.py|backup_state_store\.py|compact_coverage_ledger\.py", re.IGNORECASE)),
)


class Outcome(Exception):
    """How an attempt ends early: its final state, a reason code and details for the receipt."""

    def __init__(self, state: str, reason: str, **detail: Any) -> None:
        super().__init__(reason)
        self.state, self.reason, self.detail = state, reason, detail


@dataclass(frozen=True)
class Limits:
    min_free_gib: float = DEFAULT_MIN_FREE_GIB
    source_min_free_gib: float = DEFAULT_SOURCE_MIN_FREE_GIB
    max_wal_growth_mib: float = DEFAULT_MAX_WAL_GROWTH_MIB
    read_mib_s: float = DEFAULT_READ_MIB_S
    max_ingress_pending: int = DEFAULT_MAX_INGRESS_PENDING
    allow_same_volume: bool = False
    fixture: bool = False
    step_pages: int = STEP_PAGES


# ---------------------------------------------------------------------------------------------- files and paths
def _iso(epoch: float) -> str:
    return datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _write_json(path: Path, body: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(json.dumps(body, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _fsync(path: Path) -> None:
    with open(path, "rb+") as handle:
        os.fsync(handle.fileno())


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(COPY_CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def _existing(path: Path) -> Path:
    """``path`` or its nearest existing parent (the volume a folder not yet created will be on)."""
    path = Path(path).absolute()
    while not path.exists() and path.parent != path:
        path = path.parent
    return path


def _volume(path: Path) -> int:
    return int(os.stat(_existing(path)).st_dev)


def _free(path: Path) -> int:
    return int(shutil.disk_usage(_existing(path)).free)


def _file_bytes(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _wal(path: Path) -> Path:
    return Path(str(path) + "-wal")


@dataclass(frozen=True)
class Layout:
    dest: Path

    @property
    def index(self) -> Path:
        return self.dest / INDEX_NAME

    @property
    def lock(self) -> Path:
        return self.dest / LOCK_NAME

    @property
    def stop(self) -> Path:
        return self.dest / STOP_NAME

    @property
    def attempts(self) -> Path:
        return self.dest / "attempts"

    def attempt(self, attempt_id: str) -> Path:
        return self.attempts / f"{attempt_id}.json"

    def work(self, attempt_id: str) -> Path:
        return self.dest / "work" / attempt_id

    def copy(self, attempt_id: str) -> Path:
        return self.work(attempt_id) / "copy" / STORE_NAME

    def restore(self, attempt_id: str) -> Path:
        return self.work(attempt_id) / "restore" / STORE_NAME

    def point(self, attempt_id: str) -> Path:
        return self.dest / "points" / attempt_id


def load_index(layout: Layout) -> list[dict[str, Any]]:
    body = _read_json(layout.index)
    return list(body.get("points") or []) if body else []


def _add_to_index(layout: Layout, entry: dict[str, Any]) -> None:
    points = [point for point in load_index(layout) if point.get("attempt_id") != entry["attempt_id"]]
    _write_json(layout.index, {"schema": INDEX_SCHEMA, "points": [*points, entry]})


class BackupLock:
    """One backup per destination: an OS lock on ``stream-backup.lock``, released by the OS if the process dies."""

    def __init__(self, path: Path) -> None:
        self.path, self._handle = path, None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = open(self.path, "a+b")
        try:
            handle.seek(0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return False
        self._handle = handle
        return True

    def release(self) -> None:
        if self._handle is None:
            return
        try:
            if os.name == "nt":
                import msvcrt

                self._handle.seek(0)
                try:
                    msvcrt.locking(self._handle.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
        finally:
            self._handle.close()
            self._handle = None


class Attempt:
    """One attempt's receipt, rewritten whole at every change. Its state history is kept in order."""

    def __init__(self, layout: Layout, *, scheduled_by: str, clock: Callable[[], float]) -> None:
        self.layout, self.clock = layout, clock
        now = clock()
        stamp = datetime.datetime.fromtimestamp(now, datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.id = f"SB-{stamp}-{uuid.uuid4().hex[:8]}"
        self.body: dict[str, Any] = {
            "schema": ATTEMPT_SCHEMA, "attempt_id": self.id, "state": None, "reason": None,
            "scheduled_by": scheduled_by, "pid": os.getpid(), "started_at": _iso(now), "started_epoch": now,
            "finished_at": None, "duration_seconds": None, "history": [],
        }
        self.set("SCHEDULED")

    def set(self, state: str | None = None, **fields: Any) -> None:
        now = self.clock()
        if state is not None:
            self.body["state"] = state
            self.body["history"].append({"state": state, "at": _iso(now)})
        self.body.update(fields, heartbeat_epoch=now)
        _write_json(self.layout.attempt(self.id), self.body)

    def finish(self, state: str, reason: str | None = None, **fields: Any) -> None:
        now = self.clock()
        self.set(state, reason=reason, finished_at=_iso(now),
                 duration_seconds=round(now - float(self.body["started_epoch"]), 3), **fields)


# ---------------------------------------------------------------------------------------------- time
def _eastern(epoch: float) -> datetime.datetime:
    try:
        from zoneinfo import ZoneInfo

        return datetime.datetime.fromtimestamp(epoch, ZoneInfo("America/New_York"))
    except Exception:  # noqa: BLE001 - no tz database: this PC keeps Eastern time (the keeper assumes the same)
        return datetime.datetime.fromtimestamp(epoch)


def in_protected_hours(epoch: float) -> bool:
    local = _eastern(epoch)
    (start_hour, start_minute), (end_hour, end_minute) = PROTECTED_HOURS
    minutes = local.hour * 60 + local.minute
    return local.weekday() < 5 and start_hour * 60 + start_minute <= minutes < end_hour * 60 + end_minute


def next_protected_start(epoch: float) -> float:
    (start_hour, start_minute), _ = PROTECTED_HOURS
    day = _eastern(epoch).replace(hour=start_hour, minute=start_minute, second=0, microsecond=0)
    for _ in range(8):
        if day.weekday() < 5 and day.timestamp() > epoch:
            return day.timestamp()
        day = (day + datetime.timedelta(days=1)).replace(hour=start_hour, minute=start_minute)
    raise AssertionError("unreachable: a weekday falls within any eight days")


def estimate_seconds(source_bytes: int) -> float:
    mib = source_bytes / 1024 ** 2
    return mib / ESTIMATE_SOURCE_MIB_S + 2 * mib / ESTIMATE_DEST_MIB_S + mib / ESTIMATE_CHECK_MIB_S


# ---------------------------------------------------------------------------------------------- observations
def list_processes() -> list[tuple[int, str]]:
    """(pid, command line) of every process. Raises OSError when the list cannot be read (the caller defers)."""
    if os.name == "nt":
        command = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                   "Get-CimInstance Win32_Process | Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress"]
    else:
        command = ["ps", "-eo", "pid=,args="]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=PROCESS_LIST_TIMEOUT_SECONDS,
                                creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired as exc:
        raise OSError("PROCESS_LIST_TIMEOUT") from exc
    if result.returncode != 0 or not result.stdout.strip():
        raise OSError("PROCESS_LIST_FAILED")
    if os.name != "nt":
        rows = [line.strip().split(None, 1) for line in result.stdout.splitlines() if line.strip()]
        return [(int(row[0]), row[1] if len(row) > 1 else "") for row in rows]
    items = json.loads(result.stdout)
    items = items if isinstance(items, list) else [items]
    return [(int(item.get("ProcessId") or 0), str(item.get("CommandLine") or "")) for item in items]


def conflicts(processes: list[tuple[int, str]], *, own_pid: int) -> list[dict[str, Any]]:
    found = []
    for pid, command in processes:
        if pid == own_pid:
            continue
        for reason, pattern in CONFLICTS:
            if pattern.search(command):
                found.append({"reason": reason, "pid": pid, "command": command[:200]})
                break
    return found


def ingress_pending(source: Path) -> int | None:
    """The market ingress journal's pending receipts (read-only), or None when this store has no journal."""
    journal = journal_path(Path(source).parent / STATE_NAME)
    if not journal.is_file():
        return None
    db = sqlite3.connect(journal.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
    try:
        return int(db.execute("SELECT pending FROM counters WHERE singleton=1").fetchone()[0])
    finally:
        db.close()


def _digest(rows: Any) -> tuple[int, str]:
    digest, count = hashlib.sha256(), 0
    for row in rows:
        digest.update(repr(tuple(row)).encode("utf-8"))
        digest.update(b"\n")
        count += 1
    return count, digest.hexdigest()


def _sampled_rowids(db: Any, low: int, high: int) -> list[int]:
    points = {low + (high - low) * i // (SAMPLE_POINTS - 1) for i in range(SAMPLE_POINTS)}
    found = set()
    for point in sorted(points):
        row = db.execute(f"SELECT rowid FROM {RECORDS} WHERE rowid>=? ORDER BY rowid LIMIT 1", (point,)).fetchone()
        if row is not None:
            found.add(int(row[0]))
    found.update(int(row[0]) for row in db.execute(
        f"SELECT rowid FROM {RECORDS} ORDER BY rowid DESC LIMIT ?", (SAMPLE_TAIL,)).fetchall())
    return sorted(found)


def _sample_rows(db: Any, rowids: list[int]) -> list[Any]:
    return [db.execute(f"SELECT rowid,* FROM {RECORDS} WHERE rowid=?", (rowid,)).fetchone() for rowid in rowids]


def facts(db: Any, *, rowids: list[int] | None = None) -> dict[str, Any]:
    """What a copy must share with the snapshot it came from. Cheap on the live store: pragmas, the small tables,
    the ends of the rowid range and point lookups; never a scan or a count of the records table."""
    page_size = int(db.execute("PRAGMA page_size").fetchone()[0])
    page_count = int(db.execute("PRAGMA page_count").fetchone()[0])
    _, schema = _digest(db.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name").fetchall())
    present = {str(row[0]) for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    tables = {}
    for table in SMALL_TABLES:
        if table in present:
            count, digest = _digest(db.execute(f'SELECT * FROM "{table}" ORDER BY rowid').fetchall())
            tables[table] = {"rows": count, "sha256": digest}
    low, high = db.execute(f"SELECT min(rowid), max(rowid) FROM {RECORDS}").fetchone()
    records: dict[str, Any] = {"min_rowid": low, "max_rowid": high, "sampled_rowids": [], "sample_sha256": None,
                               "max_rowid_received_ns": None}
    if high is not None:
        records["sampled_rowids"] = rowids if rowids is not None else _sampled_rowids(db, int(low), int(high))
        _, records["sample_sha256"] = _digest(_sample_rows(db, records["sampled_rowids"]))
        records["max_rowid_received_ns"] = db.execute(
            f"SELECT received_ns FROM {RECORDS} WHERE rowid=?", (high,)).fetchone()[0]
    return {"page_size": page_size, "page_count": page_count, "bytes": page_size * page_count,
            "freelist_count": int(db.execute("PRAGMA freelist_count").fetchone()[0]), "schema_sha256": schema,
            "tables": tables, "records": records}


def _differences(left: dict[str, Any], right: dict[str, Any]) -> list[str]:
    keys = sorted(set(left) | set(right))
    return [key for key in keys if left.get(key) != right.get(key)]


def _open_copy(path: Path) -> sqlite3.Connection:
    """A read-only, lock-free view of a copy nothing else writes (``immutable``: no -wal or -shm is consulted)."""
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)


# ---------------------------------------------------------------------------------------------- preflight
def _inside_state_directory(source: Path, dest: Path) -> bool:
    """The live state directory holds the stores and their sidecars only; a backup never writes there."""
    resolved_dest, state_dir = Path(dest).absolute(), Path(source).absolute().parent
    return resolved_dest == state_dir or state_dir in resolved_dest.parents


def preflight(source: Path, dest: Path, limits: Limits, *, now: float,
              processes: Callable[[], list[tuple[int, str]]] = list_processes) -> dict[str, Any]:
    """Every reason not to start now (empty: go), and what was measured. Reads only."""
    layout = Layout(dest)
    problems: list[str] = []
    source_bytes = _file_bytes(source) + _file_bytes(_wal(source))
    estimate = estimate_seconds(source_bytes)
    report: dict[str, Any] = {"at": _iso(now), "source": str(source), "dest": str(dest), "limits": asdict(limits),
                              "source_bytes": source_bytes, "estimate_seconds": round(estimate, 1)}
    try:
        with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)) as db:
            row = db.execute("SELECT value FROM stream_store_meta WHERE key='version'").fetchone()
        if row is None or int(row[0]) != stream_store.STREAM_STORE_VERSION:
            problems.append("SOURCE_NOT_A_STREAM_STORE")
    except sqlite3.Error as exc:
        problems.append("SOURCE_UNREADABLE")
        report["source_error"] = f"{type(exc).__name__}: {exc}"[:200]
    if limits.fixture:
        if source_bytes > FIXTURE_MAX_BYTES:
            problems.append("FIXTURE_TOO_LARGE")
        deadline = now + max(600.0, 4 * estimate)
    else:
        if in_protected_hours(now):
            problems.append("PROTECTED_HOURS")
        deadline = next_protected_start(now) - DEADLINE_MARGIN_SECONDS
        if now + estimate > deadline:
            problems.append("NOT_ENOUGH_TIME_BEFORE_PROTECTED_HOURS")
    report["deadline"] = _iso(deadline)
    report["deadline_epoch"] = deadline
    if layout.stop.exists():
        problems.append("STOP_FILE")
    status = receipts.verification_in_progress(source)
    if status is not None:
        problems.append("INTEGRITY_CHECK_RUNNING")
        report["verify_status"] = status
    if not limits.fixture:
        try:
            found = conflicts(processes(), own_pid=os.getpid())
        except (OSError, ValueError) as exc:
            problems.append("PROCESS_LIST_UNAVAILABLE")
            report["process_list_error"] = str(exc)[:200]
        else:
            report["conflicting_processes"] = found
            problems.extend(dict.fromkeys(item["reason"] for item in found))
        try:
            pending = ingress_pending(source)
        except (sqlite3.Error, TypeError) as exc:
            problems.append("MARKET_INGRESS_UNREADABLE")
            report["ingress_error"] = f"{type(exc).__name__}: {exc}"[:200]
        else:
            report["ingress_pending"] = pending
            if pending is not None and pending > limits.max_ingress_pending:
                problems.append("MARKET_INGRESS_BACKLOG")
    if _inside_state_directory(source, dest):
        problems.append("DEST_INSIDE_STATE_DIRECTORY")
    same_volume = _volume(source) == _volume(dest)
    report["same_volume"] = same_volume
    if same_volume and not limits.allow_same_volume:
        problems.append("DEST_ON_SOURCE_VOLUME")
    dest_free, source_free = _free(dest), _free(source)
    dest_need = 2 * source_bytes + WORK_OVERHEAD_BYTES + int(limits.min_free_gib * 1024 ** 3)
    source_need = int((limits.source_min_free_gib * 1024 + limits.max_wal_growth_mib) * 1024 ** 2)
    report.update(dest_free_bytes=dest_free, dest_need_bytes=dest_need, source_free_bytes=source_free,
                  source_need_bytes=source_need, available_memory_bytes=receipts.available_memory_bytes())
    if dest_free < dest_need:
        problems.append("DEST_LOW_SPACE")
    if source_free < source_need:
        problems.append("SOURCE_VOLUME_LOW_SPACE")
    report["problems"] = problems
    return report


# ---------------------------------------------------------------------------------------------- copy
def _copy(source: Path, target: Path, *, attempt: Attempt, limits: Limits, deadline: float, stop: Path,
          dest_room: Callable[[int], None], clock: Callable[[], float], sleep: Callable[[float], None],
          on_step: Callable[[int, int], None] | None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Copy one snapshot of ``source`` to ``target``: the snapshot's facts and the copy's statistics."""
    wal = _wal(source)
    stats: dict[str, Any] = {"wal_bytes_start": _file_bytes(wal), "wal_bytes_peak": 0, "source_open_tries": 0}
    src = None
    for attempt_number in range(1, SOURCE_OPEN_TRIES + 1):
        stats["source_open_tries"] = attempt_number
        src = sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True, timeout=SOURCE_BUSY_TIMEOUT_SECONDS,
                              isolation_level=None)
        try:
            src.execute("BEGIN")
            before = facts(src)  # its first read opens the snapshot every later page comes from
            break
        except sqlite3.OperationalError as exc:
            src.close()
            src = None
            if "locked" not in str(exc) and "busy" not in str(exc):
                raise
            if attempt_number == SOURCE_OPEN_TRIES:
                raise Outcome("DEFERRED", "SOURCE_LOCKED", error=str(exc)[:200], tries=attempt_number) from exc
            sleep(SOURCE_RETRY_SECONDS)
    assert src is not None
    try:
        dest_room(before["bytes"])
        target.parent.mkdir(parents=True, exist_ok=True)
        started = clock()
        stats["wal_bytes_peak"] = stats["wal_bytes_start"]
        beat = {"at": started}

        def progress(status: int, remaining: int, total: int) -> None:
            done, now = total - remaining, clock()
            if on_step is not None:
                on_step(done, total)
            if stop.exists():
                raise Outcome("ABORTED", "STOP_FILE", pages_done=done, pages_total=total)
            if now >= deadline:
                raise Outcome("ABORTED", "DEADLINE_REACHED", pages_done=done, pages_total=total)
            wal_now = _file_bytes(wal)
            stats["wal_bytes_peak"] = max(stats["wal_bytes_peak"], wal_now)
            if wal_now - stats["wal_bytes_start"] > limits.max_wal_growth_mib * 1024 ** 2:
                raise Outcome("ABORTED", "SOURCE_WAL_GROWTH", wal_bytes=wal_now, pages_done=done, pages_total=total)
            if now - beat["at"] >= HEARTBEAT_SECONDS:
                beat["at"] = now
                attempt.set(copy_progress={"pages_done": done, "pages_total": total})
            if limits.read_mib_s > 0:
                wait = done * before["page_size"] / (limits.read_mib_s * 1024 ** 2) - (now - started)
                if wait > 0:
                    sleep(min(wait, max(0.0, deadline - now)))

        dst = sqlite3.connect(str(target), isolation_level=None)
        try:
            dst.execute("PRAGMA synchronous=OFF")  # one flush below, after the last page
            src.backup(dst, pages=max(1, int(limits.step_pages)), progress=progress)
        finally:
            dst.close()
        stats["copy_seconds"] = round(clock() - started, 3)
        after = facts(src, rowids=before["records"]["sampled_rowids"])
    finally:
        src.close()
    if after != before:
        raise Outcome("FAILED", "SNAPSHOT_MOVED_DURING_COPY", differences=_differences(before, after))
    _fsync(target)
    stats.update(copy_bytes=_file_bytes(target), wal_bytes_end=_file_bytes(wal))
    return before, stats


def _copy_file(source: Path, target: Path) -> str:
    """Copy a closed file, flush it, and return the SHA-256 of what was read."""
    digest = hashlib.sha256()
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(source, "rb") as reader, open(target, "wb") as writer:
        while chunk := reader.read(COPY_CHUNK_BYTES):
            digest.update(chunk)
            writer.write(chunk)
        writer.flush()
        os.fsync(writer.fileno())
    return digest.hexdigest()


# ---------------------------------------------------------------------------------------------- restore drill
def _check(path: Path, *, deadline: float, stop: Path, clock: Callable[[], float]) -> dict[str, Any]:
    """The nightly procedure (verify_state_store.py) on an isolated copy: an in-order read, a page cache sized for
    the file, then ``PRAGMA integrity_check``. It stops (ABORTED) at the deadline or on a STOP file."""
    started = clock()
    warm = receipts.prewarm(path)
    cache_kib = receipts.verify_cache_kib(path.stat().st_size, receipts.available_memory_bytes())
    stopped: list[str] = []

    def progress() -> int:
        if clock() >= deadline:
            stopped.append("DEADLINE_REACHED_DURING_CHECK")
        elif stop.exists():
            stopped.append("STOP_FILE_DURING_CHECK")
        return 1 if stopped else 0

    db = sqlite3.connect(str(path), isolation_level=None)  # the drill's own copy; never the live store
    try:
        db.execute("PRAGMA query_only=1")
        if cache_kib:
            db.execute(f"PRAGMA cache_size=-{int(cache_kib)}")
        db.set_progress_handler(progress, receipts.PROGRESS_STEP)
        try:
            result = receipts.full_check(db)
        except sqlite3.DatabaseError as exc:
            if stopped:
                raise Outcome("ABORTED", stopped[0]) from exc
            if not corruption_error(exc):
                raise
            result = f"{type(exc).__name__}:{exc}"
    finally:
        db.close()
    return {"result": result[:500], "seconds": round(clock() - started, 3), "prewarm": warm, "cache_kib": cache_kib}


def _plan(connection: Any, sql: str, params: tuple[Any, ...]) -> str:
    return " | ".join(str(tuple(row)[-1]) for row in connection.execute("EXPLAIN QUERY PLAN " + sql, params).fetchall())


def _reader_checks(path: Path, snapshot: dict[str, Any]) -> dict[str, Any]:
    """Open the restored copy through the stream store's own reader and read it as the platform would."""
    connection = stream_store.open_stream_store(path)
    try:
        verification = dict(connection.verification)
        if verification.get("mode") != "RECEIPT":
            raise Outcome("VERIFICATION_FAILED", "READER_DID_NOT_TRUST_THE_DRILL_RECEIPT", verification=verification)
        restored = facts(connection, rowids=snapshot["records"]["sampled_rowids"])
        differences = _differences(snapshot, restored)
        if differences:
            raise Outcome("VERIFICATION_FAILED", "RESTORED_COPY_DIFFERS_FROM_SNAPSHOT", differences=differences)
        by_id = f"SELECT provider,symbol,capability,event_ns,received_ns FROM {RECORDS} WHERE record_id=?"
        by_stream = (f"SELECT min(event_ns),max(event_ns) FROM {RECORDS} "
                     "WHERE provider=? AND symbol=? AND capability=?")
        streams, missing, plans = [], [], {}
        for stream_id, event_ns, received_ns, last_record_id in connection.execute(
                "SELECT stream_id,event_ns,received_ns,last_record_id FROM market_stream_checkpoints "
                "ORDER BY stream_id").fetchall():
            record = connection.execute(by_id, (last_record_id,)).fetchone()
            if record is None:
                missing.append(stream_id)
                continue
            key = (record[0], record[1], record[2])
            first, last = connection.execute(by_stream, key).fetchone()
            streams.append({"stream_id": stream_id, "provider": key[0], "symbol": key[1], "capability": key[2],
                            "checkpoint_event_ns": event_ns, "checkpoint_received_ns": received_ns,
                            "first_event_ns": first, "last_event_ns": last})
            if not plans:
                plans = {"by_record_id": _plan(connection, by_id, (last_record_id,)),
                         "by_stream": _plan(connection, by_stream, key)}
        if missing:
            raise Outcome("VERIFICATION_FAILED", "CHECKPOINTED_RECORD_MISSING", streams=missing[:50])
        if streams and ("sqlite_autoindex_market_stream_records" not in plans["by_record_id"]
                        or "market_stream_history" not in plans["by_stream"]):
            raise Outcome("VERIFICATION_FAILED", "INDEX_NOT_USED", plans=plans)
        codec, decoded = PayloadCodec(connection), 0
        for row in _sample_rows(connection, snapshot["records"]["sampled_rowids"]):
            try:
                json.loads(codec.decode(row["payload_json"]))
            except (ValueError, TypeError) as exc:
                raise Outcome("VERIFICATION_FAILED", "PAYLOAD_UNREADABLE", rowid=row[0],
                              error=f"{type(exc).__name__}: {exc}"[:200]) from exc
            decoded += 1
        count = int(connection.execute(f"SELECT count(*) FROM {RECORDS}").fetchone()[0])
        low, high = snapshot["records"]["min_rowid"], snapshot["records"]["max_rowid"]
        if high is not None and not 0 < count <= int(high) - int(low) + 1:
            raise Outcome("VERIFICATION_FAILED", "RECORD_COUNT_IMPOSSIBLE", count=count)
    finally:
        connection.close()
    return {"verification": verification, "record_count": count, "streams": len(streams),
            "stream_ranges": streams, "query_plans": plans, "payloads_decoded": decoded,
            "version": stream_store.STREAM_STORE_VERSION}


# ---------------------------------------------------------------------------------------------- recovery
def recover(layout: Layout, *, own: str | None = None, clock: Callable[[], float] = time.time) -> list[dict[str, Any]]:
    """Settle attempts whose process ended before a final state. Only while holding the destination's lock."""
    settled: list[dict[str, Any]] = []
    listed = {point.get("attempt_id") for point in load_index(layout)}
    for path in sorted(layout.attempts.glob("*.json")) if layout.attempts.is_dir() else []:
        body = _read_json(path)
        if not body or body.get("attempt_id") == own or body.get("state") not in NON_TERMINAL:
            continue
        attempt_id, point = str(body["attempt_id"]), layout.point(str(body["attempt_id"]))
        note: dict[str, Any] = {"attempt_id": attempt_id, "was": body.get("state"), "phase": body.get("phase")}
        if point.is_dir() and attempt_id not in listed:
            entry = body.get("index_entry")
            stored = point / STORE_NAME
            if body.get("state") == "RESTORE_VERIFIED" and entry and stored.is_file() \
                    and _sha256(stored) == entry.get("sha256"):
                _add_to_index(layout, {**entry, "recovered_at": _iso(clock())})
                body.update(state="ACCEPTED", reason="PUBLISHED_BEFORE_INTERRUPTION", finished_at=_iso(clock()))
                body["history"] = [*body.get("history", []), {"state": "ACCEPTED", "at": _iso(clock())}]
                _write_json(path, body)
                _write_json(point / "ATTEMPT.json", body)
                settled.append({**note, "now": "ACCEPTED"})
                continue
            note["unlisted_point_kept"] = str(point)  # never deleted here; it is simply not a recovery point
        body.update(state="INTERRUPTED", reason=f"PROCESS_ENDED_IN_{body.get('phase') or body.get('state')}",
                    finished_at=_iso(clock()))
        body["history"] = [*body.get("history", []), {"state": "INTERRUPTED", "at": _iso(clock())}]
        _write_json(path, body)
        shutil.rmtree(layout.work(attempt_id), ignore_errors=True)
        settled.append({**note, "now": "INTERRUPTED"})
    work_root = layout.dest / "work"
    for folder in sorted(work_root.iterdir()) if work_root.is_dir() else []:
        if folder.name == own:
            continue
        body = _read_json(layout.attempt(folder.name))
        if body is None or body.get("state") not in NON_TERMINAL:
            shutil.rmtree(folder, ignore_errors=True)
            settled.append({"attempt_id": folder.name, "removed_work_folder": True})
    return settled


# ---------------------------------------------------------------------------------------------- run
def _live_evidence(source: Path) -> dict[str, Any]:
    stat = source.stat()
    receipt = receipts.receipt_path(source)
    return {"identity": {"st_dev": int(stat.st_dev), "st_ino": int(stat.st_ino)}, "size_bytes": int(stat.st_size),
            "wal_bytes": _file_bytes(_wal(source)), "mtime_epoch": stat.st_mtime,
            "receipt_sha256": _sha256(receipt) if receipt.is_file() else None,
            "receipt_problem": receipts.receipt_problem(source), "verify_status": receipts.read_status(source)}


def run(source: Path, dest: Path, *, limits: Limits = Limits(), scheduled_by: str = "operator",
        clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep,
        processes: Callable[[], list[tuple[int, str]]] = list_processes,
        on_step: Callable[[int, int], None] | None = None,
        on_phase: Callable[[str, Layout, str], None] | None = None) -> tuple[int, dict[str, Any]]:
    """One backup attempt. ``on_step`` and ``on_phase`` let tests interrupt or damage a run at a known point."""
    source, layout = Path(source).absolute(), Layout(Path(dest).absolute())
    if _inside_state_directory(source, layout.dest):
        return EXIT_FAILED, {"state": "FAILED", "reason": "DEST_INSIDE_STATE_DIRECTORY", "dest": str(layout.dest)}
    try:
        layout.attempts.mkdir(parents=True, exist_ok=True)
        attempt = Attempt(layout, scheduled_by=scheduled_by, clock=clock)
    except OSError as exc:
        return EXIT_FAILED, {"state": "FAILED", "reason": "DEST_UNWRITABLE", "error": f"{type(exc).__name__}: {exc}"}
    lock = BackupLock(layout.lock)
    if not lock.acquire():
        attempt.finish("DEFERRED", "ANOTHER_BACKUP_RUNNING")
        return EXIT_NOT_TAKEN, attempt.body
    cpu, published = time.process_time(), False

    def phase(name: str, state: str | None = None, **fields: Any) -> None:
        attempt.set(state, phase=name, **fields)
        if on_phase is not None:
            on_phase(name, layout, attempt.id)

    try:
        attempt.set("RUNNING", phase="RECOVERY", recovered=recover(layout, own=attempt.id, clock=clock))
        if not source.is_file():
            attempt.finish("FAILED", "SOURCE_MISSING", source=str(source))
            return EXIT_MISSING, attempt.body
        live_before = _live_evidence(source)
        report = preflight(source, layout.dest, limits, now=clock(), processes=processes)
        phase("PREFLIGHT", preflight=report, live_before=live_before)
        if report["problems"]:
            raise Outcome("DEFERRED", report["problems"][0])
        deadline = float(report["deadline_epoch"])

        def dest_room(snapshot_bytes: int) -> None:
            need = 2 * snapshot_bytes + WORK_OVERHEAD_BYTES + int(limits.min_free_gib * 1024 ** 3)
            if _free(layout.dest) < need:
                raise Outcome("DEFERRED", "DEST_LOW_SPACE", snapshot_bytes=snapshot_bytes, need_bytes=need)

        copy_path, restore_path = layout.copy(attempt.id), layout.restore(attempt.id)
        verify_lock = receipts.VerifyLock(source)
        if not verify_lock.acquire(blocking=False):
            raise Outcome("DEFERRED", "INTEGRITY_CHECK_LOCK_HELD")
        try:
            if receipts.verification_in_progress(source) is not None:
                raise Outcome("DEFERRED", "INTEGRITY_CHECK_RUNNING")
            phase("COPY", snapshot_opened_at=_iso(clock()))
            snapshot, copy_stats = _copy(source, copy_path, attempt=attempt, limits=limits, deadline=deadline,
                                         stop=layout.stop, dest_room=dest_room, clock=clock, sleep=sleep,
                                         on_step=on_step)
        finally:
            verify_lock.release()
        phase("CONSISTENCY", "COPY_COMPLETE", snapshot=snapshot, copy=copy_stats)
        with closing(_open_copy(copy_path)) as db:
            copied = facts(db, rowids=snapshot["records"]["sampled_rowids"])
        differences = _differences(snapshot, copied)
        if differences:
            raise Outcome("VERIFICATION_FAILED", "BACKUP_DIFFERS_FROM_SNAPSHOT", differences=differences)
        phase("RESTORE_COPY")
        started = clock()
        backup_sha = _copy_file(copy_path, restore_path)
        restored_sha = _sha256(restore_path)
        restore_copy = {"backup_sha256": backup_sha, "restored_sha256": restored_sha,
                        "seconds": round(clock() - started, 3), "path": str(restore_path)}
        if restored_sha != backup_sha:
            raise Outcome("VERIFICATION_FAILED", "RESTORE_COPY_DIFFERS", restore_copy=restore_copy)
        phase("RESTORE_INTEGRITY", restore_copy=restore_copy)
        check_started = time.time()
        check = _check(restore_path, deadline=deadline, stop=layout.stop, clock=clock)
        if check["result"] != "ok":
            raise Outcome("VERIFICATION_FAILED", "INTEGRITY_CHECK_FAILED", integrity=check)
        receipts.write_receipt(restore_path, elapsed_seconds=check["seconds"], label=DRILL_LABEL,
                               started_at=check_started)
        phase("RESTORE_READER", integrity=check)
        reader = _reader_checks(restore_path, snapshot)
        if _sha256(copy_path) != backup_sha:
            raise Outcome("VERIFICATION_FAILED", "BACKUP_CHANGED_DURING_DRILL")
        shutil.rmtree(restore_path.parent, ignore_errors=True)
        live_after = _live_evidence(source)
        entry = {"attempt_id": attempt.id, "file": f"points/{attempt.id}/{STORE_NAME}", "sha256": backup_sha,
                 "bytes": _file_bytes(copy_path), "source": str(source),
                 "snapshot_opened_at": attempt.body.get("snapshot_opened_at"),
                 "snapshot_max_rowid": snapshot["records"]["max_rowid"],
                 "snapshot_max_rowid_received_ns": snapshot["records"]["max_rowid_received_ns"],
                 "record_count": reader["record_count"], "page_count": snapshot["page_count"],
                 "schema_sha256": snapshot["schema_sha256"], "fixture": limits.fixture}
        phase("PUBLISH", "RESTORE_VERIFIED", restore=reader, live_after=live_after, index_entry=entry,
              live_store_untouched=_untouched(live_before, live_after))
        point = layout.point(attempt.id)
        point.parent.mkdir(parents=True, exist_ok=True)
        os.rename(copy_path.parent, point)
        published = True
        _add_to_index(layout, {**entry, "accepted_at": _iso(clock())})
        attempt.finish("ACCEPTED", None, resources=_resources(cpu, layout.dest, source))
        _write_json(point / "ATTEMPT.json", attempt.body)
        return EXIT_ACCEPTED, attempt.body
    except Outcome as outcome:
        attempt.finish(outcome.state, outcome.reason, detail=outcome.detail,
                       resources=_resources(cpu, layout.dest, source))
        return EXIT_CODES[outcome.state], attempt.body
    except Exception as exc:  # noqa: BLE001 - recorded as FAILED; the live store was only read
        attempt.finish("FAILED", f"{type(exc).__name__}: {exc}"[:300], resources=_resources(cpu, layout.dest, source))
        return EXIT_FAILED, attempt.body
    except BaseException:
        attempt.finish("ABORTED", "INTERRUPTED_BY_SIGNAL")
        raise
    finally:
        shutil.rmtree(layout.work(attempt.id), ignore_errors=True)
        if not published:
            shutil.rmtree(layout.point(attempt.id), ignore_errors=True)
        lock.release()


def _untouched(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """The live store is the same file, never smaller (the collector only appends), with the same receipt."""
    return {"same_file": before["identity"] == after["identity"],
            "not_smaller": after["size_bytes"] >= before["size_bytes"],
            "receipt_unchanged": before["receipt_sha256"] == after["receipt_sha256"]}


def _resources(cpu_started: float, dest: Path, source: Path) -> dict[str, Any]:
    return {"cpu_seconds": round(time.process_time() - cpu_started, 3), "dest_free_bytes": _free(dest),
            "source_free_bytes": _free(source), "available_memory_bytes": receipts.available_memory_bytes()}


# ---------------------------------------------------------------------------------------------- operator commands
def recover_command(dest: Path) -> tuple[int, dict[str, Any]]:
    layout = Layout(Path(dest).absolute())
    lock = BackupLock(layout.lock)
    if not lock.acquire():
        return EXIT_NOT_TAKEN, {"result": "ANOTHER_BACKUP_RUNNING"}
    try:
        return EXIT_ACCEPTED, {"result": "RECOVERED", "settled": recover(layout)}
    finally:
        lock.release()


def list_command(dest: Path, *, recent: int = 10) -> dict[str, Any]:
    layout = Layout(Path(dest).absolute())
    attempts = [_read_json(path) or {} for path in sorted(layout.attempts.glob("*.json"))] \
        if layout.attempts.is_dir() else []
    return {"points": load_index(layout),
            "recent_attempts": [{key: body.get(key) for key in ("attempt_id", "state", "reason", "started_at",
                                                                "duration_seconds")} for body in attempts[-recent:]]}


def verify_command(dest: Path, point_id: str) -> tuple[int, dict[str, Any]]:
    layout = Layout(Path(dest).absolute())
    entry = next((point for point in load_index(layout) if point.get("attempt_id") == point_id), None)
    if entry is None:
        return EXIT_FAILED, {"result": "NOT_IN_INDEX", "point": point_id}
    stored = layout.dest / entry["file"]
    if not stored.is_file():
        return EXIT_FAILED, {"result": "POINT_FILE_MISSING", "point": point_id}
    actual = _sha256(stored)
    ok = actual == entry["sha256"]
    return (EXIT_ACCEPTED if ok else EXIT_FAILED), {"result": "OK" if ok else "SHA256_MISMATCH", "point": point_id,
                                                    "sha256": actual}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("run", "preflight"):
        command = sub.add_parser(name)
        command.add_argument("--source", type=Path, required=True)
        command.add_argument("--dest", type=Path, required=True)
        command.add_argument("--min-free-gib", type=float, default=DEFAULT_MIN_FREE_GIB)
        command.add_argument("--source-min-free-gib", type=float, default=DEFAULT_SOURCE_MIN_FREE_GIB)
        command.add_argument("--max-wal-growth-mib", type=float, default=DEFAULT_MAX_WAL_GROWTH_MIB)
        command.add_argument("--read-mib-s", type=float, default=DEFAULT_READ_MIB_S, help="0 = unpaced")
        command.add_argument("--max-ingress-pending", type=int, default=DEFAULT_MAX_INGRESS_PENDING)
        command.add_argument("--allow-same-volume", action="store_true")
        command.add_argument("--fixture", action="store_true",
                             help=f"isolated rehearsal: a source under {FIXTURE_MAX_BYTES >> 20} MiB skips the "
                                  "protected-hours, process and ingress gates")
        command.add_argument("--scheduled-by", default="operator")
    for name in ("recover", "list"):
        sub.add_parser(name).add_argument("--dest", type=Path, required=True)
    verify_parser = sub.add_parser("verify")
    verify_parser.add_argument("--dest", type=Path, required=True)
    verify_parser.add_argument("--point", required=True)
    args = parser.parse_args(argv)
    # The drill opens its copy through the stream store's reader; a supervised child's environment would make that
    # reader skip its checks.
    os.environ.pop("IMP_PF01_SUPERVISOR_OWNER", None)
    if args.command in ("run", "preflight"):
        limits = Limits(min_free_gib=args.min_free_gib, source_min_free_gib=args.source_min_free_gib,
                        max_wal_growth_mib=args.max_wal_growth_mib, read_mib_s=args.read_mib_s,
                        max_ingress_pending=args.max_ingress_pending, allow_same_volume=args.allow_same_volume,
                        fixture=args.fixture)
        if args.command == "preflight":
            if not args.source.is_file():
                print(json.dumps({"result": "SOURCE_MISSING", "source": str(args.source)}))
                return EXIT_MISSING
            report = preflight(args.source, args.dest, limits, now=time.time())
            print(json.dumps(report, sort_keys=True, default=str), flush=True)
            return EXIT_NOT_TAKEN if report["problems"] else EXIT_ACCEPTED
        code, body = run(args.source, args.dest, limits=limits, scheduled_by=args.scheduled_by)
        print(json.dumps({key: body.get(key) for key in ("attempt_id", "state", "reason", "duration_seconds")},
                         default=str), flush=True)
        return code
    if args.command == "recover":
        code, body = recover_command(args.dest)
    elif args.command == "list":
        code, body = EXIT_ACCEPTED, list_command(args.dest)
    else:
        code, body = verify_command(args.dest, args.point)
    print(json.dumps(body, indent=2, sort_keys=True, default=str), flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
