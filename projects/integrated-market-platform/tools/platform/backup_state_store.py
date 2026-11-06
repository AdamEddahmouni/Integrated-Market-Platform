"""Copy the state store (the Paper trading record) to another drive as verified, compressed, rotated backups.

  backup_state_store.py run    --state <imp-state.sqlite3> --dest <dir> [--keep 3] [--min-free-gib 4] [--evidence <f>]
  backup_state_store.py verify --backup <imp-state-....sqlite3.gz>
  backup_state_store.py list   --dest <dir>

The state store holds every Paper order, fill, position event, AI decision, automation policy and equity snapshot.
Until 2026-11-06 it existed only on the D: hard disk, with no copy anywhere else. The stream store (market capture) is
not copied: it is large and can be re-collected.

``run``, each step fail-closed:

1. Preconditions: the destination is on another drive than the store; no integrity check is running and none can
   start meanwhile (the store's verify lock is held while the snapshot is read); the destination keeps at least
   ``--min-free-gib`` free even if the copy were not compressed at all.
2. Snapshot: one SQLite online backup of the whole store into memory, in a single step, so the copy is one consistent
   read transaction (in WAL mode the API and collector keep writing meanwhile). The lock is released right after.
3. Check: ``PRAGMA quick_check`` on the copy, and the row count of every table.
4. Write: the copy is gzip-compressed to ``<name>.partial``, flushed to disk, then read back: it must decompress to the
   same bytes (SHA-256), open, pass ``quick_check`` and hold the same row counts. Only then is it renamed and listed
   in ``BACKUP-INDEX.json`` with its file SHA-256.
5. Rotate: backups this tool listed beyond the newest ``--keep`` are removed. Nothing else in the folder is touched.

Restore: stop IMP through the keeper, decompress the file to ``imp-state.sqlite3`` in the state directory (keep the
damaged file aside, remove its -wal and -shm), start IMP through the keeper. The store is then verified on open.
"""
from __future__ import annotations

import argparse
import datetime
import gzip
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

DEFAULT_KEEP = 3
DEFAULT_MIN_FREE_GIB = 4.0
GZIP_LEVEL = 6
CHUNK_BYTES = 8 * 1024 * 1024
INDEX_NAME = "BACKUP-INDEX.json"
PREFIX = "imp-state-"
SUFFIX = ".sqlite3.gz"


class BackupError(RuntimeError):
    pass


def _ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=30)


def _same_drive(a: Path, b: Path) -> bool:
    return os.path.splitdrive(str(a.resolve()))[0].upper() == os.path.splitdrive(str(b.resolve()))[0].upper()


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def _counts(db: sqlite3.Connection) -> dict[str, int]:
    names = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    return {name: db.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0] for name in sorted(names)}


def _check(db: sqlite3.Connection) -> None:
    result = db.execute("PRAGMA quick_check").fetchone()[0]
    if result != "ok":
        raise BackupError("COPY_QUICK_CHECK_FAILED " + str(result))


def _load_index(dest: Path) -> list[dict[str, Any]]:
    path = dest / INDEX_NAME
    return json.loads(path.read_text(encoding="utf-8"))["backups"] if path.exists() else []


def _save_index(dest: Path, backups: list[dict[str, Any]]) -> None:
    path = dest / INDEX_NAME
    temp = path.with_suffix(".json.new")
    temp.write_text(json.dumps({"backups": backups}, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def _preconditions(state: Path, dest: Path, min_free_gib: float) -> None:
    if not state.is_file():
        raise BackupError("STATE_STORE_MISSING " + str(state))
    if _same_drive(state, dest):
        raise BackupError("DEST_ON_THE_STORE_DRIVE")
    if receipts.verification_in_progress(state) is not None:
        raise BackupError("INTEGRITY_CHECK_RUNNING")
    dest.mkdir(parents=True, exist_ok=True)
    worst = state.stat().st_size + sum(p.stat().st_size for p in (state.with_name(state.name + "-wal"),) if p.exists())
    free = shutil.disk_usage(dest).free
    if free - worst < min_free_gib * 1024**3:
        raise BackupError(f"DEST_LOW_SPACE free={free} needed={worst} floor_gib={min_free_gib}")


def _snapshot(state: Path) -> sqlite3.Connection:
    lock = receipts.VerifyLock(state)
    if not lock.acquire(blocking=False):
        raise BackupError("INTEGRITY_CHECK_LOCK_HELD")
    try:
        if receipts.verification_in_progress(state) is not None:
            raise BackupError("INTEGRITY_CHECK_RUNNING")
        copy = sqlite3.connect(":memory:")
        with closing(_ro(state)) as source:
            source.backup(copy)  # pages=-1: the whole file in one step, one read transaction
        return copy
    finally:
        lock.release()


def _write(data: bytes, partial: Path) -> None:
    view = memoryview(data)
    with open(partial, "wb") as raw:
        with gzip.GzipFile(filename="imp-state.sqlite3", mode="wb", fileobj=raw, compresslevel=GZIP_LEVEL, mtime=0) as gz:
            for start in range(0, len(view), CHUNK_BYTES):
                gz.write(view[start:start + CHUNK_BYTES])
        raw.flush()
        os.fsync(raw.fileno())


def _read_back(path: Path) -> tuple[str, dict[str, int]]:
    with gzip.open(path, "rb") as gz:
        data = gz.read()
    digest = hashlib.sha256(data).hexdigest()
    image = bytearray(data)
    del data
    if image[18:20] == b"\x02\x02":
        # The file keeps the store's WAL flag (a restored file opens in WAL mode as before); an in-memory database
        # cannot open a WAL image, so only this checking copy is marked as a rollback-journal database.
        image[18:20] = b"\x01\x01"
    copy = sqlite3.connect(":memory:")
    try:
        copy.deserialize(bytes(image))
        del image
        _check(copy)
        return digest, _counts(copy)
    finally:
        copy.close()


def run(state: Path, dest: Path, *, keep: int = DEFAULT_KEEP, min_free_gib: float = DEFAULT_MIN_FREE_GIB,
        evidence: Path | None = None, log=print) -> dict[str, Any]:
    if keep < 1:
        raise BackupError("KEEP_BELOW_ONE")
    started = time.time()
    _preconditions(state, dest, min_free_gib)
    copy = _snapshot(state)
    snapshot_seconds = round(time.time() - started, 2)
    try:
        _check(copy)
        counts = _counts(copy)
        data = copy.serialize()
    finally:
        copy.close()
    db_sha = hashlib.sha256(data).hexdigest()
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    final = dest / f"{PREFIX}{stamp}{SUFFIX}"
    partial = final.with_name(final.name + ".partial")
    _write(data, partial)
    del data
    read_sha, read_counts = _read_back(partial)
    if (read_sha, read_counts) != (db_sha, counts):
        partial.unlink()
        raise BackupError("READ_BACK_MISMATCH")
    partial.replace(final)
    entry = {"file": final.name, "taken_utc": stamp, "sha256": _file_sha256(final), "db_sha256": db_sha,
             "bytes": final.stat().st_size, "source": str(state.resolve()), "counts": counts}
    backups = [*_load_index(dest), entry]
    removed = []
    while len(backups) > keep:
        old = backups.pop(0)
        (dest / old["file"]).unlink(missing_ok=True)
        removed.append(old["file"])
    _save_index(dest, backups)
    result = {"stage": "COMPLETE", "backup": entry, "removed": removed, "kept": len(backups),
              "snapshot_seconds": snapshot_seconds, "seconds": round(time.time() - started, 2),
              "dest_free_bytes": shutil.disk_usage(dest).free}
    if evidence is not None:
        evidence.parent.mkdir(parents=True, exist_ok=True)
        evidence.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    log(json.dumps({k: result[k] for k in ("stage", "removed", "kept", "seconds")} | {"file": final.name,
                   "bytes": entry["bytes"], "paper_events": counts.get("paper_events")}))
    return result


def verify(backup: Path) -> dict[str, Any]:
    entries = {e["file"]: e for e in _load_index(backup.parent)}
    entry = entries.get(backup.name)
    if entry is None:
        raise BackupError("NOT_IN_INDEX " + backup.name)
    if _file_sha256(backup) != entry["sha256"]:
        raise BackupError("FILE_SHA256_MISMATCH")
    db_sha, counts = _read_back(backup)
    if (db_sha, counts) != (entry["db_sha256"], entry["counts"]):
        raise BackupError("CONTENT_MISMATCH")
    return {"file": backup.name, "status": "OK", "paper_events": counts.get("paper_events")}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run_p = sub.add_parser("run")
    run_p.add_argument("--state", type=Path, required=True)
    run_p.add_argument("--dest", type=Path, required=True)
    run_p.add_argument("--keep", type=int, default=DEFAULT_KEEP)
    run_p.add_argument("--min-free-gib", type=float, default=DEFAULT_MIN_FREE_GIB)
    run_p.add_argument("--evidence", type=Path)
    verify_p = sub.add_parser("verify")
    verify_p.add_argument("--backup", type=Path, required=True)
    list_p = sub.add_parser("list")
    list_p.add_argument("--dest", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            run(args.state, args.dest, keep=args.keep, min_free_gib=args.min_free_gib, evidence=args.evidence)
        elif args.command == "verify":
            print(json.dumps(verify(args.backup)))
        else:
            print(json.dumps([{k: e[k] for k in ("file", "taken_utc", "bytes")} for e in _load_index(args.dest)], indent=2))
    except BackupError as exc:
        print(json.dumps({"stage": "REFUSED", "reason": str(exc)}))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
