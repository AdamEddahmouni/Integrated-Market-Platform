# Capture flush stage timing — November 3, 2026

Evidence class: isolated offline software regression. This diagnostic addition
does not establish improved production throughput, eliminated rejection, recovered
historical observations, or the remaining physical I/O root cause.

## Diagnostic gap and change

The installed checkpoint-worker release continued rejecting observations at the
512-row queue limit. Its `last_flush_seconds` and `max_flush_seconds` aggregate
the complete consumer operation. They cannot distinguish a storage metadata
check, dictionary preparation, transaction acquisition, encoding/inserts, or
COMMIT stall. The existing staged batching correction remains separate evidence:
its measured 62.7% WAL-byte reduction is not production loss-elimination proof.

The writer now exposes `flush_timing`, propagated through the existing headless
supply status/evidence path. It reports the currently active stage and elapsed
seconds, the last completed attempt's stage durations, lifetime per-stage maxima,
last outcome, and the most recent failed stage. Copies of the timing dictionaries
are returned under the existing writer lock. Memory is bounded by the fixed stage
names; there are no per-observation logs, samples, database records or schemas.

Stages are `storage`, optional `ownership`, `dictionaries`, `begin`, `write`,
`commit`, `acknowledge`, and optional `checkpoint_request` or
`ownership_release`. `ownership` includes the existing fenced run acquisition;
`begin` includes connection serialization and BEGIN IMMEDIATE. `write` includes
lease validation, payload encoding, inserts, watermarks, gaps and run heartbeat.
`commit` covers transaction-context exit. A failed write/context exit can include
rollback and failure bookkeeping in the failing stage. These are monotonic wall
times including waits, not individual SQL timings or device service times.
`checkpoint_request` measures only notification; background checkpoint duration
remains separately reported by the existing checkpoint worker. An idle lazy
writer records outcome `idle`; a completed transaction records `committed` even
when its rows were duplicates. Existing committed/duplicate counters remain the
authority for observation accounting. `last_failure_stage` intentionally survives
later successful attempts; `last_outcome` identifies the latest attempt.

The active stage can be observed while COMMIT is blocked without taking the
flush lock. In a saved headless-child status it describes the snapshot's existing
`updated_at`, not a live clock. An absent field on older serving versions is
unavailable evidence. No provider callback, capture selection, queue bound,
formation deadline, transaction, identity, lease, gap, acknowledgement, codec,
checkpoint policy, execution freshness or Paper policy was changed.

## Regression evidence and release boundary

Two new regressions first failed solely because `flush_timing` was absent;
then passed. Focused coverage checks status during blocked COMMIT, snapshots
that cannot mutate internal last/max values, active-stage cleanup after success
and failure, BEGIN and COMMIT failure retention of rows/gaps and retry accounting,
unchanged unsplit storage, unchanged batching, durable overflow, restart dedupe,
and saved headless status propagation/expiry. Tests use disposable SQLite stores
with the existing network/subprocess/production-state guards.

The exact receipts, source hashes, focused selection and canonical affected plan
are retained in the local Lane 02 continuation report. Canonical affected and
mandatory validation are pending the resource-safe post-20:00 Eastern sequence;
focused success does not substitute for those gates. This diagnostic branch is
based on staged `33c6c1b9`, remains local, and is not a production release.
