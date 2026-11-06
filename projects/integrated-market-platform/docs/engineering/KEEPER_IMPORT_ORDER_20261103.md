# Keeper cold-start verification-read import order — November 3, 2026

Status: isolated development correction, not deployed or activated.

## Demonstrated defect

`WindowsOperations.store_verifying()` imported the foundation receipt reader
before calling `_stores()`. A keeper launched as a script initially has its
project root on `sys.path`, while its foundation package lives below `src/`.
The existing `_store()` helper adds that source directory only after resolving
the configured state directory. Calling `store_verifying()` before another
operation has initialized this import path therefore raises
`ModuleNotFoundError: No module named 'market_platform_foundation'`.

The installed production keeper and development/base keeper matched byte for
byte before the correction, SHA-256
`0b74205a5422a190e41ee0ba6efa1ccec8ff2fa5d16413b47af2390040ee8123`.
The isolated branch starts at `4388204bc2662727a951367020fa3b075743c16b`.

An operational restart-log entry at 20:10:44Z records this exception type and
message with outcome `CONTINUING`. The log retains no stack, so attribution
of that particular event to this callpath remains **unproven**. A bounded
last-30-entry inspection found one such event. Subsequent keeper heartbeat,
controller lease renewal and ordinary end-of-day execution were separately
observed. The correction is justified by the independently reproduced code
defect, not by a fabricated incident traceback.

## Correction and preserved behavior

Resolve `_stores()` first, return `False` when no configured stores are
available, then import the existing receipt reader and inspect those paths.
This reuses `_store()`'s existing source-path initialization. It does not
catch or suppress configured receipt-reader failures, start verification,
change verification freshness, open a database, or change restart thresholds,
allowances, calendars, close-window guards, Paper controls, risk or execution.
No production service was restarted or modified.

## Reproduction and verification

The existing guarded runner was copied to the lane's evidence area with only
its disposable output root changed. Network, subprocess, production-state and
write guards remained enabled; no allowance was activated.

- Baseline: all 48 existing `tests.platform.test_imp_keeper` tests passed,
  zero failures/errors/skips/guard denials, 10.724 seconds.
- RED: three new tests, seven failing subcases, zero errors/skips/guard
  denials, 0.143 seconds. Each failure retains the missing-package stack at
  the original `store_verifying()` import before store resolution.
- GREEN: all 51 keeper tests passed, zero failures/errors/skips/guard denials,
  11.750 seconds.

The new tests clear previously loaded foundation modules and remove source
package paths for each call, reproducing the direct script's cold import
state without a child process. They read real disposable receipt sidecars for
both state and split stream stores. They also cover missing/malformed config,
a missing state-directory key, and missing/stale verification status. No
production path, database, process, port or provider is used by these fixtures.

Receipts are retained under
`D:\IMP\continuation-20261103\lane03\disposable\results\` as
`keeper-import-baseline.json`, `keeper-import-red.json` and
`keeper-import-green.json`. The complete keeper file is the tested scope;
this is not full-platform canonical release validation. Collection-hours
resource restrictions remain in force. The coordinator owns integration,
additional release checks and any future deployment decision.
