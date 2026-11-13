"""Deterministic process and scratch-directory handling for the acceptance tests.

These modules start detached supervisors and pollers that write into a temporary state directory. Two properties of
the machine, not of the behaviour under test, made the same runs intermittent:

* a fresh interpreter importing off a busy disk can need longer than a fixed few seconds before it writes its first
  marker, so the wait is bounded but load-tolerant and ends early if the process is gone;
* a terminated process releases its file handles a moment after its process object signals, so a directory removed
  immediately after a kill can fail with WinError 32 on a half-written `.campaign-supervision.<rand>.tmp`.

The waits below are bounded, and the removal retries only a sharing violation, for a directory whose holders are
processes the caller already killed and reaped.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

MARKER_TIMEOUT_SECONDS = 60.0
REMOVAL_TIMEOUT_SECONDS = 5.0


def wait_for_file(path: Path, *, timeout: float = MARKER_TIMEOUT_SECONDS,
                  alive: Callable[[], bool] | None = None) -> bool:
    """Wait for a child's marker without assuming how fast a cold interpreter starts on this disk."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.is_file():
            return True
        if alive is not None and not alive():
            return path.is_file()
        time.sleep(0.05)
    return path.is_file()


def cli_startup_seconds(supervisor: Path, root: Path, attempts: int = 2) -> float:
    """Cost of the supervisor CLI reaching its own logic, so a latency bound describes the wake, not the spawn.

    The shutdown and in-flight checks time a command that runs in a fresh process and imports the application. On a
    loaded disk that import alone can exceed the two-second bound the test asserts, which says nothing about how
    fast a running poller notices the request. Subtracting the measured command start keeps the same behavioural
    bound.
    """
    best: float | None = None
    for _ in range(attempts):
        started = time.perf_counter()
        subprocess.run([sys.executable, str(supervisor), "--help"], cwd=str(root),
                       check=False, capture_output=True)
        elapsed = time.perf_counter() - started
        best = elapsed if best is None else min(best, elapsed)
    return best or 0.0


def join(process: subprocess.Popen, timeout: float = 10.0) -> None:
    """Terminate and reap a child so its handles are released before the state directory is removed."""
    if process.poll() is None:
        try:
            process.kill()
        except OSError:
            pass
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        pass


def remove_tree(directory: Path, *, timeout: float = REMOVAL_TIMEOUT_SECONDS) -> None:
    """Remove a scratch directory whose only holders are processes the caller already killed and reaped."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            shutil.rmtree(directory)
            return
        except FileNotFoundError:
            return
        except PermissionError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.05)
