"""Isolated segmented SQLite prototype for market-stream storage.

Manifest schema: ``imp-stream-segment-manifest/1.0.0``.

This package is not wired to the live writer. It does not open, copy, or
modify ``imp-market-stream.sqlite3`` or ``imp-state.sqlite3``.
"""

from __future__ import annotations

from .catalog import SegmentCatalog
from .errors import SegmentStorageError, StorageCeilingExceeded

__all__ = [
    'SegmentCatalog',
    'SegmentStorageError',
    'StorageCeilingExceeded',
]
