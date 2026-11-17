"""Errors for the isolated segmented stream prototype."""

from __future__ import annotations


class SegmentStorageError(Exception):
    """A segment catalog operation failed closed.

    ``code`` is a stable token. History is left in place.
    """

    def __init__(self, code: str, detail: str = '') -> None:
        self.code = code
        super().__init__(code if not detail else f'{code}: {detail}')


class StorageCeilingExceeded(SegmentStorageError):
    """A write or rotation would pass the caller-supplied byte ceiling."""

    def __init__(self, detail: str = '') -> None:
        super().__init__('STORAGE_BOUND_EXCEEDED', detail)
