# Current workstation status (2026-11-06)

**This is a pointer, not a second source of truth.** The authoritative
program-wide current-status entry point for this installation is
`D:\IMP\IMP-CURRENT-STATUS.md`.

| Field | Value |
|---|---|
| As of | `2026-11-07T01:10:43Z` |
| Source/build installed | `8357e04e` / `BUILD-ca2d132e206b6b86420b43b0` |
| M4 candidate | `90f64843`; source-validated, not installed |
| M5 | **NOT COMPLETED** — no accepted report or rehearsal |
| Production release eligibility | **BLOCKED** |
| H-1a | **ACTIVE**; no `RESULT.md` |
| Platform services | **UP** since `2026-11-07T01:04Z` — UI `5173`/`15720`, API `8766`/`1476`, control `8767`/`8940`; keeper unpaused; OpenD connected; Paper `RUNNING` |

**Recovery 2026-11-07.** The API, UI and control services were restored at
`01:04Z` after the keeper's four platform starts failed between `00:48Z` and
`00:59Z`. Measured cause: the launcher's 20-second `import sklearn` pre-flight
probe against a **62.34 s cold** import (about 2 s warm). The package is present;
a cold cache under disk load was misclassified as a missing package. No code,
build, configuration, corpus flag or Paper policy changed. Release eligibility
remains **BLOCKED**; H-1a remains **ACTIVE**; M5 remains **NOT COMPLETED**.
Detail: `D:\IMP\IMP-CURRENT-STATUS.md` §3.

`docs/platform/PROGRAM_STATUS.md` is retained as the accepted program record
last verified `2026-11-02`. Its operating-state sections, R12/R13 references,
and `2ab3003e` build rows are historical for this workstation and must not be
used as current state.

For current state, release blockers, and the full document authority register,
read `D:\IMP\IMP-CURRENT-STATUS.md`.

Historical milestone evidence remains authoritative only within its stated
scope:

- `D:\IMP\m1-20261106\M1-REPORT.md`
- `D:\IMP\m2-20261106\M2-REPORT.md`
- `D:\IMP\m3-20261106\M3-REPORT.md`
- `D:\IMP\m4-20261106\M4-REPORT.md`

This file is documentation only. It grants no deployment, restart, execution,
feed-health, corpus, or trading authority.
