# November 2 capture overflow continuation

Evidence recorded November 2 Eastern / November 3 UTC. Development base f8437905;
production remains f8437905 / BUILD-a15574769178e836d1af86ca (2,299 files MATCH).

## Incident attribution

The established 19:40:37Z–19:43:18Z window retains its original provenance:
3,648 additional commits, 1,465 rejections, queue 503 → 512 in 160.960 seconds.
Queue overflow after validation is established. The exact production consumer
stage responsible remains **UNPROVEN**. No rejected observations were recovered.

Actual consumer path: `submit()` validates, snapshots/serializes and queues a
prepared row. The worker drains bounded batches through `flush()`: storage guard,
ownership, dictionary preparation, fenced SQLite transaction, lossless encoding,
record insert, checkpoint/gap/lease updates, COMMIT, then dequeue/accounting.
The wake loop immediately drains a remaining backlog; it does not sleep one second
between queued batches. State-store wait logs are not stream-store lock timings.

Small warm split-store profile: 3,072 actual rows in 0.575 seconds including
submission; submit total 0.316 seconds, flush total 0.214 seconds, payload encoding
0.109 seconds, raw COMMIT total 0.008 seconds, no measured SQLite contention.
These overlapping spans are not additive. This excludes ordinary small-store CPU
cost alone as an adequate reproduction; it does not recreate the multi-GB store,
device cache, concurrent disk demand, or unrecorded provider burst distribution.

## Demonstrated independent sampling defect and correction

Dictionary sampling requested only the newest 20,000 rowids, but SQLite selected
`market_stream_history(provider,...)` and a temporary sort. A missing scope could
therefore inspect older provider history. `NOT INDEXED` forces the existing rowid
range and descending traversal without changing sample membership or order.

At 90,000 historical rows, a guarded paired experiment measured approximately
490,000 → 140,000 SQLite VM instructions; 12.474 → 5.086 milliseconds in that run.
At 30,000 rows the counts were 190,000 → 140,000. The deterministic regression
failed before correction (340,000 instructions against a 160,000 bound) and passed
afterward. A second regression verifies exact dictionary bytes, sample order and
subsequent decoded payload preservation. No schema, queue, memory, retention,
subscription, trading policy, SQLite pragma or durability change.

**This is not the demonstrated incident's root cause:** both production dictionaries
used by its seven streams existed since October 28. Their cached scopes bypass
sampling. No production loss reduction is claimed from this correction.

## Controlled load and assurance

Both revisions persisted all 96 records at 32 offered events/second. Both accepted
512/rejected 88 of a 600-event burst, and accepted 512/rejected 288 of two adjacent
400-event bursts before worker start. At 160/s with a half-second SQLite lock,
both persisted all 640; a four-second injected commit stall accepted 512/rejected
128 of 640. These delays are fixture settings, not production measurements.
Every accepted row was unique, decoded exactly, reconciled with queue accounting,
and passed disposable SQLite integrity checks. Every overflow was durably counted;
each worker joined at teardown. No queue-size change concealed overload.

Guarded adjacent persistence/ownership coverage: **54 passed**, zero skips, failures,
errors or guard denials. Canonical validation worker: **23 mandatory invariants +
2 regressions passed** under the same guard. Scope selection plans were inspected;
the broader four-suite affected matrix and FULL closure were not executed. The
founder's instruction bounds verification to relevant tests, not an unrelated
full-platform run. A staged package is not production deployment authorization.

Failed harness attempts are retained: an initial counter hook missed pooled reads;
the corrected hook demonstrated RED. A benchmark initially left a test reader open
on Windows; explicit close corrected teardown. A broad adjacent invocation refused
two child processes; the existing owned-child allowance then ran all 54 successfully.
No guard was weakened. Timezone diagnostics passed using the existing data-only
tzdata directory; nothing was installed.

## November 2 post-close reconciliation

Retrospective checkpoint **20:27:42 Eastern**, captured again at 20:29:29. The
regular equity close was 16:00 Eastern / 21:00Z, confirmed against the official
NYSE/Nasdaq calendars. Persisted Paper ledger and HTTP journal: 165 identical
events, 31 financial/operational checks passed. Nine day orders, eight day fill rows:
four entries and four EOD exits. Actual EOD actions filled BFAM, LNG, PSX and STLD
at 15:50:39–15:50:50 Eastern. `_eod_flatten` acts in the last ten minutes when a
position does not qualify for approved carry; no manual liquidation occurred.

Cash/equity **$99,998.52**, day P&L **-$9.18**, cumulative net realized **-$1.48**,
unrealized **$0**, commission/explicit fees **$0**, historical borrow **$0.01**
(no new November 2 borrow event). No positions or working orders. The carry closing
list is a last-cycle snapshot; durable ledger replay, not that list, proves flatness.
No model EXIT decision is inferred from the EOD controller actions.

API 6160, supervisor 3156 and keeper 23456 retain their original creation times.
Collector child changed to 11136 at 20:00:21 Eastern under existing session handling;
the assignment did not cause a restart. New crypto-only writer counters start at
zero and cannot be compared with the seven-stream daytime process. Paper run,
account, arming, policy and PAPER_ONLY authority remain unchanged, worker alive,
zero consecutive failures. Independent crypto operation continues after equity close.

## Evidence and disposition

Full report, raw receipts, baseline source, benchmark JSON, tests, code-only package
and isolated rollback evidence are under `D:\IMP\market-day-20261102`.
The report is `CAPTURE-OVERFLOW-CONTINUATION-REPORT-20261102.md`.
The prior collection investigation, historical gap rows and failed receipts remain
preserved. No Notion publication, push, runtime deployment or production mutation.

The independent sampling correction is validated in isolation. The original
seven-stream capture incident stays OPEN, with stage attribution unavailable from
the saved projection. Resolving that attribution requires representative per-stage
timing evidence from an authorized future runtime observation; synthetic stalls
cannot supply it. Existing AUD-041 historical lock-holder attribution stays PARTIAL.
