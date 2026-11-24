# CURRENT_TRUTH — IMP stock Paper closeout

**Observed:** 2026-11-24 14:00 ET (19:00Z)
**Method:** bounded read-only Git, installed identity, status GETs, and focused offline tests. No runtime mutation.

| Dimension | Observed truth | Confidence |
|---|---|---|
| Source repo | `AdamEddahmouni/market-trading-platform`, root `D:\IMP\w-swarm-storage` | OBSERVED |
| Remote `main` | `82486a9298956b4278d896b9c6b971886f19305f` | OBSERVED (`git ls-remote`) |
| Local branch | `closeout/stock-paper-final-20261124` | OBSERVED |
| Local code HEAD at observation | `031d132d801a63b7d5421f55e7568d6bd4f1ff69` (closeout docs committed separately afterward) | OBSERVED |
| Installed build | `BUILD-813d02dcdf9285b7b406565f` @ `dbc0822f8ce1db296498faabb9e26904980b32ac` | OBSERVED (`BUILD-IDENTITY.json`) |
| Main CI | IMP Validation success, run `44824380363`, on `82486a92` | OBSERVED (session brief) |
| Runtime | UI/API/control listeners up; `RUN_IMP.py status` reports partial because UI HTTP probe failed | OBSERVED |
| Paper controller | Armed, desired `RUNNING`, actual `BLOCKED_BY_AUTHORITY` / `PAPER_AUTHORITY_UNAVAILABLE`; no working orders | OBSERVED (GET `/paper/automation/status`, 18:43Z) |
| Active experiment | `PPE-83027EB312EB6F188E6515A8AF9814CD`, policy `PAP-a819ba36…`, arming `PAA-18f3d881…` | OBSERVED |
| Positions | Two legacy simulated crypto shorts remain (`XA01:337377D84F125F8C`, `XA01:0E22980FF7DD1901`) | OBSERVED |
| Universe evaluation | Latest stock run failed `BATCH_FAILED:LOCAL_ARTIFACT_VERIFICATION_UNAVAILABLE`; no candidates adopted | OBSERVED |
| Provider | Moomoo/OpenD `CONNECTED_DEGRADED`, `LIVE_OBSERVATIONAL`, execution deferred/blocked | OBSERVED |
| Report health | GET `/paper/automation/report` exceeded 60 s; retained logs show a 95.4 s HTTP 500 | OBSERVED |
| H-1a | `HOLD-RECORD.md` remains ACTIVE. `RESULT.md` satisfies the stream criterion only for PR #518 merge approval; no deploy/restart/re-arm authorization | OBSERVED |
| Dirty work preserved | `w-nvda` has order-flow WIP; `w-sit` has two modified files; docs worktree has untracked meeting notes | OBSERVED |

## Discrepancies that matter

1. Remote source includes PR #518; the installed workstation does not.
2. The active policy already says `US_EQUITIES`, but pre-closeout code could still admit another tradable asset if a forged decision reached the canonical boundary. The local candidate now closes that autonomous-path gap.
3. The controller is safely blocked, not trading. The local AI artifact failure is separate from the authority block.
4. The H-1a `RESULT.md` is a scoped exception, not a general release.

## Isolation

- Worktree: `D:\IMP\w-swarm-storage` (clean existing worktree repurposed to the one closeout branch).
- Test state: temporary directories only; the single 8 MB admitted BIYA replay fixture was copied into the untracked sibling fixture path.
- No edits to `state-normal`, `state-collector`, HOLD-RECORD, installed code, credentials, policy, or active experiment.
