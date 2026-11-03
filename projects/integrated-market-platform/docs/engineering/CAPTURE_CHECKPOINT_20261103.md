# Capture checkpoint continuation — November 3, 2026

Evidence class: isolated software simulation plus timestamped production
observations. This note records implementation evidence; it is not a production
release receipt or a profitability claim.

## Mechanism established

Production at f8437905 / BUILD-a15574769178e836d1af86ca still matched all 2,299
Python manifest files. The approved Paper run remained independently supervised.
The seven-stream writer was READY/HELD but reached its 512-row queue limit and
continued rejecting validated observations. Its two active codec dictionaries
already existed, so the separate sampling correction in 44133957 remains excluded
as this incident's root cause.

A single bounded query read the newest 2,048 stream row metadata entries, without
payloads or a history scan: 211 transaction timestamps over 70.89 seconds, 172
single-row groups, and gaps between transaction starts of 7.70–18.59 seconds.
`persisted_ns` is assigned before the transaction, not the COMMIT completion time.
This shows uneven consumer progress, not an exact SQL-stage measurement.

The decisive additional observation read only the first 136 bytes of the existing
WAL-index mapping for 121.14 seconds, at 0.1-second intervals. There was no SQLite
connection, lock probe, checkpoint, process attach or production mutation. All
105 observed header changes had agreeing duplicated headers. Eight completed
pauses lasted 10.20–17.36 seconds with committed `mxFrame` at 1000–1109,
`nBackfill=0` and `nBackfillAttempted=mxFrame`, followed by completed backfill or
WAL reset. The first pause was already in progress when observation began; a
final pause was unfinished at the cutoff. This identifies checkpoint backfill
on the active consumer's synchronous COMMIT path as a material stall mechanism.
It does not identify the physical-device, filesystem, or competing-I/O contribution
to each wait, nor exclude additional burst or storage constraints.

[SQLite WAL behavior](https://www.sqlite.org/wal.html) explains automatic
checkpointing in the committing thread; [WAL-index layout](https://www.sqlite.org/walformat.html)
defines the observed fields. Local read-only evidence:
`D:\IMP\market-day-20261103\evidence\wal-index-20261103T150407Z.json` and
`recent-stream-20261103T150022Z.json` in the same directory.

## Correction and boundaries

`StreamCheckpointWorker` performs coalesced PASSIVE checkpoints on its own
connection, at most once per second. Split-store commits notify it after their
successful transaction and normal queue acknowledgement. Their foreground
automatic-checkpoint threshold moves near the existing 64 MiB WAL size limit,
accounting for WAL/frame header bytes. This is an attempt threshold, **not a hard
WAL ceiling**: pinned readers or a concurrent checkpoint can prevent PASSIVE
progress. The unchanged whole-store footprint check remains the hard safeguard.
Unsplit stores retain their prior automatic-checkpoint policy.

Queue/batch limits, event identities, payloads, timestamps, deduplication, codec,
committed watermarks, gap accounting, owner locks, lease fencing, WAL/NORMAL
synchronization and storage/retention ceilings remain unchanged. No trading,
provider, risk, capital, spending, schema or dependency change is included.
Both workers share the existing join deadline. An in-flight checkpoint retains
writer ownership and connections on incomplete shutdown; it never creates a
missing store. Bounded checkpoint timing/error/accounting fields are carried in
the existing child-health projection.

## Reproduction and validation

The new policy regression failed against the old implementation (1 expected
assertion failure, no errors/denials) and passed after correction. Twelve split
writer tests passed, including slow checkpoint / concurrent real commits,
duplicate identity, visible checkpoint failure and recovery, missing/replaced
storage, and shutdown ownership retention.

The guarded real-writer comparison used actual SQLite, owner locks and lossless
codec on disposable split stores. It retained the existing steady/burst/repeated
burst/contention/slow-COMMIT controls and added a warmed-dictionary checkpoint
service-delay fixture. Both variants received 640 observations at 160/s and the
same four-second checkpoint-service barrier: baseline accepted 512/rejected 128,
candidate accepted 640/rejected 0, peak queue 512 versus 5. Persisted rows, IDs,
decoded payloads and durable overflow counts agreed exactly; SQLite integrity
checks passed and all workers joined. A general blocked COMMIT still rejected
128 in both variants; pre-consumer bursts still overflowed exactly as before.

The barrier models the isolated scheduling mechanism, not physical disk latency.
It delays at the checkpoint call boundary and does not emulate SQLite VFS sync
inside the native call. Small warm stores do not recreate the multi-GB production
file. Actual production improvement requires a verified release and observation.

The canonical changed-path plan selected `market_data`, `order_flow`, `providers`
and `ibkr`, with no core checkpoint required. All four complete suites and the
23 mandatory invariants passed: **1,235 passes, zero failures/errors/skips**.
The guard blocked 16 attempted socket/subprocess operations; this isolation is
preserved and is not unrestricted subprocess or production-provider coverage.
The new slow-checkpoint and policy regressions separately had zero guard denials.
Independent read-only review found no critical/important correctness defect.
This is affected-scope validation, not full-platform closure.

Receipts: `D:\IMP\market-day-20261102\disposable\results\checkpoint-policy-red-20261103.json`,
`checkpoint-policy-green-20261103.json`, `checkpoint-regressions-green-20261103.json`,
`checkpoint-benchmark-20261103-01.json`; detailed benchmark under its matching
`disposable\scratch` directory. Subsequent canonical validation, release,
financial reconciliation and current limitations are recorded in the November 3
market-day report and timestamped receipts, without rewriting earlier evidence.
