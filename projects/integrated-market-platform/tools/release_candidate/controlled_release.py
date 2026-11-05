"""The planned-release sequence of deploy_chain.py with the Sprint 04 guarantees, behind an operations interface so it
can be rehearsed on disposable trees (Sprint 04: REL-7, REL-9, REL-13, REL-14 and resources, integrated).

The order is deploy_chain.py's, unchanged: preflight on the paused account, stop the keeper, collector and platform,
apply the packages in order, verify the identity, bring services back through the keeper, check, and leave Paper
STOPPED for resume_paper.py. What this adds:

1. ``preflight``: every release_preflight gate on the paused account, including a complete financial checkpoint.
   REFUSED changes nothing and writes no journal.
2. ``PREPARED`` is written before anything is stopped. After the stop, the checkpoint is taken again and must be
   EXACT (the ledger did not move between preflight and stop), and the receipt and resource gates are re-checked
   with services down, immediately before the first source write (no time-of-check gap across the stop).
3. ``INSTALLING`` -> each package verified then applied -> ``FILES_APPLIED`` -> BUILD-IDENTITY ``MATCH`` naming the
   final revision -> ``VERIFIED`` (the keeper may now start this tree) -> services up -> the post-start checkpoint
   (replayed by the new build) compared with the stopped one: EXACT or explained -> ``RECOVERY_CHECKED`` ->
   ``COMMITTED``. Only then may Paper resume.
4. Any failure after the first source write: ``ROLLBACK_REQUIRED``, services stopped, each applied package checked
   with apply_release.rollback_eligibility and rolled back in reverse; the tree verified as the serving revision ->
   ``ROLLED_BACK`` -> services up on the old build. A rollback that is not established safe, or that does not verify,
   ends in ``FAILED_UNCERTAIN``: nothing more is done automatically, services stay withheld by the keeper and the
   account and evidence are preserved for a separately approved recovery.

``recover`` resumes an interrupted release from its journal and is safe to run repeatedly: a finished journal is a
no-op, an unfinished install is rolled back the same way, and a rollback interrupted part-way is completed.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Protocol

from tools.release_candidate import financial_checkpoint, release_journal, release_preflight
from tools.release_candidate import apply_release

J = release_journal


class ReleaseStop(Exception):
    """A step that must stop the release; the message is the reason code."""


class Operations(Protocol):
    """Everything that touches the machine. deploy_chain.py binds the production one; rehearsals bind fakes."""

    def paper_summary(self) -> dict[str, Any]: ...
    def checkpoint(self, label: str) -> dict[str, Any]: ...
    def preflight_gates(self, *, checkpoint: dict[str, Any], paper: dict[str, Any]) -> dict[str, dict[str, Any]]: ...
    def recheck_gates(self) -> dict[str, dict[str, Any]]: ...
    def shutdown(self) -> None: ...
    def bring_up(self) -> None: ...
    def services_stopped(self) -> bool: ...
    def verify_package(self, package: dict[str, Any]) -> list[str]: ...
    def apply_package(self, package: dict[str, Any]) -> dict[str, Any]: ...
    def rollback_eligibility(self, package: dict[str, Any]) -> dict[str, Any]: ...
    def rollback_package(self, package: dict[str, Any]) -> dict[str, Any]: ...
    def build_verify(self) -> dict[str, Any]: ...
    def save(self, name: str, body: Any) -> None: ...


def _applied(package: dict[str, Any]) -> bool:
    return (Path(package['preimage_dir']) / apply_release.RECORD).is_file()


def _rolled_back(package: dict[str, Any]) -> bool:
    """apply_release.rollback verified the tree as this package's pre-release tree (an interrupted chain rollback
    resumes with the packages not yet undone instead of re-undoing them over a partly restored tree)."""
    return (Path(package['preimage_dir']) / apply_release.ROLLED_BACK_RECORD).is_file()


def run(target: Path, ops: Operations, *, plan: dict[str, Any]) -> dict[str, Any]:
    """One planned release. ``plan``: release, from_revision, account_id, policy_id, packages [{name, commit,
    manifest_sha256, preimage_dir, ...}]. Returns the outcome; the journal and ``ops.save`` hold the evidence."""
    target = Path(target)
    packages = plan['packages']
    status = J.inspect(target)
    if status['status'] not in ('NO_RELEASE', J.COMMITTED, J.ROLLED_BACK, J.ABANDONED, J.SUPERSEDED):  # candidate gate checks the tree
        ops.save('00-refused.json', {'refused': 'RELEASE_STATE_NOT_CLEAN', 'journal': status})
        return {'outcome': 'REFUSED', 'reason': 'RELEASE_STATE_NOT_CLEAN', 'journal': status}
    if any(Path(p['preimage_dir']).exists() for p in packages):
        return {'outcome': 'REFUSED', 'reason': 'PREIMAGE_EXISTS'}
    paper = ops.paper_summary()
    before = ops.checkpoint('00-before')
    gates = ops.preflight_gates(checkpoint=before, paper=paper)
    decision = release_preflight.evaluate(gates)
    ops.save('00-preflight.json', decision)
    if decision['decision'] != 'GO':
        return {'outcome': 'REFUSED', 'reason': 'PREFLIGHT', 'failed': decision['failed'], 'problems': decision['problems']}
    journal = J.begin(target, from_revision=plan['from_revision'], release=plan['release'],
                      packages=[{k: str(p[k]) for k in ('name', 'commit', 'manifest_sha256', 'preimage_dir')} for p in packages],
                      preflight_sha256=decision['sha256'], financial_checkpoint_sha256=before['checkpoint_sha256'])
    rid = journal['release_id']
    ops.save('01-journal-prepared.json', journal)
    try:
        ops.shutdown()
        stopped = ops.checkpoint('10-stopped')
        moved = financial_checkpoint.compare(before, stopped)
        ops.save('10-parity-preflight-to-stopped.json', moved)
        if moved['classification'] != 'EXACT':
            raise ReleaseStop(f"LEDGER_MOVED_BEFORE_INSTALL:{moved['classification']}")
        recheck = ops.recheck_gates()
        ops.save('11-recheck.json', recheck)
        failed = sorted(name for name, gate in recheck.items() if not gate.get('pass'))
        if failed:
            raise ReleaseStop('RECHECK_FAILED:' + ','.join(failed))
        if any(_applied(p) for p in packages):
            raise ReleaseStop('PREIMAGE_APPEARED')
        if not ops.services_stopped():
            raise ReleaseStop('SERVICES_NOT_STOPPED')
    except (ReleaseStop, Exception) as exc:  # noqa: BLE001 - nothing was written to the tree: abandon, bring back
        J.advance(target, release_id=rid, expected=J.PREPARED, phase=J.ABANDONED, reason=_reason(exc))
        _bring_back(ops)
        return {'outcome': 'ABANDONED', 'reason': _reason(exc), 'release_id': rid}
    J.advance(target, release_id=rid, expected=J.PREPARED, phase=J.INSTALLING)
    phase = J.INSTALLING
    try:
        for index, package in enumerate(packages):
            problems = ops.verify_package(package)
            if problems:
                raise ReleaseStop(f"VERIFY_FAILED_{package['name'].upper()}")
            result = ops.apply_package(package)
            ops.save(f"16-{index}-apply-{package['name']}.json", result)
            if not result.get('applied'):
                raise ReleaseStop(f"APPLY_FAILED_{package['name'].upper()}")
            identity = ops.build_verify()
            if identity.get('source_revision') != package['commit']:
                raise ReleaseStop(f"IDENTITY_NOT_WRITTEN_{package['name'].upper()}")
        J.advance(target, release_id=rid, expected=J.INSTALLING, phase=J.FILES_APPLIED)
        phase = J.FILES_APPLIED
        identity = ops.build_verify()
        ops.save('20-build-verify.json', identity)
        if identity.get('status') != 'MATCH' or identity.get('source_revision') != journal['to_revision']:
            raise ReleaseStop('BUILD_IDENTITY_NOT_VERIFIED')
        J.advance(target, release_id=rid, expected=J.FILES_APPLIED, phase=J.VERIFIED, build_id=identity.get('build_id'))
        phase = J.VERIFIED
        ops.bring_up()
        after = ops.checkpoint('40-after')
        parity = financial_checkpoint.compare(stopped, after)
        ops.save('40-parity-stopped-to-after.json', parity)
        if not parity['acceptable']:
            raise ReleaseStop(f"FINANCIAL_PARITY:{parity['classification']}")
        paper_after = ops.paper_summary()
        if paper_after.get('desired_state') != 'STOPPED' or paper_after.get('policy_id') != plan['policy_id']:
            raise ReleaseStop('PAPER_STATE_CHANGED_AFTER_START')
        J.advance(target, release_id=rid, expected=J.VERIFIED, phase=J.RECOVERY_CHECKED, parity=parity['classification'],
                  after_checkpoint_sha256=after['checkpoint_sha256'])
        phase = J.RECOVERY_CHECKED
        J.advance(target, release_id=rid, expected=J.RECOVERY_CHECKED, phase=J.COMMITTED)
    except (ReleaseStop, Exception) as exc:  # noqa: BLE001 - every failure after the first write goes to rollback
        J.advance(target, release_id=rid, expected=phase, phase=J.ROLLBACK_REQUIRED, reason=_reason(exc))
        outcome = _roll_back(target, ops, rid, packages, plan, reference=stopped)
        return {**outcome, 'reason': _reason(exc), 'release_id': rid}
    return {'outcome': J.COMMITTED, 'release_id': rid, 'parity': parity['classification']}


def _reason(exc: BaseException) -> str:
    return str(exc) if isinstance(exc, ReleaseStop) else f'{type(exc).__name__}:{exc}'[:200]


def _bring_back(ops: Operations) -> None:
    try:
        ops.bring_up()
    except Exception as exc:  # noqa: BLE001 - recorded; the keeper's own recovery remains
        ops.save('92-bring-up-failed.json', {'reason': _reason(exc)})


def _roll_back(target: Path, ops: Operations, rid: str, packages: list[dict[str, Any]], plan: dict[str, Any],
               *, reference: dict[str, Any] | None) -> dict[str, Any]:
    """From ROLLBACK_REQUIRED: stop services, prove every applied package may roll back, roll back in reverse,
    verify the serving revision, then ROLLED_BACK and services back. Otherwise FAILED_UNCERTAIN, nothing more."""
    def uncertain(reason: str, **detail: Any) -> dict[str, Any]:
        J.advance(target, release_id=rid, expected=J.ROLLBACK_REQUIRED, phase=J.FAILED_UNCERTAIN, reason=reason)
        ops.save('93-failed-uncertain.json', {'reason': reason, **detail})
        return {'outcome': J.FAILED_UNCERTAIN, 'rollback_reason': reason, **detail}

    try:
        if not ops.services_stopped():
            ops.shutdown()
        stopped = ops.services_stopped()
    except Exception as exc:  # noqa: BLE001
        return uncertain('SERVICES_NOT_STOPPED_FOR_ROLLBACK', error=_reason(exc))
    if not stopped:
        return uncertain('SERVICES_NOT_STOPPED_FOR_ROLLBACK')
    applied = [p for p in packages if _applied(p)]
    pending = [p for p in applied if not _rolled_back(p)]
    eligibility = {p['name']: ops.rollback_eligibility(p) for p in pending}
    ops.save('90-rollback-eligibility.json', eligibility)
    refused = {name: e for name, e in eligibility.items() if not e.get('eligible')}
    if refused:
        return uncertain('ROLLBACK_NOT_ESTABLISHED_SAFE',
                         refused={name: [e.get('classification'), *e.get('reasons', [])] for name, e in refused.items()})
    for package in reversed(pending):
        result = ops.rollback_package(package)
        ops.save(f"91-rollback-{package['name']}.json", result)
        if not result.get('tree_matches_pre_release_manifest'):
            return uncertain('ROLLBACK_DID_NOT_RESTORE_THE_TREE', package=package['name'], problems=result.get('problems'))
    identity = ops.build_verify()
    ops.save('91-build-verify-after-rollback.json', identity)
    if identity.get('status') != 'MATCH' or identity.get('source_revision') != plan['from_revision']:
        return uncertain('SERVING_IDENTITY_NOT_RESTORED', identity=identity)
    parity = None
    if reference is not None:
        parity = financial_checkpoint.compare(reference, ops.checkpoint('95-after-rollback'))
        ops.save('95-parity-after-rollback.json', parity)
        if not parity['acceptable']:
            return uncertain('FINANCIAL_PARITY_AFTER_ROLLBACK', parity=parity['classification'])
    J.advance(target, release_id=rid, expected=J.ROLLBACK_REQUIRED, phase=J.ROLLED_BACK,
              packages=[p['name'] for p in applied])
    _bring_back(ops)
    return {'outcome': J.ROLLED_BACK, 'rolled_back': [p['name'] for p in applied],
            'parity': None if parity is None else parity['classification']}


def recover(target: Path, ops: Operations, *, plan: dict[str, Any], reference: dict[str, Any] | None = None) -> dict[str, Any]:
    """Owner-run after an interruption. Idempotent: a second run on the result changes nothing."""
    target = Path(target)
    status = J.inspect(target)
    if status['status'] in ('NO_RELEASE', J.COMMITTED, J.ROLLED_BACK, J.ABANDONED, J.SUPERSEDED):
        return {'outcome': 'NOTHING_TO_RECOVER', 'journal': status}
    try:
        body = J.read_journal(target)
    except J.JournalError as exc:
        return {'outcome': 'OWNER_REQUIRED', 'journal': status, 'reason': str(exc)}
    if body is None or body['phase'] in J.TERMINAL:
        # An apply marker with no unfinished journal (an apply run by hand), or a tree that is not what a finished
        # release says: not this tool's to repair.
        return {'outcome': 'OWNER_REQUIRED', 'journal': status, 'reason': status.get('reason') or status['status']}
    if body['phase'] == J.FAILED_UNCERTAIN:
        return {'outcome': 'OWNER_REQUIRED', 'journal': status, 'reason': 'FAILED_UNCERTAIN'}
    rid, packages = body['release_id'], body['packages']
    if [p['commit'] for p in plan['packages']] != [p['commit'] for p in packages]:
        return {'outcome': 'OWNER_REQUIRED', 'reason': 'PLAN_DOES_NOT_MATCH_THE_JOURNAL'}
    packages = [{**p, **{k: v for k, v in q.items() if k not in p}} for p, q in zip(packages, plan['packages'])]
    if body['phase'] == J.PREPARED:
        if any(_applied(p) for p in packages) or J.apply_marker_path(target).exists():
            J.advance(target, release_id=rid, expected=J.PREPARED, phase=J.ROLLBACK_REQUIRED, reason='RECOVERED_FROM_PREPARED')
        else:
            if reference is not None:
                parity = financial_checkpoint.compare(reference, ops.checkpoint('94-prepared-recovery'))
                ops.save('94-prepared-recovery-parity.json', parity)
                if not parity['acceptable']:
                    J.advance(target, release_id=rid, expected=J.PREPARED, phase=J.ROLLBACK_REQUIRED,
                              reason='PREPARED_RECOVERY_FINANCIAL_MISMATCH')
                    return {**_roll_back(target, ops, rid, packages, {'from_revision': body['from_revision']},
                                        reference=reference), 'release_id': rid}
            J.advance(target, release_id=rid, expected=J.PREPARED, phase=J.ABANDONED, reason='RECOVERED_NOTHING_APPLIED')
            _bring_back(ops)
            return {'outcome': J.ABANDONED, 'release_id': rid}
    elif body['phase'] != J.ROLLBACK_REQUIRED:
        J.advance(target, release_id=rid, expected=body['phase'], phase=J.ROLLBACK_REQUIRED, reason=f"RECOVERED_FROM_{body['phase']}")
    return {**_roll_back(target, ops, rid, packages, {'from_revision': body['from_revision']}, reference=reference), 'release_id': rid}


def resume_gate(target: Path, *, readiness: dict[str, Any], parity: dict[str, Any] | None) -> dict[str, Any]:
    """resume_paper.py's Sprint 04 gates: the release is committed (or none is pending), every required stream is
    ready, and the account is unchanged since the release's own checkpoint."""
    status = J.inspect(target)
    problems = []
    if not status['may_resume_paper']:
        problems.append(f"RELEASE_NOT_COMMITTED:{status['status']}:{status.get('reason')}")
    if not readiness.get('pass'):
        problems.extend(f'STREAM:{p}' for p in readiness.get('problems', []))
    if parity is None or not parity.get('acceptable'):
        problems.append(f"FINANCIAL_PARITY:{None if parity is None else parity.get('classification')}")
    return {'pass': not problems, 'problems': problems, 'journal': status}


def main(argv: list[str] | None = None) -> int:
    """``inspect`` only; run and recover are driven by the operator script that binds the production operations."""
    import argparse

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=('inspect',))
    parser.add_argument('--target', type=Path, required=True)
    args = parser.parse_args(argv)
    print(json.dumps(J.inspect(args.target.resolve()), indent=1, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
