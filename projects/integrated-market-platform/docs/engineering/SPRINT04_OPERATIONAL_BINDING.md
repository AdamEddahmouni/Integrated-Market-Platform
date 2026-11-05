# Sprint 04 isolated operational binding

Status: isolated development; no production activation or canonical acceptance.

The versioned successors are `tools/release_candidate/sprint04_v1/deploy_chain.py`
and `resume_paper.py`. The installed November 3 scripts are preserved. The
successors use the existing `controlled_release` controller and `apply_release`
installer. There is no second controller, installer, Paper pause, or arming path.

## Supported execution boundary

This version supports an explicitly marked disposable root and single-threaded
file-backed service simulation. It deliberately has no production defaults,
ports, task names, Windows service commands, or activation switch. Simulation
resource and service observations are labeled fixture evidence; they cannot
establish live resource or operational readiness.

The root marker must name its resolved absolute directory. Configuration,
application, package, store, receipt, hold, undo and evidence paths are contained
there. Installed production source, collector, state and runtime paths are
forbidden. Collector manifests are passed explicitly to the installer; neither
an inherited environment override nor installer auto-discovery can select an
external restoration destination.

## Admission and mutation

The keeper's OS byte-lock primitive provides exclusive release ownership for
deploy, recovery and resume. Its owner identity is durable. The existing nine
preflight gates remain authoritative. The candidate manifest and every payload
are checked before shutdown. The schema admission additionally matches actual
store and reader versions. This successor only admits the approved schema-
preserving, no-DDL, no-migration scope; other declarations fail before mutation.

After PREPARED, `OPERATIONAL.json` binds the plan, owner, starting build and
checkpoint to the journal release identity. Quiescence must be observed, not
merely acknowledged. Hold, receipts, owner, ledger, working orders, resources,
schema and packages are rechecked before mutation. The existing installer
writes durable undo records and apply/rollback markers. Installed source/build
identity and financial reconstruction must verify before commit. Paper remains
stopped; deployment never resumes it.

Financial checkpoints use a fresh target-only application module graph, with
all prior application modules removed temporarily and restored afterward.
Every loaded application origin and source hash is recorded. A unique empty
bytecode-cache prefix prevents stale timestamp caches from substituting older
code. This in-process isolation contract is restricted to the supported single-
threaded offline adapter; a future concurrent/live binding needs its own review.

## Recovery and keeper

An apply or rollback marker blocks affected service starts. An unfinished or
malformed journal also blocks starts; VERIFIED and RECOVERY_CHECKED permit
service recovery but forbid Paper resume. Missing journal plus durable history
or binding evidence is unresolved, including when journal support cannot import.
No release evidence preserves normal keeper emergency recovery behavior.

The owner recovery successor authenticates the durable checkpoint and plan.
Both PREPARED abandonment and source rollback compare financial state before
clearing the unresolved journal. Financial mismatch leaves FAILED_UNCERTAIN,
with services withheld. Source restoration never rewrites financial history.
Completed package rollbacks are skipped on repetition.

## Separate Paper resume

Resume requires a matching committed release, authenticated checkpoint,
completed installer records, installed inventory/build identity, current hold,
receipts, per-stream readiness, financial parity, keeper supervision, authorized
account/policy and preserved Paper arming. Readiness alone writes no RUNNING
state. Activation additionally requires `ARM_PAPER_ONLY_AUTOMATION`.

Mandatory observations are reread after hashing and evidence writes. The
simulated machine accepts activation only if its entire observed document is
still identical, so disarming or changing policy before mutation refuses.

## Packaging and evidence

`sprint04_v1/package.py` stages a hashed dependency toolchain with source
revision, content-bound build identity, compatibility declaration and runtime
dependency contract. Missing/corrupt bundle dependencies fail closed. Existing
C2/C3 packages lack the Sprint 04 journal/schema contract and are not rebuilt.

Machine-specific reports, guard receipts, process-interruption evidence and
preservation hashes live at
`D:\IMP\option-a-continuity-20261104\sprint04\integration-v1\`.
The historical Sprint 04 reports remain historical evidence. Canonical FULL
acceptance, any sealed-profile amendment, hold lifting and production activation
remain separate from isolated integration verification.
