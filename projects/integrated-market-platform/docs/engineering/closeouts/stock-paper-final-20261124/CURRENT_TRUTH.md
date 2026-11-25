# CURRENT_TRUTH — IMP stock Paper closeout

**Observed:** 2026-11-24, bounded read-only checks between 14:00 and 16:53 ET; live status GET at 19:24Z; session 03 archive/browser/receipt checks through 2026-11-25 01:53Z.
**Method:** Git identity, installed identity, status GETs, targeted file metadata, source inspection, isolated tests and benchmark. No runtime mutation.

| Dimension | Observed truth | Confidence |
|---|---|---|
| Source repo | `AdamEddahmouni/market-trading-platform`, root `D:\IMP\w-swarm-storage` | OBSERVED |
| Remote `main` | `82486a9298956b4278d896b9c6b971886f19305f` | OBSERVED |
| Local branch | `closeout/stock-paper-final-20261124` | OBSERVED |
| Local code candidate | Session 03 branch HEAD after exact-HEAD validation repairs; exact SHA in external `SESSION-03-CANDIDATE.json` | OBSERVED local branch; final validation pending |
| Installed build | `BUILD-813d02dcdf9285b7b406565f` @ `dbc0822f8ce1db296498faabb9e26904980b32ac` | OBSERVED |
| Main CI | IMP Validation success, run `44824380363`, on `82486a92` | OBSERVED (session brief) |
| Runtime | UI/API/control listeners up | OBSERVED |
| Paper controller | Armed, desired `RUNNING`, actual `BLOCKED_BY_AUTHORITY`; worker alive; no working orders | OBSERVED (19:24Z) |
| Authority cause | Paper execution and live internal-simulation environment gates disabled; restored execution deferred | OBSERVED config + source diagnosis |
| Active experiment | `PPE-83027EB312EB6F188E6515A8AF9814CD`, policy `PAP-a819ba36…`, arming `PAA-18f3d881…` | OBSERVED |
| Positions | Two legacy simulated crypto shorts remain (`XA01:337377D84F125F8C`, `XA01:0E22980FF7DD1901`) | OBSERVED |
| Local AI | Pinned model/runtime files exist; required trust archive is absent from `cache\downloads`; verification fails closed. A 33,093,265-byte hash-matching copy is preserved in `IMP-MIGRATION-BACKUP-20261009-191132-da825e16\payload\localappdata-IMP\downloads` | OBSERVED metadata/hash + isolated reproduction |
| Provider | Moomoo/OpenD `CONNECTED_DEGRADED`, `LIVE_OBSERVATIONAL`, execution deferred | OBSERVED |
| Candidate report projection | 5,000-fill/20,002-event isolated median 284.96 ms; prior code 1,034.99 ms; zero errors | MEASURED candidate-only |
| Candidate request boundary | Production HTTP handler + leak audit + JSON, in-memory ledger/temp SQLite automation repo: 1,000 fills 44.763 ms median; 5,000 fills 297.015 ms; zero errors; concurrent stable non-clock content | MEASURED isolated; not installed SLO |
| Paper UI | Existing overview mounted above Screener; browser Lighthouse accessibility 1.00 / best practices 1.00; automated UI gates pending | OBSERVED candidate browser + syntax only |
| Installed report health | Historical 60 s timeout and 95.4 s HTTP 500 remain installed-runtime incidents | OBSERVED historical; not re-proven fixed |
| H-1a | `HOLD-RECORD.md` ACTIVE; November 24 stream receipt passes; `RESULT.md` still records the PR #518-only exception and no general founder release authorization exists | OBSERVED |
| Validation | FAST 23/23; focused backend 262 + 33 subtests; crypto 30 + 7 subtests; first `5aa9a75d` queue: changed 8,978 passed/39 skipped/2 failed, UI 844 passed with two worker timeouts, typecheck one error, build/budget passed; repairs focused green; final exact-HEAD changed/UI/FULL pending | OBSERVED / QUEUED |

## Discrepancies that matter

1. Remote source includes PR #518; the installed workstation does not. The final session 03 branch HEAD is also not installed.
2. The active policy already says `US_EQUITIES`; the candidate closes the canonical non-stock admission gap and now has a real canonical ETF metadata regression.
3. The controller is safely blocked. Local AI artifact failure is separate and remains an external-material blocker.
4. Candidate report improvements are measured only on an isolated synthetic ledger. They do not prove the installed HTTP endpoint is responsive.
5. CVD/L2 fixture evidence now reaches the candidate path, but live entitlement, venue coverage, and regular-session evidence remain unverified.
6. The November 24 stream receipt is newer passing evidence, but H-1a's `RESULT.md` remains a scoped exception and no general release authority exists.

## Isolation

- One existing worktree and one implementation branch; no subagent or swarm.
- Test state used temporary directories and in-memory/synthetic ledgers only.
- No edits to `state-normal`, `state-collector`, HOLD-RECORD, installed code, credentials, policy, or active experiment.
