# Paper operational repair — 2026-11-05

Spec: `D:/IMP/repair-20261105/MISSION.md` (founder supplied).

Production remains at `68a320ac331ceb5539b18794808b7828cf33a754`,
`BUILD-d3722000d424b2121e432a1b`. H-1a is active. This worktree is
non-authoritative and must never use production execution configuration.

## Plan and validation ledger

- [x] Read mission, hold, historical diagnosis, live status/provider/portfolio;
  identify production processes and repository worktrees.
- [x] Reproduce inference capacity failures; reduce redundant transport data
  losslessly and retain exact tokenizer admission/output reservation.
  All 56 recorded LOCAL_CONTEXT_EXCEEDED packets re-tokenized by the live
  tokenizer: max input 8,390 -> 7,167, output allowance >= 1,025 (largest
  recorded model output 903 chars). Short evidence ids are reversible and
  translated before the unchanged validator. Generation on the runtime: pending.
- [x] Trace eligible crypto execution prices. No routing/identity defect: the 12
  deferrals had ticker quotes but no fresh venue trade print. Diagnostics now
  name the cause (disconnected, unacknowledged, stale, none); admission unchanged.
- [x] Revalidation (200 of 215): 56 context (fixed above); 21
  ILLEGAL_POSITION_ACTION (generation enum now offers only position-legal
  actions); 80 of 113 forced QUOTE_STALE_OR_UNAVAILABLE were a clock race —
  targeted reads observed after the intake cutoff were judged at it (fixed:
  per-read cutoff). 33 stale quotes and 18 CANDIDATE_EXPIRED are legitimate.
- [x] Capture: bounded ingress journal with group commit; producers do no I/O.
  Isolated load (40/s, one 86 s commit stall, 5,000 burst): baseline 68a320ac
  lost 71%; candidate lost 0, submit max 0.53 ms, journal peak 46.5 MB.
  20,000 instantaneous burst: 7,710 explicit MARKET_INGRESS_STALLED gaps,
  0 unaccounted. Collector DEGRADED for 15 min after a new loss; lifetime
  loss stays visible in capture_health.
- [x] Total P&L: backend total from valuation, null when a mark is missing; UI
  shows Unavailable instead of realized (schema accepts null). Restore banner
  reflects pending fresh marks. UI vitest run deferred (D: disk rule).
- [x] Whole-day decision totals: (kind, decision_time) index and
  /paper/automation/report decision_day block; no whole-store scan.
- [ ] Prepare isolated exclusive-owner handoff and rollback rehearsal. No
  production release planning or activation until H-1a prerequisites are met.
- [ ] Review combined diff, run required safe verification, hash evidence and
  present exact qualified candidate at the final release gate.

Architecture: preserve the current Python/SQLite/React authority boundaries.
Make narrow corrections from the actual production revision, reusing isolated
prior fixes only after reviewing their dependencies and evidence. Execute all
financial/persistence/authority edits serially. Use real implementation paths
in isolated temporary stores; keep model, paid-inference, storage, freshness,
1% NAV and risk gates unchanged.

Review focus: maximum evidence packets and invalid outputs; missing/stale
crypto prints; full disk and process interruption; partial-fill cancellation
and resubmission; restored state before and after fresh marks. Each requires
a regression or integration check before qualification.

Execution ruling: founder explicitly requested autonomous implementation and
validation without unnecessary questions; intermediate design/plan approval
is therefore not an additional gate. H-1a remains the production gate.

Evidence root: `D:/IMP/repair-20261105/`. Raw GET snapshots are immutable
observations with differing cutoffs, not a transactionally coherent ledger.
