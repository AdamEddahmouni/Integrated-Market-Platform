"""The durable record of one planned release on an application tree (Sprint 04, REL-14). Owner-run release steps
write it; the keeper and the resume step only read it.

  release_journal.py inspect --target <application folder>

A release moves through these phases, each written (atomically, flushed to disk) before the step it names starts
mutating anything::

  PREPARED -> INSTALLING -> FILES_APPLIED -> VERIFIED -> RECOVERY_CHECKED -> COMMITTED
  any non-terminal phase -> ROLLBACK_REQUIRED -> ROLLED_BACK | FAILED_UNCERTAIN
  PREPARED -> ABANDONED            (stopped before the first source write)

``<target>/.local/release/JOURNAL.json`` holds the current release; every transition is also appended to
``journal-history.jsonl`` beside it. apply_release.py adds ``APPLY-IN-PROGRESS.json`` there for the length of one
package apply, so even an apply run by hand outside this journal is visible as unfinished.

``inspect`` is read-only and cheap (two small JSON files, no tree hashing): the keeper calls it before it starts the
collector or the platform. It answers two questions:

* may services start? Only with no release pending, or when the tree is known: VERIFIED, RECOVERY_CHECKED and
  COMMITTED name the release's revision, ROLLED_BACK and ABANDONED the revision before it, and BUILD-IDENTITY.json
  must say the same. Every other phase (a release killed mid-install, a rollback that did not finish) withholds
  starts until the owner resolves it. With no journal at all nothing changes: emergency recovery stays as it was;
  nor after a finished release whose tree was later changed outside the journal (``SUPERSEDED_OUTSIDE_JOURNAL``).
* may Paper resume? Only after a finished release whose identity still matches (or with no release pending).

A journal cannot authorize another build: every transition names the release id it belongs to and the phase it
expects, a new release cannot begin while one is unfinished, and the revisions and package manifests are fixed when
the release is prepared.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

SCHEMA = 'imp-release-journal/1'
JOURNAL = 'JOURNAL.json'
HISTORY = 'journal-history.jsonl'
APPLY_MARKER = 'APPLY-IN-PROGRESS.json'
IDENTITY = 'BUILD-IDENTITY.json'

PREPARED, INSTALLING, FILES_APPLIED, VERIFIED = 'PREPARED', 'INSTALLING', 'FILES_APPLIED', 'VERIFIED'
RECOVERY_CHECKED, COMMITTED = 'RECOVERY_CHECKED', 'COMMITTED'
ROLLBACK_REQUIRED, ROLLED_BACK, FAILED_UNCERTAIN, ABANDONED = 'ROLLBACK_REQUIRED', 'ROLLED_BACK', 'FAILED_UNCERTAIN', 'ABANDONED'

TRANSITIONS = {
    PREPARED: {INSTALLING, ABANDONED, ROLLBACK_REQUIRED},
    INSTALLING: {FILES_APPLIED, ROLLBACK_REQUIRED},
    FILES_APPLIED: {VERIFIED, ROLLBACK_REQUIRED},
    VERIFIED: {RECOVERY_CHECKED, ROLLBACK_REQUIRED},
    RECOVERY_CHECKED: {COMMITTED, ROLLBACK_REQUIRED},
    ROLLBACK_REQUIRED: {ROLLED_BACK, FAILED_UNCERTAIN},
    # The owner's separately approved recovery may record that it restored the tree; nothing else leaves it.
    FAILED_UNCERTAIN: {ROLLED_BACK},
    COMMITTED: set(), ROLLED_BACK: set(), ABANDONED: set(),
}
TERMINAL = frozenset({COMMITTED, ROLLED_BACK, ABANDONED})
SUPERSEDED = 'SUPERSEDED_OUTSIDE_JOURNAL'  # an inspect status, not a phase
# The revision BUILD-IDENTITY.json must name before services may start in each phase; phases not listed withhold.
SERVICE_REVISION = {VERIFIED: 'to_revision', RECOVERY_CHECKED: 'to_revision', COMMITTED: 'to_revision',
                    ROLLED_BACK: 'from_revision', ABANDONED: 'from_revision'}
_HEX40 = frozenset('0123456789abcdef')


class JournalError(RuntimeError):
    """A refused journal operation; the message is the reason code."""


def release_dir(target: Path) -> Path:
    return Path(target) / '.local' / 'release'


def journal_path(target: Path) -> Path:
    return release_dir(target) / JOURNAL


def apply_marker_path(target: Path) -> Path:
    return release_dir(target) / APPLY_MARKER


def _stamp() -> str:
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def durable_write(path: Path, body: dict[str, Any]) -> None:
    """Write a temporary file, flush it to disk, then replace: a reader sees the old record or the new one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f'{path.name}.{os.getpid()}.tmp')
    try:
        with open(temporary, 'w', encoding='utf-8') as handle:
            handle.write(json.dumps(body, indent=1, sort_keys=True) + '\n')
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _append_history(target: Path, entry: dict[str, Any]) -> None:
    path = release_dir(target) / HISTORY
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'a', encoding='utf-8') as handle:
        handle.write(json.dumps(entry, sort_keys=True) + '\n')
        handle.flush()
        os.fsync(handle.fileno())


def _read(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    if not path.exists():
        return None, None
    try:
        body = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None, 'JOURNAL_UNREADABLE'
    if not isinstance(body, dict):
        return None, 'JOURNAL_UNREADABLE'
    return body, None


def journal_problem(body: dict[str, Any]) -> str | None:
    """None for a well-formed journal, else why it cannot be trusted."""
    if body.get('schema') != SCHEMA:
        return 'JOURNAL_SCHEMA_UNKNOWN'
    if body.get('phase') not in TRANSITIONS:
        return 'JOURNAL_PHASE_UNKNOWN'
    for key in ('from_revision', 'to_revision'):
        value = body.get(key)
        if not isinstance(value, str) or len(value) != 40 or not set(value) <= _HEX40:
            return f'JOURNAL_{key.upper()}_INVALID'
    if not isinstance(body.get('release_id'), str) or not body['release_id']:
        return 'JOURNAL_RELEASE_ID_MISSING'
    packages = body.get('packages')
    if not isinstance(packages, list) or not packages:
        return 'JOURNAL_PACKAGES_MISSING'
    for package in packages:
        if not isinstance(package, dict) or not all(isinstance(package.get(k), str) and package.get(k)
                                                    for k in ('name', 'commit', 'manifest_sha256', 'preimage_dir')):
            return 'JOURNAL_PACKAGE_INVALID'
    if packages[-1]['commit'] != body['to_revision']:
        return 'JOURNAL_REVISION_CHAIN_INCONSISTENT'
    if body.get('release_id') != release_id_for(body):
        return 'JOURNAL_RELEASE_ID_MISMATCH'
    return None


def release_id_for(body: dict[str, Any]) -> str:
    """Binds the id to what the release installs, so an edited journal no longer matches its own id."""
    material = json.dumps({'from': body.get('from_revision'), 'to': body.get('to_revision'), 'created': body.get('created_utc'),
                           'attempt': body.get('attempt'), 'preflight': body.get('preflight_sha256'),
                           'checkpoint': body.get('financial_checkpoint_sha256'),
                           'packages': [[p.get('name'), p.get('commit'), p.get('manifest_sha256'), p.get('preimage_dir')]
                                        for p in body.get('packages') or []]}, sort_keys=True)
    return 'REL-' + hashlib.sha256(material.encode('utf-8')).hexdigest()[:24]


def read_journal(target: Path) -> dict[str, Any] | None:
    body, problem = _read(journal_path(target))
    if problem:
        raise JournalError(problem)
    if body is not None:
        problem = journal_problem(body)
        if problem:
            raise JournalError(problem)
    return body


def begin(target: Path, *, from_revision: str, packages: list[dict[str, str]], preflight_sha256: str,
          financial_checkpoint_sha256: str, release: str) -> dict[str, Any]:
    """PREPARED, written before anything is stopped or copied. Refused while an earlier release is unfinished."""
    target = Path(target)
    if apply_marker_path(target).exists():
        raise JournalError('APPLY_IN_PROGRESS_MARKER_PRESENT')
    body, problem = _read(journal_path(target))
    if problem:
        raise JournalError(problem)
    if body is not None:
        problem = journal_problem(body)
        if problem:
            raise JournalError(problem)
        if body['phase'] not in TERMINAL:
            raise JournalError(f"RELEASE_UNFINISHED:{body['release_id']}:{body['phase']}")
    created = _stamp()
    journal = {'schema': SCHEMA, 'release': release, 'created_utc': created, 'from_revision': from_revision,
               'to_revision': packages[-1]['commit'] if packages else '', 'packages': [dict(p) for p in packages],
               'preflight_sha256': preflight_sha256, 'financial_checkpoint_sha256': financial_checkpoint_sha256,
               'attempt': os.urandom(8).hex(), 'phase': PREPARED, 'phases': [{'phase': PREPARED, 'at': created}]}
    journal['release_id'] = release_id_for(journal)
    problem = journal_problem(journal)
    if problem:
        raise JournalError(problem)
    if body is not None:
        _append_history(target, {'at': created, 'event': 'SUPERSEDED_TERMINAL', 'release_id': body['release_id'],
                                 'phase': body['phase']})
    durable_write(journal_path(target), journal)
    _append_history(target, {'at': created, 'event': 'PHASE', 'release_id': journal['release_id'], 'phase': PREPARED})
    return journal


def advance(target: Path, *, release_id: str, expected: str, phase: str, **detail: Any) -> dict[str, Any]:
    """Move the named release from ``expected`` to ``phase``; anything else (another release, a stale phase, a
    transition the table does not allow) is refused and nothing is written."""
    body = read_journal(target)
    if body is None:
        raise JournalError('NO_JOURNAL')
    if body['release_id'] != release_id:
        raise JournalError('JOURNAL_BELONGS_TO_ANOTHER_RELEASE')
    if body['phase'] != expected:
        raise JournalError(f"JOURNAL_PHASE_IS_{body['phase']}")
    if phase not in TRANSITIONS[expected]:
        raise JournalError(f'TRANSITION_NOT_ALLOWED:{expected}->{phase}')
    entry = {'phase': phase, 'at': _stamp(), **({'detail': detail} if detail else {})}
    body['phase'] = phase
    body['phases'] = list(body.get('phases') or []) + [entry]
    durable_write(journal_path(target), body)
    _append_history(Path(target), {'at': entry['at'], 'event': 'PHASE', 'release_id': release_id, 'phase': phase})
    return body


def _identity_revision(target: Path) -> str | None:
    try:
        body = json.loads((Path(target) / IDENTITY).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return body.get('source_revision') if isinstance(body, dict) else None


def inspect(target: Path) -> dict[str, Any]:
    """Read-only. ``may_start_services`` / ``may_resume_paper`` and the reason, for the keeper and the resume step."""
    target = Path(target)
    marker, marker_problem = _read(apply_marker_path(target))
    if marker is not None or marker_problem:
        return {'status': 'INCOMPLETE', 'reason': 'APPLY_IN_PROGRESS', 'phase': None,
                'apply': marker if marker is not None else {'problem': marker_problem},
                'may_start_services': False, 'may_resume_paper': False}
    body, problem = _read(journal_path(target))
    if body is None and problem is None:
        if any((release_dir(target) / name).exists() for name in (HISTORY, 'OPERATIONAL.json')):
            return {'status': 'INCOMPLETE', 'reason': 'RELEASE_JOURNAL_MISSING', 'phase': None,
                    'may_start_services': False, 'may_resume_paper': False}
        return {'status': 'NO_RELEASE', 'reason': None, 'phase': None, 'may_start_services': True, 'may_resume_paper': True}
    problem = problem or journal_problem(body)
    if problem:
        return {'status': 'MALFORMED', 'reason': problem, 'phase': None, 'may_start_services': False, 'may_resume_paper': False}
    phase, release_id = body['phase'], body['release_id']
    result = {'release_id': release_id, 'phase': phase, 'from_revision': body['from_revision'],
              'to_revision': body['to_revision'], 'may_start_services': False, 'may_resume_paper': False}
    wanted = SERVICE_REVISION.get(phase)
    if wanted is None:
        return {**result, 'status': 'INCOMPLETE', 'reason': f'RELEASE_{phase}'}
    installed = _identity_revision(target)
    if installed != body[wanted] and phase in TERMINAL:
        # A finished release followed by a change made outside the journal (an apply leaves its marker while it
        # runs, so this is a completed one): the journal no longer describes the tree. Starts are what they were
        # before release journals; Paper resume waits for the owner.
        return {**result, 'status': SUPERSEDED, 'reason': f'BUILD_IDENTITY_IS_{installed}_AFTER_{phase}',
                'installed_revision': installed, 'may_start_services': True}
    if installed != body[wanted]:
        return {**result, 'status': 'IDENTITY_CONFLICT', 'reason': f'BUILD_IDENTITY_IS_{installed}_NOT_{wanted.upper()}',
                'installed_revision': installed}
    result.update(installed_revision=installed, may_start_services=True)
    if phase in TERMINAL:
        return {**result, 'status': phase, 'reason': None, 'may_resume_paper': True}
    return {**result, 'status': 'AWAITING_COMMIT', 'reason': f'RELEASE_{phase}'}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=('inspect',))
    parser.add_argument('--target', type=Path, required=True)
    args = parser.parse_args(argv)
    result = inspect(args.target.resolve())
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0 if result['may_start_services'] else 1


if __name__ == '__main__':
    sys.exit(main())
