"""Connection-lifetime OS ownership of each writable Paper account.

SQLite serializes commits, but cannot make a second process's in-memory account
projection current. Ownership therefore lasts across financial transactions and
ends only with connection close or process death. Plain readers own no fence.
"""
from __future__ import annotations

import errno
import hashlib
import os
import threading
from pathlib import Path
from typing import Any


class PaperWriterFences:
    def __init__(self, store: Path) -> None:
        self.store = store.resolve()
        stat = self.store.stat()
        self.identity = stat.st_dev, stat.st_ino
        self.pid = os.getpid()
        self._guard = threading.RLock()
        self._handles: dict[str, tuple[Any, Path, tuple[int, int]]] = {}
        self._closed = False

    def claim(self, account: str) -> None:
        with self._guard:
            if self._closed or os.getpid() != self.pid:
                raise ValueError("PAPER_WRITER_OWNERSHIP_LOST:" + account)
            if not isinstance(account, str) or not account.strip():
                raise ValueError("PAPER_WRITER_ACCOUNT_REQUIRED")
            stat = self.store.stat()
            if (stat.st_dev, stat.st_ino) != self.identity or stat.st_nlink != 1:
                raise ValueError("PAPER_WRITER_STORE_IDENTITY_CHANGED:" + account)
            if account in self._handles:
                handle, path, identity = self._handles[account]
                try:
                    opened, current = os.fstat(handle.fileno()), path.stat()
                except (OSError, ValueError) as exc:
                    raise ValueError("PAPER_WRITER_OWNERSHIP_LOST:" + account) from exc
                if (opened.st_dev, opened.st_ino) != identity or (current.st_dev, current.st_ino) != identity:
                    raise ValueError("PAPER_WRITER_LOCK_IDENTITY_CHANGED:" + account)
                return
            digest = hashlib.sha256(account.encode("utf-8")).hexdigest()
            path = self.store.with_name(self.store.name + ".paper-" + digest + ".lock")
            handle = open(path, "a+b")  # noqa: SIM115 - OS lock retained until connection close
            try:
                if os.name == "nt":
                    import msvcrt

                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                opened, current = os.fstat(handle.fileno()), path.stat()
                identity = opened.st_dev, opened.st_ino
                if (current.st_dev, current.st_ino) != identity:
                    raise ValueError("PAPER_WRITER_LOCK_IDENTITY_CHANGED:" + account)
            except BaseException as exc:
                handle.close()
                if isinstance(exc, OSError) and exc.errno in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                    raise ValueError("PAPER_WRITER_BUSY:" + account + ":" + str(self.store)) from exc
                raise
            self._handles[account] = handle, path, identity

    def close(self) -> None:
        with self._guard:
            self._closed = True
            for handle, _, _ in self._handles.values():
                handle.close()  # kernel releases ownership even on abnormal process termination
            self._handles.clear()
