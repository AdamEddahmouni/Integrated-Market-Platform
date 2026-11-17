"""Archive old market stream rows into their own files and trim them from the live stream store (owner OK 2026-11-06).

  archive_stream_store.py plan    --stream <imp-market-stream.sqlite3> [--keep-days 14]
  archive_stream_store.py run     --stream <...> --archive-dir <dir> [--keep-days 14] [--evidence <file.json>]
  archive_stream_store.py trim    --stream <...> --archive <archive file>   (finish a trim paused at the window end)
  archive_stream_store.py restore --stream <...> --archive <archive file> [--evidence <file.json>]

The stream store shares the owner-approved storage budget with the state store and grew about 0.85 GB a trading day
(2026-11-05), so market capture would stop at the budget about two weeks later. Nothing reads the stream rows at run
time (market_data/stream_store.py). This keeps the newest ``--keep-days`` in the live file and moves older rows into
read-only archive files that are themselves stream stores (same tables, same payload dictionaries), so the existing
codec reads them.

``plan`` only reads. ``run``, each step fail-closed:

1. Preconditions: the stream store exists; the archive directory is on the store's own drive (never C: or another
   drive) with room for the copy; no integrity check is running and none can start meanwhile (the store's verify
   lock is held for the whole run); and, unless ``--any-time``, it is a day the US market is closed, 04:00-20:00
   New York time (outside the keeper's nightly check window).
2. Copy: rows with ``received_ns`` before the cutoff (midnight UTC, ``--keep-days`` ago) are read in rowid order
   and written unchanged, rowids included, into ``<archive>.partial.sqlite3``, with every payload dictionary. A
   SHA-256 is taken over every column of every row as stored. The scan stops after a whole batch has no row old
   enough, so it reads only the old front of the file.
3. Verify: the archive is read back; the digest, row count and rowid range must match, every payload must decode
   with the archive's own dictionaries, and ``PRAGMA integrity_check`` must return ``ok``. Only then is it renamed
   to its final name and listed in ``ARCHIVE-INDEX.json`` with its file SHA-256.
4. Trim: the archived rows are deleted from the live store in short transactions, each row by its rowid AND its
   record_id, and every batch must delete exactly the rows the archive holds for it. The collector keeps writing
   meanwhile: a batch is sized to hold the write lock about ``TARGET_BATCH_SECONDS``. The freed pages are reused
   by new rows, so the file stops growing; it is never shrunk (no VACUUM, no incremental_vacuum), which keeps its
   identity and size, and therefore its integrity receipt, valid. Trimming pauses at 20:00 New York time, before the
   keeper's nightly check; ``trim`` finishes it in a later window.

The store's integrity-check lock is held from step 1 to the end, so no check reads the file while rows move.

``restore`` puts an archive's rows back (same rowids, ``INSERT OR IGNORE``) and checks that every row is present.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
for _entry in (ROOT / "src", ROOT):
    if str(_entry) not in sys.path:
        sys.path.insert(0, str(_entry))

from market_platform_foundation.local_state import integrity_receipt as receipts  # noqa: E402
from market_platform_foundation.local_state.payload_codec import PayloadCodec  # noqa: E402
from market_platform_foundation.market_data.stream_store import STREAM_STORE_NAME, create_stream_store  # noqa: E402

RECORD_COLUMNS = ("record_id", "provider", "symbol", "capability", "event_ns", "provider_ns", "received_ns",
                  "normalized_ns", "persisted_ns", "source_identity", "payload_json")
COLUMNS = ",".join(RECORD_COLUMNS)
DEFAULT_KEEP_DAYS = 14
COPY_BATCH_ROWS = 10_000
BUILD_CACHE_KIB = 2_000_000  # the archive's record_id index takes random inserts; keep it in memory while built
TRIM_CACHE_KIB = 1_000_000
TARGET_BATCH_SECONDS = 0.3  # the collector's writer waits at most 2 s for the write lock
MIN_TRIM_ROWS, MAX_TRIM_ROWS = 100, 5_000
TRIM_PAUSE_SECONDS = 0.2
FREE_SPACE_HEADROOM = 1.25  # free bytes needed per byte of the estimated archive
WINDOW = ((4, 0), (20, 0))  # New York time, on days the US market is closed
INDEX_NAME = "ARCHIVE-INDEX.json"
LABEL = "archive_stream_store"


class ArchiveError(RuntimeError):
    pass


def _ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=30)


def _new_york_now() -> datetime.datetime:
    from zoneinfo import ZoneInfo

    return datetime.datetime.now(ZoneInfo("America/New_York"))


def in_window(now: datetime.datetime | None = None) -> bool:
    """A day the US market is closed (versioned calendar, fail closed), between 04:00 and 20:00 New York time."""
    from market_platform_foundation.nyse_calendar import is_trading_day

    now = now or _new_york_now()
    try:
        trading = is_trading_day(now.date())
    except (LookupError, ValueError):
        return False
    return not trading and WINDOW[0] <= (now.hour, now.minute) < WINDOW[1]


def cutoff_ns(keep_days: int, now: datetime.datetime | None = None) -> int:
    if keep_days < 1:
        raise ArchiveError("KEEP_DAYS_BELOW_ONE")
    now = now or datetime.datetime.now(datetime.timezone.utc)
    day = (now.astimezone(datetime.timezone.utc) - datetime.timedelta(days=keep_days)).date()
    return int(datetime.datetime(day.year, day.month, day.day, tzinfo=datetime.timezone.utc).timestamp()) * 10**9


def _iso(ns: int | None) -> str | None:
    return None if ns is None else datetime.datetime.fromtimestamp(ns / 1e9, datetime.timezone.utc).isoformat()


def _stamp(ns: int) -> str:
    return datetime.datetime.fromtimestamp(ns / 1e9, datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _row_digest(digest: Any, values: tuple) -> None:
    digest.update(json.dumps([v.hex() if isinstance(v, bytes) else v for v in values],
                             separators=(",", ":")).encode("utf-8"))
    digest.update(b"\n")


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(8 * 1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _same_drive(a: Path, b: Path) -> bool:
    return os.path.splitdrive(str(a.resolve()))[0].upper() == os.path.splitdrive(str(b.resolve()))[0].upper()


def _estimate(db: sqlite3.Connection, cutoff: int) -> dict[str, Any]:
    """Rows before the cutoff, by bisecting rowids on received_ns (approximate: rows arrive in time order)."""
    low, high = db.execute("SELECT min(rowid), max(rowid) FROM market_stream_records").fetchone()
    if low is None:
        return {"rows": 0, "boundary_rowid": None, "min_rowid": None, "max_rowid": None}

    def received(rowid: int) -> int | None:
        row = db.execute("SELECT received_ns FROM market_stream_records WHERE rowid>=? ORDER BY rowid LIMIT 1",
                         (rowid,)).fetchone()
        return None if row is None else row[0]

    if received(low) >= cutoff:
        return {"rows": 0, "boundary_rowid": None, "min_rowid": low, "max_rowid": high}
    lo, hi = low, high
    while lo < hi:
        mid = (lo + hi + 1) // 2
        value = received(mid)
        if value is not None and value < cutoff:
            lo = mid
        else:
            hi = mid - 1
    # Rowids are dense until the first trim (rows are never deleted otherwise): no range count, which would read the
    # whole old front of the file.
    return {"rows": lo - low + 1, "boundary_rowid": lo, "min_rowid": low, "max_rowid": high}


def plan(stream: Path, *, keep_days: int = DEFAULT_KEEP_DAYS) -> dict[str, Any]:
    stream = Path(stream)
    cutoff = cutoff_ns(keep_days)
    with closing(_ro(stream)) as db:
        pages, page_size = (db.execute(f"PRAGMA {name}").fetchone()[0] for name in ("page_count", "page_size"))
        free_pages = db.execute("PRAGMA freelist_count").fetchone()[0]
        estimate = _estimate(db, cutoff)
    bytes_per_row = pages * page_size / max(1, estimate["max_rowid"] or 1)
    return {"stream": str(stream), "keep_days": keep_days, "cutoff": _iso(cutoff), "file_bytes": pages * page_size,
            "free_pages": free_pages, "estimated_rows_to_archive": estimate["rows"],
            "estimated_archive_bytes": int(estimate["rows"] * bytes_per_row), "boundary_rowid": estimate["boundary_rowid"],
            "min_rowid": estimate["min_rowid"], "max_rowid": estimate["max_rowid"],
            "free_disk_bytes": shutil.disk_usage(stream.parent).free, "verification_in_progress":
            receipts.verification_in_progress(stream) is not None, "in_window": in_window()}


def _preconditions(stream: Path, archive_dir: Path, *, any_time: bool) -> None:
    if stream.name != STREAM_STORE_NAME or not stream.is_file():
        raise ArchiveError("STREAM_STORE_MISSING")
    if not _same_drive(archive_dir, stream):
        raise ArchiveError("ARCHIVE_DIR_NOT_ON_THE_STORE_DRIVE")
    if archive_dir.resolve() == stream.parent.resolve():
        raise ArchiveError("ARCHIVE_DIR_IS_THE_STATE_DIR")
    if not any_time and not in_window():
        raise ArchiveError("OUTSIDE_WINDOW_MARKET_CLOSED_DAY_04_TO_20_ET")
    if receipts.verification_in_progress(stream) is not None:
        raise ArchiveError("INTEGRITY_CHECK_RUNNING")
    if list(archive_dir.glob("*.partial.sqlite3")) if archive_dir.exists() else []:
        raise ArchiveError("PARTIAL_ARCHIVE_EXISTS_INSPECT_AND_REMOVE")


def build(stream: Path, partial: Path, cutoff: int, *, log=print) -> dict[str, Any]:
    """Steps 2 and 3: the verified partial archive, or ``None`` rows when nothing is old enough."""
    create_stream_store(partial)
    db = sqlite3.connect(partial.resolve().as_uri(), uri=True, isolation_level=None)
    try:
        db.execute("PRAGMA synchronous=OFF")  # disposable until verified; made durable by the FULL checkpoint below
        db.execute("PRAGMA temp_store=MEMORY")  # never SQLite temp files on C:
        db.execute(f"PRAGMA main.cache_size=-{BUILD_CACHE_KIB}")
        db.execute("ATTACH DATABASE ? AS src", (stream.resolve().as_uri() + "?mode=ro",))
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT INTO main.payload_dictionaries SELECT * FROM src.payload_dictionaries")
        db.execute("COMMIT")
        digest, rows, first, last_rowid, low_ns, high_ns = hashlib.sha256(), 0, None, 0, None, None
        insert = f"INSERT INTO main.market_stream_records(rowid,{COLUMNS}) VALUES ({','.join('?' * 12)})"
        started = time.monotonic()
        while True:
            batch = db.execute(f"SELECT rowid,{COLUMNS} FROM src.market_stream_records WHERE rowid>? ORDER BY rowid "
                               "LIMIT ?", (last_rowid, COPY_BATCH_ROWS)).fetchall()
            if not batch:
                break
            last_rowid = batch[-1][0]
            old = [row for row in batch if row[7] < cutoff]
            if not old:
                break  # a whole batch at or after the cutoff: the old front of the file is behind us
            db.execute("BEGIN IMMEDIATE")
            db.executemany(insert, old)
            db.execute("COMMIT")
            for row in old:
                _row_digest(digest, tuple(row))
                low_ns = row[7] if low_ns is None else min(low_ns, row[7])
                high_ns = row[7] if high_ns is None else max(high_ns, row[7])
            first = old[0][0] if first is None else first
            rows += len(old)
            if rows % (COPY_BATCH_ROWS * 50) < len(old):
                log(json.dumps({"event": "COPY_PROGRESS", "rows": rows, "last_rowid": last_rowid,
                                "elapsed_seconds": round(time.monotonic() - started, 1)}), flush=True)
        copy_seconds = round(time.monotonic() - started, 1)
        db.execute("DETACH DATABASE src")
        if not rows:
            return {"rows": 0}
        last = db.execute("SELECT max(rowid) FROM main.market_stream_records").fetchone()[0]

        # Step 3: read back as stored, and decode every payload with the archive's own dictionaries.
        check, count, reader, verify_started, after = hashlib.sha256(), 0, PayloadCodec(db), time.monotonic(), 0
        while True:
            batch = db.execute(f"SELECT rowid,{COLUMNS} FROM main.market_stream_records WHERE rowid>? ORDER BY rowid "
                               "LIMIT ?", (after, COPY_BATCH_ROWS)).fetchall()
            if not batch:
                break
            for row in batch:
                _row_digest(check, tuple(row))
                reader.decode(row[11])  # PayloadCodecError on an unknown dictionary or damaged bytes
            count += len(batch)
            after = batch[-1][0]
        if count != rows or check.hexdigest() != digest.hexdigest():
            raise ArchiveError("ARCHIVE_VERIFY_MISMATCH")
        db.execute(f"PRAGMA main.cache_size=-{BUILD_CACHE_KIB}")
        status = receipts.full_check(db)
        if status != "ok":
            raise ArchiveError(f"ARCHIVE_INTEGRITY:{status}")
        meta = {"kind": "archive", "archived_from": str(stream), "cutoff_ns": str(cutoff), "rows": str(rows),
                "first_rowid": str(first), "last_rowid": str(last), "received_from_ns": str(low_ns),
                "received_to_ns": str(high_ns), "records_sha256": digest.hexdigest(), "tool": LABEL}
        db.executemany("INSERT INTO stream_store_meta VALUES (?,?)", sorted(meta.items()))
        db.execute("PRAGMA synchronous=FULL")
        busy, _, _ = db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        if busy:
            raise ArchiveError("ARCHIVE_CHECKPOINT_BUSY")
    finally:
        db.close()
    return {"rows": rows, "first_rowid": first, "last_rowid": last, "received_from": _iso(low_ns),
            "received_to": _iso(high_ns), "received_from_ns": low_ns, "received_to_ns": high_ns,
            "records_sha256": digest.hexdigest(), "copy_seconds": copy_seconds,
            "verify_seconds": round(time.monotonic() - verify_started, 1)}


def _publish(partial: Path, archive_dir: Path, built: dict[str, Any], cutoff: int) -> dict[str, Any]:
    final = archive_dir / f"market-stream-archive-{_stamp(built['received_from_ns'])}-{_stamp(built['received_to_ns'])}.sqlite3"
    if final.exists():
        raise ArchiveError("ARCHIVE_FILE_EXISTS")
    wal = Path(str(partial) + "-wal")
    if wal.exists() and wal.stat().st_size:
        raise ArchiveError("ARCHIVE_WAL_NOT_EMPTY")
    for suffix in ("-wal", "-shm"):
        Path(str(partial) + suffix).unlink(missing_ok=True)
    os.replace(partial, final)
    entry = {"file": final.name, "sha256": _file_sha256(final), "bytes": final.stat().st_size,
             "cutoff": _iso(cutoff), **{k: built[k] for k in ("rows", "first_rowid", "last_rowid", "received_from",
                                                              "received_to", "records_sha256")},
             "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "trimmed": False}
    _update_index(archive_dir, entry)
    return {**entry, "path": str(final)}


def _update_index(archive_dir: Path, entry: dict[str, Any]) -> None:
    index_path = archive_dir / INDEX_NAME
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else {"archives": []}
    index["archives"] = [a for a in index["archives"] if a["file"] != entry["file"]] + [entry]
    temp = index_path.with_suffix(".json.new")
    temp.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, index_path)


def trim(stream: Path, archive: Path, *, log=print, pause: float = TRIM_PAUSE_SECONDS,
         until: float | None = None) -> dict[str, Any]:
    """Step 4: delete exactly the archive's rows from the live store, in short transactions beside the writer.

    A row is deleted only where both its rowid and its record_id match the archive's; after each batch none of the
    batch's rowids may remain. Rows already gone (a resumed trim) are skipped. Stops early at ``until`` (epoch)."""
    live = sqlite3.connect(str(stream), timeout=10, isolation_level=None)
    try:
        live.execute("PRAGMA busy_timeout=10000")
        live.execute("PRAGMA temp_store=MEMORY")
        live.execute(f"PRAGMA cache_size=-{TRIM_CACHE_KIB}")
        if str(live.execute("PRAGMA journal_mode").fetchone()[0]).lower() != "wal":
            raise ArchiveError("STREAM_STORE_NOT_WAL")
        size_before, identity = stream.stat().st_size, (stream.stat().st_dev, stream.stat().st_ino)
        deleted, batches, after, size, started, stopped = 0, 0, 0, 1_000, time.monotonic(), False
        with closing(_ro(archive)) as source:
            while True:
                if until is not None and time.time() >= until:
                    stopped = True
                    break
                keys = source.execute("SELECT rowid, record_id FROM market_stream_records WHERE rowid>? ORDER BY rowid "
                                      "LIMIT ?", (after, size)).fetchall()
                if not keys:
                    break
                began = time.monotonic()
                live.execute("BEGIN IMMEDIATE")
                try:
                    before = live.total_changes
                    live.executemany("DELETE FROM market_stream_records WHERE rowid=? AND record_id=?", keys)
                    removed = live.total_changes - before
                    left = live.execute("SELECT COUNT(*) FROM market_stream_records WHERE rowid IN ({})".format(
                        ",".join("?" * len(keys))), [k[0] for k in keys]).fetchone()[0]
                    if left:  # a live row under an archived rowid with another record_id: never delete it
                        raise ArchiveError(f"TRIM_ROW_MISMATCH:{keys[0][0]}-{keys[-1][0]}")
                    live.execute("COMMIT")
                except BaseException:
                    live.execute("ROLLBACK")
                    raise
                held = time.monotonic() - began
                deleted += removed
                batches += 1
                after = keys[-1][0]
                size = max(MIN_TRIM_ROWS, min(MAX_TRIM_ROWS, int(size * TARGET_BATCH_SECONDS / max(held, 0.01))))
                if batches % 100 == 0:
                    log(json.dumps({"event": "TRIM_PROGRESS", "deleted": deleted, "last_rowid": after,
                                    "batch_rows": size, "elapsed_seconds": round(time.monotonic() - started, 1)}),
                        flush=True)
                time.sleep(pause)
        free_pages = live.execute("PRAGMA freelist_count").fetchone()[0]
    finally:
        live.close()
    if (stream.stat().st_dev, stream.stat().st_ino) != identity or stream.stat().st_size < size_before:
        raise ArchiveError("STREAM_STORE_IDENTITY_OR_SIZE_CHANGED")
    return {"deleted": deleted, "batches": batches, "seconds": round(time.monotonic() - started, 1),
            "free_pages_after": free_pages, "file_bytes": stream.stat().st_size, "stopped_at_window_end": stopped,
            "last_rowid": after}


def _archive_rows(archive: Path) -> int:
    with closing(_ro(archive)) as db:
        meta = dict(db.execute("SELECT key, value FROM stream_store_meta"))
        if meta.get("kind") != "archive":
            raise ArchiveError("NOT_AN_ARCHIVE")
        rows = db.execute("SELECT COUNT(*) FROM market_stream_records").fetchone()[0]
    if rows != int(meta["rows"]):
        raise ArchiveError("ARCHIVE_ROW_COUNT_CHANGED")
    return rows


def run(stream: Path, archive_dir: Path, *, keep_days: int = DEFAULT_KEEP_DAYS, evidence: Path | None = None,
        any_time: bool = False, log=print, pause: float = TRIM_PAUSE_SECONDS) -> dict[str, Any]:
    stream, archive_dir = Path(stream).resolve(), Path(archive_dir).resolve()
    cutoff = cutoff_ns(keep_days)
    result: dict[str, Any] = {"started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                              "stream": str(stream), "archive_dir": str(archive_dir), "keep_days": keep_days,
                              "cutoff": _iso(cutoff), "file_bytes_before": stream.stat().st_size}

    def save(stage: str) -> None:
        result["stage"] = stage
        if evidence is not None:
            evidence.parent.mkdir(parents=True, exist_ok=True)
            evidence.write_text(json.dumps(result, indent=2, default=str) + "\n", encoding="utf-8")
        log(json.dumps({"event": "STAGE", "stage": stage}), flush=True)

    try:
        _preconditions(stream, archive_dir, any_time=any_time)
        lock = _verify_lock(stream)
        try:
            with closing(_ro(stream)) as db:
                estimate = _estimate(db, cutoff)
                bytes_per_row = stream.stat().st_size / max(1, estimate["max_rowid"] or 1)
            need = int(estimate["rows"] * bytes_per_row * FREE_SPACE_HEADROOM)
            archive_dir.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(archive_dir).free < need:
                raise ArchiveError(f"NOT_ENOUGH_FREE_SPACE:{shutil.disk_usage(archive_dir).free}<{need}")
            result["estimate"] = {**estimate, "needed_free_bytes": need}
            save("PRECONDITIONS_OK")
            partial = archive_dir / f"market-stream-archive-{_stamp(cutoff)}.partial.sqlite3"
            built = build(stream, partial, cutoff, log=log)
            if not built["rows"]:
                for suffix in ("", "-wal", "-shm"):
                    Path(str(partial) + suffix).unlink(missing_ok=True)
                save("NOTHING_TO_ARCHIVE")
                return result
            result["archive"] = _publish(partial, archive_dir, built, cutoff)
            save("ARCHIVE_VERIFIED")
            archive = Path(result["archive"]["path"])
            result["trim"] = trim(stream, archive, log=log, pause=pause, until=None if any_time else _window_end())
            if result["trim"]["stopped_at_window_end"]:
                save("TRIM_PAUSED_RESUME_WITH_TRIM_MODE")
                return result
            if result["trim"]["deleted"] != built["rows"]:
                raise ArchiveError(f"TRIM_COUNT_MISMATCH:{result['trim']['deleted']}!={built['rows']}")
            _mark_trimmed(archive_dir, archive)
        finally:
            lock.release()
        result["finished_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        save("COMPLETE")
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}:{exc}"
        save("FAILED")
        raise
    return result


def _verify_lock(stream: Path) -> receipts.VerifyLock:
    """The store's integrity-check lock, held so no check starts while rows move. Refuses rather than waits.
    A nightly check that starts meanwhile waits for it (receipts.VERIFY_WAIT_CAP_SECONDS)."""
    lock = receipts.VerifyLock(stream)
    if not lock.acquire(blocking=False):
        raise ArchiveError("INTEGRITY_CHECK_LOCK_HELD")
    return lock


def _window_end() -> float:
    """Epoch seconds of 20:00 New York time today: trimming pauses there, before the keeper's nightly check."""
    now = _new_york_now()
    end = now.replace(hour=WINDOW[1][0], minute=WINDOW[1][1], second=0, microsecond=0)
    return end.timestamp()


def _mark_trimmed(archive_dir: Path, archive: Path) -> None:
    index = json.loads((archive_dir / INDEX_NAME).read_text(encoding="utf-8"))
    entry = next(a for a in index["archives"] if a["file"] == archive.name)
    _update_index(archive_dir, {**entry, "trimmed": True,
                                "trimmed_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()})


def resume_trim(stream: Path, archive: Path, *, any_time: bool = False, evidence: Path | None = None,
                log=print, pause: float = TRIM_PAUSE_SECONDS) -> dict[str, Any]:
    """Finish trimming a published archive whose run paused at the window end (rows already gone are skipped)."""
    stream, archive = Path(stream).resolve(), Path(archive).resolve()
    _preconditions(stream, archive.parent, any_time=any_time)
    rows = _archive_rows(archive)
    lock = _verify_lock(stream)
    try:
        result = {"archive": str(archive), "rows": rows,
                  "trim": trim(stream, archive, log=log, pause=pause, until=None if any_time else _window_end())}
        if not result["trim"]["stopped_at_window_end"]:
            _mark_trimmed(archive.parent, archive)
    finally:
        lock.release()
    if evidence is not None:
        evidence.parent.mkdir(parents=True, exist_ok=True)
        evidence.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    log(json.dumps({"event": "TRIM_RESUMED", **result}), flush=True)
    return result


def restore(stream: Path, archive: Path, *, evidence: Path | None = None, log=print) -> dict[str, Any]:
    """Put an archive's rows back into the live store (same rowids) and prove every one is there."""
    stream, archive = Path(stream).resolve(), Path(archive).resolve()
    rows = _archive_rows(archive)
    # uri=True lets the ATTACH below open the archive read-only.
    live = sqlite3.connect(stream.as_uri(), uri=True, timeout=10, isolation_level=None)
    inserted, after = 0, 0
    try:
        live.execute("PRAGMA busy_timeout=10000")
        live.execute("PRAGMA temp_store=MEMORY")
        with closing(_ro(archive)) as source:
            while True:
                batch = source.execute(f"SELECT rowid,{COLUMNS} FROM market_stream_records WHERE rowid>? ORDER BY rowid "
                                       "LIMIT ?", (after, MAX_TRIM_ROWS)).fetchall()
                if not batch:
                    break
                live.execute("BEGIN IMMEDIATE")
                before = live.total_changes
                live.executemany(f"INSERT OR IGNORE INTO market_stream_records(rowid,{COLUMNS}) "
                                 f"VALUES ({','.join('?' * 12)})", batch)
                inserted += live.total_changes - before
                live.execute("COMMIT")
                after = batch[-1][0]
            live.execute("ATTACH DATABASE ? AS arc", (archive.as_uri() + "?mode=ro",))
            present = live.execute("SELECT COUNT(*) FROM arc.market_stream_records a JOIN main.market_stream_records m "
                                   "ON m.rowid=a.rowid AND m.record_id=a.record_id").fetchone()[0]
            live.execute("DETACH DATABASE arc")
    finally:
        live.close()
    if present != rows:
        raise ArchiveError(f"RESTORE_INCOMPLETE:{present}!={rows}")
    result = {"archive": str(archive), "rows": rows, "inserted": inserted, "present": present,
              "finished_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    if evidence is not None:
        evidence.parent.mkdir(parents=True, exist_ok=True)
        evidence.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    log(json.dumps({"event": "RESTORED", **result}), flush=True)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("mode", choices=("plan", "run", "trim", "restore"))
    parser.add_argument("--stream", type=Path, required=True)
    parser.add_argument("--archive-dir", type=Path)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--keep-days", type=int, default=DEFAULT_KEEP_DAYS)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--any-time", action="store_true", help="skip the closed-market-day window (tests only)")
    args = parser.parse_args(argv)
    try:
        if args.mode == "plan":
            print(json.dumps(plan(args.stream, keep_days=args.keep_days), indent=2, default=str))
        elif args.mode == "run":
            if args.archive_dir is None:
                parser.error("run needs --archive-dir")
            result = run(args.stream, args.archive_dir, keep_days=args.keep_days, evidence=args.evidence,
                         any_time=args.any_time)
            print(json.dumps({"result": result["stage"], "archive": result.get("archive"), "trim": result.get("trim")},
                             default=str), flush=True)
        elif args.archive is None:
            parser.error(f"{args.mode} needs --archive")
        elif args.mode == "trim":
            resume_trim(args.stream, args.archive, any_time=args.any_time, evidence=args.evidence)
        else:
            restore(args.stream, args.archive, evidence=args.evidence)
    except ArchiveError as exc:
        print(json.dumps({"result": "FAILED", "error": str(exc)}), flush=True)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
