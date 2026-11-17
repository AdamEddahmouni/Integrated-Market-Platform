# Paper recovery and writer ownership

**Status:** implemented locally in Option A Sprint 03, based independently on C3.
Canonical FULL acceptance and production deployment remain outstanding. This
document describes the candidate behavior, not the running older production build.

## Durable order ownership

Automation's deterministic account/decision intent identity is both its client
order ID and idempotency key. `OrderSubmitted` binds that key to a durable order
and the ledger intent. Startup now reconstructs ownership from these immutable
events as well as the original secondary `paper_idempotency` rows. A missing
secondary row cannot make a persisted zero-fill, partial-fill, complete or
terminal order eligible for a second submission.

The original protection evidence is retained separately from the derived index.
Conflicts survive repeated reconciliation and unrelated decisions. Sequence
defines lifecycle order; incidental input order does not. Unknown identities,
conflicting owners, malformed events and inconsistent fill outcomes fail closed
with record-specific diagnostics. A FILLED record with an absent/zero outcome
is uncertain; historical synchronous REJECTED/no-fill records remain compatible.

Automation adopts a proven existing submission with `RECOVERED_EXISTING_ORDER`,
or records a blocked intent when evidence is uncertain. Reconstruction never
generates a missing fill or changes an old financial event. New authorized
decisions still pass through the existing authority, preview, risk and sizing
gates. Synchronous fill/partial/cancel policy is unchanged.

A persistence exception invalidates further mutation of that ledger instance,
retains pending evidence and propagates the original error. Fresh reconstruction
from durable history is required; disabling persistence cannot clear uncertainty.

## Writer ownership

Each writable `LocalStateConnection` retains an OS sidecar lock for each Paper
account it owns, scoped to the canonical resolved database path and exact account
identity. Windows uses a nonblocking byte lock; process death releases it. A
stale sidecar file does not prove ownership and does not prevent a later owner.

Writable generic and active-experiment restore claim ownership before reading
financial history. Durable event writes, session close and mark-cache snapshots
also enforce it independently of the automation controller lease. Ordinary
SELECTs and closed-history projections do not claim the fence. Separate stores
and separate accounts can own independent fences; SQLite retains its normal
short transaction serialization.

The handle-map mutex is released before SQLite waits. Claims are nonblocking and
reentrant on the same connection. The existing route/submit locks and controller
lease remain in force. Lost handles, changed store/lock identity, inherited PID
or conflicting ownership fail closed. Multiple database hard links are refused.

Expected durable-head checks prevent stale same-owner projections from writing
divergent history, reopening a closed session or replacing a later snapshot.
After a financial commit succeeds, a strictly newer committed head may supersede
its optional mark cache; only that typed cache condition is ignored. Financial,
fence, future-head and storage errors still propagate.

This is cooperative application coordination. Raw SQL, hostile same-user code
and older binaries do not participate automatically. The undeployed candidate
does not retroactively fence the currently serving older process.

## Durability and validation limits

Event schemas, IDs, SQLite WAL and `synchronous=NORMAL` are unchanged. Abrupt
process termination is tested; operating-system crash and sudden-power-loss
durability are not established. NORMAL does not guarantee retention of every
recent commit after power loss.

Normal focused tests use the unmodified r4+A3 guard. Hard process-death checks
are explicitly selected via `tests.support.paper_process_crash_checks`, outside
ordinary test discovery; their missing final A3 child receipts remain incomplete
fault evidence. They are never passing canonical acceptance.

External evidence and the complete crash/process/financial matrices are preserved
at `D:/IMP/option-a-continuity-20261104/sprint03/`. FULL requires a separately
authorized sealed-harness Sprint 03 profile and all operational/receipt/resource
gates. Sprint 02 remains a separate candidate and acceptance obligation.
