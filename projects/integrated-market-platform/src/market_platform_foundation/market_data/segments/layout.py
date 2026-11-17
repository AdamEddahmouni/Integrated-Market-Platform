"""Stream-segment file layout.

The DDL is copied here so this prototype does not import the live writer,
schema, or stream-store modules. Column order is the positional insert
contract: ``record_id`` through ``payload_json``.
"""

from __future__ import annotations

MANIFEST_SCHEMA = 'imp-stream-segment-manifest/1.0.0'
STREAM_STORE_VERSION = 1
MANIFEST_NAME = 'segment-manifest.json'

# A new empty segment is refused unless the caller still has this much room.
# This is headroom under the caller-supplied ceiling, not a higher ceiling.
NEW_SEGMENT_BUDGET_BYTES = 1024 * 1024

RECORD_COLUMNS = (
    'record_id',
    'provider',
    'symbol',
    'capability',
    'event_ns',
    'provider_ns',
    'received_ns',
    'normalized_ns',
    'persisted_ns',
    'source_identity',
    'payload_json',
)

if len(RECORD_COLUMNS) != 11:
    raise RuntimeError('market_stream_records must stay an 11-column layout')

RECORDS_DDL = """CREATE TABLE market_stream_records (
    record_id TEXT PRIMARY KEY, provider TEXT NOT NULL, symbol TEXT NOT NULL,
    capability TEXT NOT NULL, event_ns INTEGER, provider_ns INTEGER,
    received_ns INTEGER NOT NULL, normalized_ns INTEGER, persisted_ns INTEGER NOT NULL,
    source_identity TEXT NOT NULL, payload_json TEXT NOT NULL
)"""

HISTORY_INDEX_DDL = (
    'CREATE INDEX market_stream_history ON '
    'market_stream_records(provider,symbol,capability,event_ns,received_ns)'
)

CHECKPOINTS_DDL = """CREATE TABLE market_stream_checkpoints (
    stream_id TEXT PRIMARY KEY, event_ns INTEGER, received_ns INTEGER NOT NULL,
    commit_ns INTEGER NOT NULL, last_record_id TEXT NOT NULL
)"""

RUNS_DDL = """CREATE TABLE market_stream_runs (
    run_id TEXT PRIMARY KEY, started_ns INTEGER NOT NULL, heartbeat_ns INTEGER NOT NULL,
    lease_until_ns INTEGER NOT NULL, closed_ns INTEGER
)"""

GAPS_DDL = """CREATE TABLE market_stream_gaps (
    run_id TEXT NOT NULL, stream_id TEXT NOT NULL, reason TEXT NOT NULL,
    start_ns INTEGER NOT NULL, end_ns INTEGER NOT NULL, observations INTEGER NOT NULL,
    PRIMARY KEY(run_id,stream_id,reason)
)"""

META_DDL = 'CREATE TABLE stream_store_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)'

SEGMENT_DDL = (
    RECORDS_DDL,
    HISTORY_INDEX_DDL,
    CHECKPOINTS_DDL,
    RUNS_DDL,
    GAPS_DDL,
    META_DDL,
)

INSERT_RECORD_SQL = (
    'INSERT OR IGNORE INTO market_stream_records VALUES (?,?,?,?,?,?,?,?,?,?,?)'
)

CHECKPOINT_UPSERT_SQL = """
INSERT INTO market_stream_checkpoints (
    stream_id, event_ns, received_ns, commit_ns, last_record_id
) VALUES (?, ?, ?, ?, ?)
ON CONFLICT(stream_id) DO UPDATE SET
    event_ns = CASE
        WHEN market_stream_checkpoints.event_ns IS NULL THEN excluded.event_ns
        WHEN excluded.event_ns IS NULL THEN market_stream_checkpoints.event_ns
        ELSE MAX(market_stream_checkpoints.event_ns, excluded.event_ns)
    END,
    received_ns = MAX(market_stream_checkpoints.received_ns, excluded.received_ns),
    commit_ns = excluded.commit_ns,
    last_record_id = excluded.last_record_id
"""

PRODUCTION_FILE_NAMES = frozenset({
    'imp-market-stream.sqlite3',
    'imp-state.sqlite3',
    'imp-market-stream.sqlite3-wal',
    'imp-state.sqlite3-wal',
    'imp-market-stream.sqlite3-shm',
    'imp-state.sqlite3-shm',
})
