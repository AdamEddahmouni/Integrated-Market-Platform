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

## Longer production observation and transaction amplification

The first correction was committed as 68a320ac and deployed through the controlled
release process at 15:27:55Z. Paper resumed after readiness GO at 15:29:22Z, with
the same account, experiment, policy and arming. Initial selected-writer receipts
showed zero rejection; these remain valid only at their bounded cutoffs. A longer
observation at 15:40Z recorded 384 rejections, queue peak 512 and a 24.9-second
flush. At 15:49Z the process had 2,461 rejections and a 38.1-second maximum flush.
**Moving checkpoints alone was insufficient; capture reliability stayed OPEN.**
The established mechanism is not withdrawn, but it is not a complete throughput
solution. These losses and all prior evidence remain preserved.

An additional actual-writer/SQLite profile isolated excessive transaction/page
write amplification. Both warmed-codec variants received 128 observations at 32/s,
retaining all 275 total rows including the 147-row primer. With the actual
68a320ac worker, the measured slice used 91 transactions / 541 WAL frames
(2,228,952 bytes); the bounded-batch worker used 16 transactions / 202 frames
(832,272 bytes), **62.7% fewer WAL bytes**. Background checkpoints were stopped
only in the disposable fixture and its owned WAL was reset before measurement,
so frame resets could not hide the count. This measures real transaction/page
work, not physical production disk service time. The earlier explicit-groups
spike is a separate retained receipt, not substituted as scheduler evidence.

The follow-up adds a maximum 250 ms formation window after an idle wake, only
for split stores. The fixed deadline cannot be extended by later notifications.
Full record/byte batches, gap evidence and stop requests end it early. Existing
backlog and retry recovery skip formation, and direct `flush()` remains immediate.
All observations, admission/identity/clock/codec/transaction/acknowledgement/gap
and queue limits remain unchanged. This adds bounded capture-formation latency;
it does not change serving or execution freshness admission. In the paired
fixture, queue-to-commit p50/p99/max were 127/252/252 ms for the follow-up, versus
1.4/1134/1197 ms for 68a320ac under those specific sequential runs. Different
device contention limits timing attribution; CPU values hit timer resolution
and are not a CPU improvement claim.

The new regression first failed with 19 commits for 20 paced receipts. Four
focused checks then passed, covering shared transactions without row coalescing,
early full batch, immediate shutdown and existing backlog drain. Additional
tests cover byte-budget and gap early exit, with shutdown synchronized after
formation begins. Independent read-only review found no critical/important defect.
Canonical validation and release disposition are supplied by the later November 3
receipts; no deployment or production-success claim for this follow-up is made
by this implementation section alone.

Evidence: `D:\IMP\market-day-20261102\disposable\scratch\transaction-compare-20261103-01\transaction-compare.json`,
`disposable\results\batch-formation-red-20261103-01.json` and
`batch-formation-green-20261103-01.json`; longer production checkpoints under
`D:\IMP\market-day-20261103\evidence`. No historical receipt was replaced.

Follow-up validation completed: 455 market-data, 156 order-flow, 519 provider,
87 IBKR and 23 mandatory checks passed (**1,240**, zero failures/errors/skips).
Isolation blocked the same 16 socket/subprocess attempts; no production provider
or unrestricted subprocess coverage is claimed. The six-scenario real-writer
pipeline comparison passed exact row/payload/identity/gap accounting and teardown.
Its checkpoint-service wait retained all 640 candidate rows versus 512/640 for
the original f8437905 baseline; queue peak was 41 versus 512. Pre-consumer bursts
still rejected 88/600 and 288/800 in both variants, and an unrelated stalled
COMMIT still rejected 128/640 in both. This preserves visible bounded overload,
not a promise of arbitrary-rate lossless capture. Changed source compiles,
whitespace and 316-document link checks passed. No full-platform closure claimed.
