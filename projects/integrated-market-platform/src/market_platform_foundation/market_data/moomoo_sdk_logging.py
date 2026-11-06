"""Keep the moomoo Python library's own log file to warnings and errors.

The vendor library logs at DEBUG by default, one line for every push packet, to
``%APPDATA%\\com.moomoo.OpenD\\Log\\py_<start date>.log`` on C:. Its rotation keeps 20 files per process start, so files
from earlier starts are never removed: 1.3-2.0 GB a trading day, 10.4 GB by 2026-11-05 (the API wrote nearly all of
it). IMP records what it needs in its own stores and logs; the vendor file keeps only what the vendor flags as a
problem.
"""
from __future__ import annotations

import logging
from typing import Any

SDK_FILE_LOG_LEVEL = logging.WARNING


def quiet_sdk_file_log(sdk: Any) -> bool:
    """Lower the vendor file log of an imported ``moomoo`` module. Never raises: logging must not stop market data."""
    logger = getattr(getattr(getattr(sdk, "common", None), "ft_logger", None), "logger", None)
    if logger is None or not hasattr(logger, "file_level"):
        return False
    try:
        if logger.file_level != SDK_FILE_LOG_LEVEL:
            logger.file_level = SDK_FILE_LOG_LEVEL  # the vendor setter updates the logger and its file handler
    except Exception:  # noqa: BLE001 - vendor internals changed: keep running with the vendor default
        return False
    return True
