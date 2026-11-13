"""One writable market-stream segment plus sealed historical segments.

The catalog is a prototype. It accepts a caller-supplied byte ceiling and
refuses a write or a rotation that would pass that ceiling. It does not
delete a sealed segment to make room, and it does not change the platform
storage ceiling.

A rotation records ``pending_verify`` before it creates the next file and
only then marks the previous file ``sealed``. Re-opening a catalog never
promotes ``pending_verify`` to ``sealed``. ``record_id`` is stored as given.
Provider ``stream_id`` values are stored as given.
"""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .errors import SegmentStorageError, StorageCeilingExceeded
from .layout import (
    CHECKPOINT_UPSERT_SQL,
    INSERT_RECORD_SQL,
    MANIFEST_NAME,
    MANIFEST_SCHEMA,
    NEW_SEGMENT_BUDGET_BYTES,
    PRODUCTION_FILE_NAMES,
    RECORD_COLUMNS,
    SEGMENT_DDL,
    STREAM_STORE_VERSION,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _ceiling(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise SegmentStorageError('CAPACITY_INVALID_CONFIGURED_CEILING')
    return value


def _required_int(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise SegmentStorageError('RECORD_FIELD_INVALID', field)
    return value


def _optional_int(value: object, field: str) -> int | None:
    if value is None:
        return None
    return _required_int(value, field)


def _required_text(value: object, field: str) -> str:
    if not isinstance(value, str) or value == '':
        raise SegmentStorageError('RECORD_FIELD_INVALID', field)
    return value


def _optional_text(value: object, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise SegmentStorageError('RECORD_FIELD_INVALID', field)
    return value


def _payload(value: object) -> str | bytes:
    if isinstance(value, str):
        return value
    if isinstance(value, memoryview):
        return value.tobytes()
    if isinstance(value, bytearray):
        return bytes(value)
    if isinstance(value, bytes):
        return value
    raise SegmentStorageError('RECORD_FIELD_INVALID', 'payload_json')


def _identity(path: Path) -> dict:
    stat = path.stat()
    return {
        'st_dev': int(stat.st_dev),
        'st_ino': int(stat.st_ino),
        'size_bytes': int(stat.st_size),
    }


def _refuse_production_tree(root: Path) -> None:
    """Stat the catalog root only. Do not open a database."""
    if root.name.lower() in PRODUCTION_FILE_NAMES:
        raise SegmentStorageError('PRODUCTION_STORE_REFUSED', root.name)
    for name in ('imp-market-stream.sqlite3', 'imp-state.sqlite3'):
        if (root / name).exists():
            raise SegmentStorageError('PRODUCTION_STORE_REFUSED', name)


def _prepare_root(root: Path) -> Path:
    resolved = Path(root).resolve()
    if not resolved.is_dir():
        raise SegmentStorageError('CATALOG_ROOT_INVALID')
    _refuse_production_tree(resolved)
    return resolved


def _overlaps(segment: dict, start_ns: int, end_ns: int) -> bool:
    # The open file is still receiving rows, so it stays in every range.
    if segment['state'] == 'open':
        return True
    low = segment.get('received_ns_min')
    high = segment.get('received_ns_max')
    if low is None or high is None:
        return True
    return low <= end_ns and high >= start_ns


def _public(segment: dict) -> dict:
    return json.loads(json.dumps(segment))


class SegmentCatalog:
    """Manifest plus the SQLite files it names, all under ``root``."""

    def __init__(self, root: Path, ceiling_bytes: int, segments: list[dict]) -> None:
        self.root = root
        self.ceiling_bytes = ceiling_bytes
        self._segments = segments
        self._writable_id: str | None = None
        self._writable_conn: sqlite3.Connection | None = None
        self.last_routed_segment_ids: list[str] = []

    def __enter__(self) -> SegmentCatalog:
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()

    @classmethod
    def create(cls, root: Path | str, *, ceiling_bytes: int) -> SegmentCatalog:
        """Create a catalog and its first open writable segment."""
        root_path = Path(root)
        root_path.mkdir(parents=True, exist_ok=True)
        prepared = _prepare_root(root_path)
        if (prepared / MANIFEST_NAME).exists():
            raise SegmentStorageError('CATALOG_EXISTS')
        catalog = cls(prepared, _ceiling(ceiling_bytes), [])
        catalog._create_writable()
        return catalog

    @classmethod
    def open(cls, root: Path | str, *, ceiling_bytes: int) -> SegmentCatalog:
        """Load a catalog without promoting ``pending_verify`` to ``sealed``."""
        prepared = _prepare_root(Path(root))
        manifest_path = prepared / MANIFEST_NAME
        if not manifest_path.is_file():
            raise SegmentStorageError('CATALOG_MISSING')
        payload = json.loads(manifest_path.read_text(encoding='utf-8'))
        if not isinstance(payload, dict) or payload.get('manifest_schema') != MANIFEST_SCHEMA:
            raise SegmentStorageError('SEGMENT_MANIFEST_SCHEMA_UNKNOWN')
        raw_segments = payload.get('segments')
        if not isinstance(raw_segments, list):
            raise SegmentStorageError('SEGMENT_MANIFEST_INVALID', 'segments')
        catalog = cls(prepared, _ceiling(ceiling_bytes), [])
        catalog._segments = [catalog._validate_segment(item) for item in raw_segments]
        identities = [segment['segment_id'] for segment in catalog._segments]
        if len(identities) != len(set(identities)):
            raise SegmentStorageError('SEGMENT_MANIFEST_INVALID', 'duplicate segment_id')
        open_segments = [segment for segment in catalog._segments if segment['state'] == 'open']
        if len(open_segments) > 1:
            raise SegmentStorageError('SEGMENT_MANIFEST_INVALID', 'more than one writable')
        if open_segments:
            catalog._writable_id = open_segments[0]['segment_id']
            catalog._writable_conn = catalog._connect_rw(Path(open_segments[0]['path']))
        return catalog

    def close(self) -> None:
        connection = self._writable_conn
        self._writable_conn = None
        if connection is not None:
            connection.close()

    def segments(self) -> list[dict]:
        return [_public(segment) for segment in self._segments]

    def writable_segment(self) -> dict | None:
        matches = [
            segment for segment in self._segments
            if segment['role'] == 'writable' and segment['state'] == 'open'
        ]
        if len(matches) > 1:
            raise SegmentStorageError('SEGMENT_MANIFEST_INVALID', 'more than one writable')
        return _public(matches[0]) if matches else None

    def pending_segments(self) -> list[dict]:
        return [
            _public(segment) for segment in self._segments
            if segment['state'] == 'pending_verify'
        ]

    def sealed_segments(self) -> list[dict]:
        """Segments whose seal finished. ``pending_verify`` is never included."""
        return [
            _public(segment) for segment in self._segments
            if segment['state'] == 'sealed' and segment['role'] == 'sealed'
        ]

    def report(self) -> dict:
        writable = self.writable_segment()
        return {
            'manifest_schema': MANIFEST_SCHEMA,
            'writable': [] if writable is None else [writable],
            'pending_verify': self.pending_segments(),
            'sealed': self.sealed_segments(),
        }

    def footprint_bytes(self) -> int:
        """Manifest plus each segment file and its WAL. Shared memory is omitted."""
        total = 0
        manifest = self.root / MANIFEST_NAME
        if manifest.is_file():
            total += manifest.stat().st_size
        for segment in self._segments:
            path = Path(segment['path'])
            if path.is_file():
                total += path.stat().st_size
            wal = Path(str(path) + '-wal')
            if wal.is_file():
                total += wal.stat().st_size
        return total

    def insert_record(self, record: dict) -> bool:
        """Insert into the open segment. Duplicate ``record_id`` is ignored.

        Returns True when a row was inserted. The stored ``record_id`` is the
        caller value, not a hash of that value and the segment id.
        """
        values = self._record_values(record)
        self._assert_room(self._record_reserve(values))
        connection = self._require_writable_connection()
        connection.execute(INSERT_RECORD_SQL, values)
        inserted = int(connection.execute('SELECT changes()').fetchone()[0]) == 1
        if inserted:
            received_ns = values[RECORD_COLUMNS.index('received_ns')]
            segment = self._require_segment(self._writable_id or '')
            low = segment['received_ns_min']
            high = segment['received_ns_max']
            segment['received_ns_min'] = received_ns if low is None else min(int(low), int(received_ns))
            segment['received_ns_max'] = received_ns if high is None else max(int(high), int(received_ns))
            segment['identity'] = _identity(Path(segment['path']))
            self._save()
        return inserted

    def note_checkpoint(
        self,
        stream_id: str,
        *,
        event_ns: int | None,
        received_ns: int,
        commit_ns: int,
        last_record_id: str,
    ) -> None:
        """Store ``stream_id`` exactly. The conflict update does not rename it."""
        stored_stream_id = _required_text(stream_id, 'stream_id')
        values = (
            stored_stream_id,
            _optional_int(event_ns, 'event_ns'),
            _required_int(received_ns, 'received_ns'),
            _required_int(commit_ns, 'commit_ns'),
            _required_text(last_record_id, 'last_record_id'),
        )
        self._assert_room(len(stored_stream_id.encode('utf-8')) + len(values[4].encode('utf-8')) + 4096)
        connection = self._require_writable_connection()
        connection.execute(CHECKPOINT_UPSERT_SQL, values)

    def checkpoints(self) -> list[dict]:
        rows: list[dict] = []
        for segment in self._segments:
            for record in self._select_checkpoints(segment):
                rows.append(record)
        return rows

    def query(
        self,
        *,
        start_ns: int,
        end_ns: int,
        provider: str | None = None,
        symbol: str | None = None,
        capability: str | None = None,
    ) -> list[dict]:
        """Read ``received_ns`` across sealed, pending, and writable segments.

        Pending segments stay labeled ``pending_verify``. Rows are ordered by
        ``received_ns``, then ``record_id``. ``record_id`` is the row identity.
        """
        start = _required_int(start_ns, 'start_ns')
        end = _required_int(end_ns, 'end_ns')
        provider_text = _optional_text(provider, 'provider')
        symbol_text = _optional_text(symbol, 'symbol')
        capability_text = _optional_text(capability, 'capability')
        if start > end:
            self.last_routed_segment_ids = []
            return []
        routed: list[str] = []
        rows: list[dict] = []
        for segment in self._segments:
            if not _overlaps(segment, start, end):
                continue
            routed.append(segment['segment_id'])
            rows.extend(self._select_records(
                segment, start, end, provider_text, symbol_text, capability_text,
            ))
        self.last_routed_segment_ids = routed
        rows.sort(key=lambda row: (row['received_ns'], row['record_id'], row['segment_id']))
        return rows

    def begin_rotation(self) -> str:
        """Mark the open segment ``pending_verify`` and stop.

        The file is not sealed and is not deleted. Call ``finish_rotation``
        to open the next writable file and seal this one. A process that
        stops after this method leaves a recoverable ``pending_verify`` segment.
        """
        if any(segment['state'] == 'pending_verify' for segment in self._segments):
            raise SegmentStorageError('ROTATION_BLOCKED_PENDING_VERIFY')
        current = self._open_segment()
        if current is None:
            raise SegmentStorageError('SEGMENT_WRITABLE_UNAVAILABLE')
        self._assert_room(NEW_SEGMENT_BUDGET_BYTES)
        connection = self._require_writable_connection()
        span = connection.execute(
            'SELECT MIN(received_ns), MAX(received_ns) FROM market_stream_records'
        ).fetchone()
        updated = dict(current)
        updated['received_ns_min'] = span[0]
        updated['received_ns_max'] = span[1]
        updated['state'] = 'pending_verify'
        updated['role'] = 'writable'
        updated['sealed_at'] = None
        updated['record_count'] = None
        updated['checkpoint_watermark'] = None
        self._replace(current['segment_id'], updated)
        try:
            self._save()
        except Exception:
            self._replace(current['segment_id'], current)
            raise
        self.close()
        return current['segment_id']

    def finish_rotation(self, segment_id: str) -> str:
        """Open a writable segment when needed, then seal a pending segment.

        The pending segment stays pending if creating the next file fails.
        """
        pending = self._require_segment(segment_id)
        if pending['state'] != 'pending_verify' or pending['role'] != 'writable' or pending['sealed_at'] is not None:
            raise SegmentStorageError('SEGMENT_NOT_PENDING_VERIFY', segment_id)
        writable = self._open_segment()
        if writable is None:
            new_id = self._create_writable()
        else:
            new_id = writable['segment_id']
        self._finalize_seal(segment_id)
        return new_id

    def rotate(self) -> str:
        """Seal the writable segment and open a new one. Sealed files stay."""
        pending_id = self.begin_rotation()
        return self.finish_rotation(pending_id)

    def recover(self) -> dict:
        """Resume an open writable without sealing a ``pending_verify`` segment."""
        pending_ids = [
            segment['segment_id'] for segment in self._segments
            if segment['state'] == 'pending_verify'
        ]
        created = None
        if self._open_segment() is None:
            created = self._create_writable()
        sealed_ids = [segment['segment_id'] for segment in self.sealed_segments()]
        writable = self.writable_segment()
        return {
            'pending_verify': pending_ids,
            'created_segment_id': created,
            'writable_segment_id': None if writable is None else writable['segment_id'],
            'sealed_segment_ids': sealed_ids,
        }

    def _create_writable(self) -> str:
        self._assert_room(NEW_SEGMENT_BUDGET_BYTES)
        segment_id = 'seg-' + uuid.uuid4().hex
        path = (self.root / f'{segment_id}.sqlite3').resolve()
        self._refuse_segment_path(path)
        if path.exists():
            raise SegmentStorageError('MARKET_STREAM_STORE_EXISTS', segment_id)
        previous = list(self._segments)
        try:
            self._create_database(path)
        except Exception:
            self._unlink_unregistered(path)
            raise
        segment = self._new_segment(segment_id, path)
        try:
            connection = self._connect_rw(path)
        except Exception:
            self._unlink_unregistered(path)
            raise
        self._segments.append(segment)
        self._writable_conn = connection
        self._writable_id = segment_id
        try:
            self._save()
        except Exception:
            connection.close()
            self._writable_conn = None
            self._writable_id = None
            self._segments = previous
            self._unlink_unregistered(path)
            raise
        return segment_id

    def _create_database(self, path: Path) -> None:
        connection = sqlite3.connect(str(path), isolation_level=None, timeout=2.0)
        try:
            connection.execute('PRAGMA busy_timeout=2000')
            connection.execute('PRAGMA auto_vacuum=INCREMENTAL')
            connection.execute('PRAGMA journal_mode=WAL')
            connection.execute('PRAGMA synchronous=NORMAL')
            connection.execute('BEGIN IMMEDIATE')
            for statement in SEGMENT_DDL:
                connection.execute(statement)
            connection.execute(
                'INSERT INTO stream_store_meta VALUES (?, ?)',
                ('version', str(STREAM_STORE_VERSION)),
            )
            connection.execute('COMMIT')
        except Exception:
            try:
                connection.execute('ROLLBACK')
            except sqlite3.Error:
                pass
            raise
        finally:
            connection.close()

    def _finalize_seal(self, segment_id: str) -> None:
        current = self._require_segment(segment_id)
        if current['state'] != 'pending_verify':
            raise SegmentStorageError('SEGMENT_NOT_PENDING_VERIFY', segment_id)
        path = self._checked_path(current['path'])
        connection = self._connect_rw(path)
        try:
            connection.execute('PRAGMA wal_checkpoint(PASSIVE)')
            span = connection.execute(
                'SELECT MIN(received_ns), MAX(received_ns), COUNT(*) FROM market_stream_records'
            ).fetchone()
            watermark = [
                {
                    'stream_id': row[0],
                    'event_ns': row[1],
                    'received_ns': row[2],
                    'commit_ns': row[3],
                    'last_record_id': row[4],
                }
                for row in connection.execute(
                    'SELECT stream_id, event_ns, received_ns, commit_ns, last_record_id '
                    'FROM market_stream_checkpoints ORDER BY stream_id'
                )
            ]
        finally:
            connection.close()
        updated = dict(current)
        updated['received_ns_min'] = span[0]
        updated['received_ns_max'] = span[1]
        updated['record_count'] = int(span[2])
        updated['checkpoint_watermark'] = watermark
        updated['role'] = 'sealed'
        updated['state'] = 'sealed'
        updated['sealed_at'] = _utc_now()
        updated['identity'] = _identity(path)
        self._replace(segment_id, updated)
        try:
            self._save()
        except Exception:
            self._replace(segment_id, current)
            raise

    def _record_values(self, record: dict) -> tuple:
        if not isinstance(record, dict):
            raise SegmentStorageError('RECORD_FIELD_INVALID', 'record')
        payload = _payload(record.get('payload_json'))
        values = (
            _required_text(record.get('record_id'), 'record_id'),
            _required_text(record.get('provider'), 'provider'),
            _required_text(record.get('symbol'), 'symbol'),
            _required_text(record.get('capability'), 'capability'),
            _optional_int(record.get('event_ns'), 'event_ns'),
            _optional_int(record.get('provider_ns'), 'provider_ns'),
            _required_int(record.get('received_ns'), 'received_ns'),
            _optional_int(record.get('normalized_ns'), 'normalized_ns'),
            _required_int(record.get('persisted_ns'), 'persisted_ns'),
            _required_text(record.get('source_identity'), 'source_identity'),
            payload,
        )
        if len(values) != 11:
            raise SegmentStorageError('RECORD_FIELD_INVALID', 'width')
        return values

    def _record_reserve(self, values: tuple) -> int:
        total = 4096 + 8192
        for value in values:
            if isinstance(value, str):
                total += len(value.encode('utf-8'))
            elif isinstance(value, (bytes, bytearray)):
                total += len(value)
            else:
                total += 8
        return total

    def _select_records(
        self,
        segment: dict,
        start_ns: int,
        end_ns: int,
        provider: str | None,
        symbol: str | None,
        capability: str | None,
    ) -> list[dict]:
        clauses = ['received_ns >= ?', 'received_ns <= ?']
        parameters: list = [start_ns, end_ns]
        for field, value in (
            ('provider', provider),
            ('symbol', symbol),
            ('capability', capability),
        ):
            if value is not None:
                clauses.append(f'{field} = ?')
                parameters.append(value)
        sql = (
            f"SELECT {', '.join(RECORD_COLUMNS)} FROM market_stream_records "
            f"WHERE {' AND '.join(clauses)} ORDER BY received_ns, record_id"
        )
        connection, close = self._connection_for(segment)
        try:
            selected = []
            for row in connection.execute(sql, parameters):
                item = {
                    'segment_id': segment['segment_id'],
                    'segment_state': segment['state'],
                    'segment_role': segment['role'],
                    'path': segment['path'],
                }
                for index, name in enumerate(RECORD_COLUMNS):
                    item[name] = row[index]
                selected.append(item)
            return selected
        finally:
            if close:
                connection.close()

    def _select_checkpoints(self, segment: dict) -> list[dict]:
        connection, close = self._connection_for(segment)
        try:
            selected = []
            for row in connection.execute(
                'SELECT stream_id, event_ns, received_ns, commit_ns, last_record_id '
                'FROM market_stream_checkpoints ORDER BY stream_id'
            ):
                selected.append({
                    'segment_id': segment['segment_id'],
                    'segment_state': segment['state'],
                    'stream_id': row[0],
                    'event_ns': row[1],
                    'received_ns': row[2],
                    'commit_ns': row[3],
                    'last_record_id': row[4],
                })
            return selected
        finally:
            if close:
                connection.close()

    def _connection_for(self, segment: dict) -> tuple[sqlite3.Connection, bool]:
        if (
            segment['state'] == 'open'
            and segment['segment_id'] == self._writable_id
            and self._writable_conn is not None
        ):
            return self._writable_conn, False
        return self._connect_ro(Path(segment['path'])), True

    def _connect_rw(self, path: Path) -> sqlite3.Connection:
        checked = self._checked_path(str(path))
        if not checked.is_file():
            raise SegmentStorageError('SEGMENT_FILE_MISSING', checked.name)
        connection = sqlite3.connect(str(checked), isolation_level=None, timeout=2.0)
        try:
            connection.execute('PRAGMA busy_timeout=2000')
            connection.execute('PRAGMA synchronous=NORMAL')
            self._assert_store_version(connection)
        except Exception:
            connection.close()
            raise
        return connection

    def _connect_ro(self, path: Path) -> sqlite3.Connection:
        checked = self._checked_path(str(path))
        if not checked.is_file():
            raise SegmentStorageError('SEGMENT_FILE_MISSING', checked.name)
        uri = checked.as_uri() + '?mode=ro'
        connection = sqlite3.connect(uri, uri=True, timeout=2.0)
        try:
            connection.execute('PRAGMA busy_timeout=2000')
            connection.execute('PRAGMA query_only=ON')
            self._assert_store_version(connection)
        except Exception:
            connection.close()
            raise
        return connection

    def _assert_store_version(self, connection: sqlite3.Connection) -> None:
        row = connection.execute(
            "SELECT value FROM stream_store_meta WHERE key = 'version'"
        ).fetchone()
        if row is None or str(row[0]) != str(STREAM_STORE_VERSION):
            raise SegmentStorageError('MARKET_STREAM_STORE_VERSION_UNKNOWN')

    def _new_segment(self, segment_id: str, path: Path) -> dict:
        return {
            'manifest_schema': MANIFEST_SCHEMA,
            'segment_id': segment_id,
            'role': 'writable',
            'path': str(path),
            'file_name': path.name,
            'stream_store_version': STREAM_STORE_VERSION,
            'created_at': _utc_now(),
            'sealed_at': None,
            'state': 'open',
            'received_ns_min': None,
            'received_ns_max': None,
            'record_count': None,
            'checkpoint_watermark': None,
            'identity': _identity(path),
        }

    def _validate_segment(self, raw: object) -> dict:
        if not isinstance(raw, dict):
            raise SegmentStorageError('SEGMENT_MANIFEST_INVALID', 'segment')
        if raw.get('manifest_schema') != MANIFEST_SCHEMA:
            raise SegmentStorageError('SEGMENT_MANIFEST_SCHEMA_UNKNOWN')
        if raw.get('stream_store_version') != STREAM_STORE_VERSION:
            raise SegmentStorageError('MARKET_STREAM_STORE_VERSION_UNKNOWN')
        state = raw.get('state')
        role = raw.get('role')
        if state not in {'open', 'pending_verify', 'sealed'}:
            raise SegmentStorageError('SEGMENT_MANIFEST_INVALID', 'state')
        if role not in {'writable', 'sealed'}:
            raise SegmentStorageError('SEGMENT_MANIFEST_INVALID', 'role')
        if state == 'sealed':
            if role != 'sealed' or not isinstance(raw.get('sealed_at'), str):
                raise SegmentStorageError('SEGMENT_MANIFEST_INVALID', 'sealed')
            if isinstance(raw.get('record_count'), bool) or not isinstance(raw.get('record_count'), int):
                raise SegmentStorageError('SEGMENT_MANIFEST_INVALID', 'record_count')
            if not isinstance(raw.get('checkpoint_watermark'), list):
                raise SegmentStorageError('SEGMENT_MANIFEST_INVALID', 'checkpoint_watermark')
        else:
            if role != 'writable' or raw.get('sealed_at') is not None:
                raise SegmentStorageError('SEGMENT_MANIFEST_INVALID', 'unsealed')
            if raw.get('record_count') is not None or raw.get('checkpoint_watermark') is not None:
                raise SegmentStorageError('SEGMENT_MANIFEST_INVALID', 'unsealed counts')
        segment_id = raw.get('segment_id')
        if not isinstance(segment_id, str) or not segment_id.startswith('seg-'):
            raise SegmentStorageError('SEGMENT_MANIFEST_INVALID', 'segment_id')
        path = self._checked_path(str(raw.get('path')))
        if not path.is_file():
            raise SegmentStorageError('SEGMENT_FILE_MISSING', path.name)
        for bound in ('received_ns_min', 'received_ns_max'):
            value = raw.get(bound)
            if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
                raise SegmentStorageError('SEGMENT_MANIFEST_INVALID', bound)
        segment = dict(raw)
        segment['path'] = str(path)
        segment['file_name'] = path.name
        return segment

    def _checked_path(self, raw: str) -> Path:
        path = Path(raw).resolve()
        root = self.root.resolve()
        if path != root and root not in path.parents:
            raise SegmentStorageError('SEGMENT_PATH_OUTSIDE_CATALOG', path.name)
        self._refuse_segment_path(path)
        return path

    def _refuse_segment_path(self, path: Path) -> None:
        name = path.name.lower()
        if name in PRODUCTION_FILE_NAMES or name.startswith('imp-market-stream') or name.startswith('imp-state'):
            raise SegmentStorageError('PRODUCTION_STORE_REFUSED', path.name)

    def _assert_room(self, extra: int) -> None:
        if extra < 0:
            raise SegmentStorageError('CAPACITY_INVALID_CONFIGURED_CEILING')
        footprint = self.footprint_bytes()
        if footprint + extra > self.ceiling_bytes:
            raise StorageCeilingExceeded(
                f'footprint {footprint} plus {extra} exceeds {self.ceiling_bytes}'
            )

    def _save(self) -> None:
        payload = {
            'manifest_schema': MANIFEST_SCHEMA,
            'segments': self._segments,
        }
        raw = json.dumps(payload, indent=2, sort_keys=True) + '\n'
        target = self.root / MANIFEST_NAME
        temporary = self.root / f'.{MANIFEST_NAME}.tmp'
        temporary.write_text(raw, encoding='utf-8', newline='\n')
        os.replace(temporary, target)

    def _require_segment(self, segment_id: str) -> dict:
        for segment in self._segments:
            if segment['segment_id'] == segment_id:
                return segment
        raise SegmentStorageError('SEGMENT_NOT_FOUND', segment_id)

    def _open_segment(self) -> dict | None:
        matches = [
            segment for segment in self._segments
            if segment['role'] == 'writable' and segment['state'] == 'open'
        ]
        if len(matches) > 1:
            raise SegmentStorageError('SEGMENT_MANIFEST_INVALID', 'more than one writable')
        return matches[0] if matches else None

    def _replace(self, segment_id: str, segment: dict) -> None:
        self._segments = [
            segment if current['segment_id'] == segment_id else current
            for current in self._segments
        ]

    def _require_writable_connection(self) -> sqlite3.Connection:
        if self._writable_conn is None or self._open_segment() is None:
            raise SegmentStorageError('SEGMENT_WRITABLE_UNAVAILABLE')
        return self._writable_conn

    def _unlink_unregistered(self, path: Path) -> None:
        """Remove a file this catalog has not committed into the manifest.

        Registered segments, sealed history, and production store names are
        not deleted.
        """
        resolved = path.resolve()
        root = self.root.resolve()
        if resolved != root and root not in resolved.parents:
            raise SegmentStorageError('SEGMENT_PATH_OUTSIDE_CATALOG', resolved.name)
        self._refuse_segment_path(resolved)
        for segment in self._segments:
            if Path(segment['path']).resolve() == resolved:
                raise SegmentStorageError('REFUSING_TO_DELETE_REGISTERED_SEGMENT', resolved.name)
        for suffix in ('', '-wal', '-shm'):
            candidate = resolved if suffix == '' else Path(str(resolved) + suffix)
            if candidate.is_file():
                candidate.unlink()
