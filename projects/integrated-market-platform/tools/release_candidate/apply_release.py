"""Verify, apply or roll back the release delta on an application tree. Owner-run; nothing here runs by itself.

  apply_release.py verify   --target <application folder>
  apply_release.py apply    --target <application folder> --preimage-dir <new folder> [--state-db <store>]
  apply_release.py rollback --target <application folder> --preimage-dir <the folder apply wrote> --state-db <store>
                            [--migration-evidence <migrate_state.py output>]

verify reads only. apply first checks every pre-image and every preserved file against RC_MANIFEST.json, refuses
while a Python process is running from the target, saves each file it will replace, then copies the delta and
verifies the result. When the collector's RELEASE_MANIFEST.json lists a replaced file, apply updates that hash
only after the installed bytes match the release and the manifest still named the pre-image. It does not add
files the collector was not already checking. rollback restores the saved manifest bytes with the saved sources.
Neither touches a database: source rollback alone does not undo a schema
migration (see DEPLOYMENT_DECISION_PACKAGE.md). The same functions are exercised by rehearsal/deploy_rehearsal.py.

Sprint 04 (REL-14, REL-9):
* every APPLIED.json write is flushed to disk before the tree changes, and ``<target>/.local/release/
  APPLY-IN-PROGRESS.json`` names the apply from before the first source write until it finished, so an apply killed
  part-way is visible to the keeper (release_journal.inspect) even when it was run by hand;
* with ``--state-db`` apply records the store's schema version (read-only) and the reader versions of the tree
  before and after, and rollback is refused unless ``rollback_eligibility`` establishes that the pre-release build
  can still read the store (``rollback --state-db`` is required). An incompatible or unknown schema is never
  downgraded here: restoring the backup is a separately approved procedure (backup_state.py restore);
* rollback first checks the undo record itself: every saved pre-image must be present and equal the manifest's
  serving pre-image hash, or nothing is restored.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

RC = Path(os.environ.get('RC_DIR') or Path(__file__).resolve().parent)  # RC_DIR: a package built into another folder
RECORD = 'APPLIED.json'
# The identity writer ships in tools/release, or next to this file in a package built into another folder.
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / 'release')]
try:
    import write_build_identity  # noqa: E402
except ImportError:  # an older package: the apply still works and its record says no identity was written
    write_build_identity = None
import release_journal  # noqa: E402  (ships beside this file from Sprint 04 on)
IDENTITY = 'BUILD-IDENTITY.json'
ROLLED_BACK_RECORD = 'ROLLED_BACK.json'  # beside RECORD once rollback has verified the pre-release tree
SCHEMA_SOURCE = 'src/market_platform_foundation/local_state/schema.py'
_SCHEMA_CONSTANT = re.compile(r'^SCHEMA_VERSION\s*=\s*(\d+)\s*$', re.MULTILINE)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def _save_record(preimage_dir, record):
    release_journal.durable_write(preimage_dir / RECORD, record)


def _save_preimage(source, saved):
    """A pre-image is on disk before the record names it: a power cut cannot leave a record pointing at lost bytes."""
    saved.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, saved)
    with open(saved, 'rb+') as handle:
        os.fsync(handle.fileno())


def reader_schema_version(source_file):
    """The ``SCHEMA_VERSION`` a build's LocalStateConnection accepts at most (it refuses a newer store with
    UNKNOWN_NEWER_SCHEMA), read from that build's own schema.py; None when it cannot be read."""
    try:
        found = _SCHEMA_CONSTANT.findall(Path(source_file).read_text(encoding='utf-8'))
    except OSError:
        return None
    return int(found[0]) if len(found) == 1 else None


def store_schema(database):
    """Read-only: the store's schema version and its schema_meta rows, or the reason they are unknown."""
    if database is None:
        return {'version': None, 'meta_rows': None, 'problem': 'STATE_DB_NOT_GIVEN'}
    database = Path(database)
    if not database.is_file():
        return {'version': None, 'meta_rows': None, 'problem': 'STATE_DB_MISSING'}
    try:
        with closing(sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True, timeout=10)) as conn:
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_meta'").fetchone() is None:
                return {'version': None, 'meta_rows': None, 'problem': 'SCHEMA_META_MISSING'}
            rows = [list(row) for row in conn.execute('SELECT schema_version, applied_at FROM schema_meta ORDER BY schema_version')]
    except sqlite3.Error as exc:
        return {'version': None, 'meta_rows': None, 'problem': f'STATE_DB_UNREADABLE:{type(exc).__name__}'}
    versions = [row[0] for row in rows if isinstance(row[0], int)]
    if not versions or len(versions) != len(rows):
        return {'version': None, 'meta_rows': rows, 'problem': 'SCHEMA_VERSION_UNREADABLE'}
    return {'version': max(versions), 'meta_rows': rows, 'problem': None}


def schema_evidence(target, manifest, state_db, rc=RC):
    """What a rollback needs to know later, observed before the first write: the store's version and both readers."""
    in_delta = any(item['path'].replace('\\', '/') == SCHEMA_SOURCE for item in manifest['files'])
    observed = store_schema(state_db)
    return {'state_db': None if state_db is None else str(state_db), 'store_version_at_apply': observed['version'],
            'store_meta_rows_at_apply': observed['meta_rows'], 'store_problem_at_apply': observed['problem'],
            'pre_release_reader_version': reader_schema_version(target / SCHEMA_SOURCE),
            'release_reader_version': reader_schema_version((rc / 'delta' / SCHEMA_SOURCE) if in_delta else (target / SCHEMA_SOURCE))}


def read_record(preimage_dir):
    try:
        record = json.loads((Path(preimage_dir) / RECORD).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return record if isinstance(record, dict) else None


def undo_problems(preimage_dir, manifest, record=None):
    """Why the saved pre-images cannot be trusted to restore the tree; empty when every one is present and exact."""
    record = read_record(preimage_dir) if record is None else record
    if record is None:
        return ['UNDO_RECORD_UNREADABLE']
    if record.get('release') != manifest['release'] or record.get('commit') != manifest['commit']:
        return ['UNDO_RECORD_FOR_ANOTHER_RELEASE']
    if not isinstance(record.get('replaced'), list) or not isinstance(record.get('added'), list):
        return ['UNDO_RECORD_INCOMPLETE']
    by_path = {item['path']: item for item in manifest['files']}
    problems = []
    for path in record['replaced']:
        item = by_path.get(path)
        if item is None:
            problems.append(f'UNDO_RECORD_NAMES_UNLISTED_FILE {path}')
        elif sha(Path(preimage_dir) / 'files' / path) != item['serving_preimage_sha256']:
            problems.append(f'UNDO_PREIMAGE_MISSING_OR_CHANGED {path}')
    for path in record['added']:
        if path not in by_path:
            problems.append(f'UNDO_RECORD_NAMES_UNLISTED_FILE {path}')
    identity = record.get('identity')
    if isinstance(identity, dict) and identity.get('preexisting') and not (Path(preimage_dir) / 'files' / IDENTITY).is_file():
        problems.append('UNDO_IDENTITY_PREIMAGE_MISSING')
    collector = record.get('collector_manifest')
    if isinstance(collector, dict) and not (Path(preimage_dir) / 'collector' / 'RELEASE_MANIFEST.json').is_file():
        problems.append('UNDO_COLLECTOR_MANIFEST_PREIMAGE_MISSING')
    return problems


def rollback_eligibility(target, preimage_dir, manifest, state_db, *, migration_evidence=None):
    """Whether source rollback leaves a store the pre-release build can read (REL-9). Read-only.

    Authority: the manifest's reviewed ``schema_compatibility`` declaration, the schema evidence apply recorded,
    the store's schema now, and the pre-release build's own SCHEMA_VERSION (its connection refuses anything newer).
    Every gap in that evidence refuses; nothing is migrated, downgraded or rewritten to make it pass.
    """
    def refused(classification, *reasons):
        return {'eligible': False, 'classification': classification, 'reasons': list(reasons), 'evidence': evidence}

    evidence = {'manifest_declaration': manifest.get('schema_compatibility'), 'store_now': None, 'recorded': None}
    record = read_record(preimage_dir)
    problems = undo_problems(preimage_dir, manifest, record)
    if problems:
        return refused('UNDO_RECORD_INVALID', *problems)
    recorded = record.get('schema')
    evidence['recorded'] = recorded
    declaration = manifest.get('schema_compatibility')
    if not isinstance(declaration, dict):
        return refused('SCHEMA_EVIDENCE_MISSING', 'MANIFEST_HAS_NO_SCHEMA_COMPATIBILITY_DECLARATION')
    fields = ('store_schema_before', 'store_schema_after', 'ddl', 'migrations', 'older_reader_compatible')
    if (not all(key in declaration for key in fields)
            or not all(isinstance(declaration[key], int) and not isinstance(declaration[key], bool)
                       for key in ('store_schema_before', 'store_schema_after'))
            or not isinstance(declaration['ddl'], bool) or not isinstance(declaration['older_reader_compatible'], bool)
            or not isinstance(declaration['migrations'], list)):
        return refused('INCONSISTENT_MANIFEST', 'SCHEMA_COMPATIBILITY_DECLARATION_INCOMPLETE')
    before, after = declaration['store_schema_before'], declaration['store_schema_after']
    if (before == after) != (not declaration['migrations']) or after < before:
        return refused('INCONSISTENT_MANIFEST', 'DECLARED_VERSIONS_AND_MIGRATIONS_DISAGREE')
    if not isinstance(recorded, dict):
        return refused('SCHEMA_EVIDENCE_MISSING', 'APPLY_RECORDED_NO_SCHEMA_EVIDENCE')
    at_apply, old_reader = recorded.get('store_version_at_apply'), recorded.get('pre_release_reader_version')
    new_reader = recorded.get('release_reader_version')
    if at_apply is None:
        return refused('UNKNOWN_SCHEMA_IDENTITY', f"STORE_SCHEMA_AT_APPLY_UNKNOWN:{recorded.get('store_problem_at_apply')}")
    if old_reader is None or new_reader is None:
        return refused('UNKNOWN_SCHEMA_IDENTITY', 'READER_SCHEMA_VERSION_UNKNOWN')
    if at_apply != before:
        return refused('INCONSISTENT_MANIFEST', f'MANIFEST_DECLARES_STORE_{before}_BUT_STORE_WAS_{at_apply}')
    if after > new_reader:
        return refused('INCONSISTENT_MANIFEST', f'DECLARED_SCHEMA_{after}_NEWER_THAN_RELEASE_READER_{new_reader}')
    if migration_evidence is not None and migration_evidence.get('migrated') is not True:
        return refused('FAILED_MIGRATION', 'MIGRATION_EVIDENCE_DOES_NOT_SHOW_SUCCESS')
    now = store_schema(state_db)
    evidence['store_now'] = now
    if now['version'] is None:
        return refused('UNKNOWN_SCHEMA_IDENTITY', f"STORE_SCHEMA_NOW_UNKNOWN:{now['problem']}")
    if now['version'] not in (before, after):
        return refused('PARTIAL_MIGRATION', f"STORE_SCHEMA_{now['version']}_IS_NEITHER_{before}_NOR_{after}")
    if now['version'] == at_apply and now['meta_rows'] != recorded.get('store_meta_rows_at_apply'):
        return refused('PARTIAL_MIGRATION', 'SCHEMA_META_CHANGED_WITHOUT_A_VERSION_CHANGE')
    if now['version'] > old_reader:
        return refused('OLDER_READER_REFUSES_NEWER_SCHEMA', f"STORE_SCHEMA_{now['version']}_PRE_RELEASE_READER_{old_reader}")
    if not declaration['older_reader_compatible']:
        return refused('INCOMPATIBLE_DECLARED', 'MANIFEST_DECLARES_RECORDS_UNREADABLE_BY_THE_PRE_RELEASE_BUILD')
    classification = ('NO_SCHEMA_CHANGE' if not declaration['ddl'] and before == after and not declaration.get('payload_additions')
                      else 'PAYLOAD_ADDITION_READER_COMPATIBLE' if not declaration['ddl']
                      else 'ADDITIVE_READER_COMPATIBLE')
    return {'eligible': True, 'classification': classification, 'reasons': [], 'evidence': evidence}


def discover_collector_manifest(target):
    """The collector's integrity file lives beside the application, not inside it.

    An explicit ``IMP_COLLECTOR_RELEASE_MANIFEST`` wins. Otherwise the portable
    layout ``<root>/collector/RELEASE_MANIFEST.json`` is used when that file exists.
    A tree with no collector manifest is a valid rehearsal target.
    """
    override = os.environ.get('IMP_COLLECTOR_RELEASE_MANIFEST', '')
    if override:
        return Path(override)
    candidate = target.parent.parent / 'collector' / 'RELEASE_MANIFEST.json'
    return candidate if candidate.is_file() else None


def load_collector_manifest(path):
    body = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if not isinstance(body, dict) or not isinstance(body.get('files'), dict) or not body['files']:
        raise RuntimeError('COLLECTOR_MANIFEST_UNREADABLE')
    record = body.get('release_applications', [])
    if not isinstance(record, list):
        raise RuntimeError('COLLECTOR_MANIFEST_RECORD_INVALID')
    return body


def collector_problems(target, manifest, manifest_path, entries=None):
    """A listed file may be replaced only when the manifest still names its current bytes.

    Files the collector does not list are its own concern and are not added here.
    """
    if manifest_path is None or not Path(manifest_path).is_file():
        return []
    try:
        files = load_collector_manifest(manifest_path)['files']
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError):
        return ['COLLECTOR_MANIFEST_UNREADABLE']
    problems = []
    for item in manifest['files'] if entries is None else entries:
        rel = item['path'].replace('\\', '/')
        if rel not in files:
            continue
        if files[rel] != sha(target / item['path']):
            problems.append(f"COLLECTOR_MANIFEST_DIVERGED {rel}")
    return problems


def load_manifest(rc=RC):
    return json.loads((rc / 'RC_MANIFEST.json').read_text(encoding='utf-8'))


def verify(target, manifest, collector_manifest=None):
    """Problems that must stop an apply: a changed pre-image, a changed preserved file, an unresolved conflict."""
    problems = [f"CONFLICT {item['path']}: {item['conflict']}" for item in manifest['conflicts']]
    for item in manifest['files']:
        if sha(target / item['path']) != item['serving_preimage_sha256']:
            problems.append(f"PREIMAGE_CHANGED {item['path']}")
    for item in manifest['preserve']:
        if sha(target / item['path']) != item['sha256']:
            problems.append(f"PRESERVED_FILE_CHANGED {item['path']}")
    path = discover_collector_manifest(target) if collector_manifest is None else collector_manifest
    problems.extend(collector_problems(target, manifest, path))
    return problems


def applied_state(target, manifest):
    return [item['path'] for item in manifest['files'] if sha(target / item['path']) != item['sha256']]


def running_from(target):
    """Python processes whose command line names the target tree (the serving backend, control service or a tool)."""
    inventory = subprocess.run(['powershell', '-NoProfile', '-Command',
                              "$ErrorActionPreference='Stop'; Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | "
                              "ForEach-Object { '{0}|{1}' -f $_.ProcessId, $_.CommandLine }"],
                             capture_output=True, text=True)
    listing = inventory.stdout.splitlines()
    if (inventory.returncode or inventory.stderr.strip()
            or any(not line.partition('|')[0].isdigit() or not line.partition('|')[1]
                   or not line.partition('|')[2].strip() for line in listing)):
        raise RuntimeError('PROCESS_INVENTORY_UNAVAILABLE')
    needle, own = str(target).lower(), str(os.getpid())  # this tool's own command line names the target
    return [line.partition('|')[2].strip()[:160] for line in listing
            if line.partition('|')[0] != own and needle.replace('/', '\\') in line.lower().replace('/', '\\')]


def _sync_collector_manifest(target, preimage_dir, manifest, manifest_path, record):
    """Point listed hashes at the bytes just installed, and keep every other entry.

    The previous manifest is saved byte for byte so rollback restores the same
    source/manifest pair. A file this release does not list is left alone, and a
    hash that already matches is not rewritten.
    """
    body = load_collector_manifest(manifest_path)
    updates = []
    for item in manifest['files']:
        rel = item['path'].replace('\\', '/')
        if rel not in body['files']:
            continue
        installed = sha(target / item['path'])
        if installed != item['sha256']:
            raise RuntimeError(f'COLLECTOR_MANIFEST_INSTALL_MISMATCH {rel}')
        if body['files'][rel] == installed:
            continue
        body['files'][rel] = installed
        updates.append(rel)
    saved = preimage_dir / 'collector' / 'RELEASE_MANIFEST.json'
    _save_preimage(manifest_path, saved)
    record['collector_manifest'] = {'path': str(manifest_path), 'updated': updates, 'preimage': str(saved)}
    _save_record(preimage_dir, record)
    if not updates:
        return
    body.setdefault('release_applications', []).append({
        'at': datetime.now(timezone.utc).isoformat(),
        'release': manifest['release'],
        'commit': manifest['commit'],
        'files': updates,
    })
    temporary = manifest_path.with_suffix('.json.tmp')
    with open(temporary, 'w', encoding='utf-8') as handle:
        handle.write(json.dumps(body, indent=2) + '\n')
        handle.flush()
        os.fsync(handle.fileno())  # durable before the marker that covers it is removed
    temporary.replace(manifest_path)


def apply(target, preimage_dir, manifest, *, rc=RC, entries=None, collector_manifest=None, state_db=None):
    """Save what will be replaced, then copy. ``entries`` limits the copy (the rehearsal's interrupted apply).

    The record and the in-progress marker are on disk before the first write to the tree; the marker is removed only
    when every file is copied and the identity written, so a partial apply stays visible."""
    entries = manifest['files'] if entries is None else entries
    manifest_path = discover_collector_manifest(target) if collector_manifest is None else collector_manifest
    diverged = collector_problems(target, manifest, manifest_path, entries)
    if diverged:
        raise RuntimeError(diverged[0])
    marker = release_journal.apply_marker_path(target)
    if marker.exists():
        raise RuntimeError('APPLY_IN_PROGRESS_MARKER_PRESENT')
    preimage_dir.mkdir(parents=True, exist_ok=False)
    record = {'release': manifest['release'], 'commit': manifest['commit'], 'target': str(target),
              'started_utc': datetime.now(timezone.utc).isoformat(), 'replaced': [], 'added': [], 'complete': False,
              'schema': schema_evidence(target, manifest, state_db, rc)}
    _save_record(preimage_dir, record)
    release_journal.durable_write(marker, {'release': manifest['release'], 'commit': manifest['commit'],
                                           'preimage_dir': str(preimage_dir), 'started_utc': record['started_utc']})
    for item in entries:
        destination = target / item['path']
        if destination.exists():
            _save_preimage(destination, preimage_dir / 'files' / item['path'])
            record['replaced'].append(item['path'])
        else:
            record['added'].append(item['path'])
        _save_record(preimage_dir, record)  # durable before each write to the tree
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(rc / 'delta' / item['path'], destination)
    record['complete'] = len(entries) == len(manifest['files'])
    if record['complete'] and write_build_identity is None:
        record['identity'] = None
        record['identity_skipped'] = 'WRITE_BUILD_IDENTITY_NOT_SHIPPED'
    elif record['complete']:
        # The serving tree has no git metadata: name the revision this release was built from (AUD-037/040). The
        # previous identity is saved like any replaced file, so rollback restores it.
        identity = target / IDENTITY
        if identity.exists():
            _save_preimage(identity, preimage_dir / 'files' / IDENTITY)
        record['identity'] = {'preexisting': identity.exists()}
        _save_record(preimage_dir, record)
        record['identity'].update(write_build_identity.write(target, revision=manifest['commit'],
                                                             release=manifest['release'], replace=True))
    if record['complete'] and manifest_path is not None and Path(manifest_path).is_file():
        _sync_collector_manifest(target, preimage_dir, manifest, Path(manifest_path), record)
    record['finished_utc'] = datetime.now(timezone.utc).isoformat()
    _save_record(preimage_dir, record)
    if record['complete']:
        marker.unlink()
    return record


def rollback(target, preimage_dir, manifest):
    """Back to the tree as it was before apply. An added file that no longer equals the delta is left and reported.

    Nothing is restored from an undo record that is unreadable, for another release or missing a pre-image. Schema
    compatibility is the caller's gate (``rollback_eligibility``; the CLI requires it). Running it again on a tree
    already restored is a no-op that reports the same result.

    The in-progress marker is written before the first restore and removed only when the tree verifies as the
    pre-release tree, so a rollback killed part-way is as visible to the keeper as an interrupted apply; the
    completion is then recorded beside the undo record (``ROLLED_BACK.json``)."""
    record = read_record(preimage_dir)
    problems = undo_problems(preimage_dir, manifest, record)
    if problems:
        return {'refused': 'UNDO_RECORD_INVALID', 'restored': 0, 'removed': 0, 'added_files_left_because_changed': [],
                'tree_matches_pre_release_manifest': False, 'problems': problems}
    marker = release_journal.apply_marker_path(target)
    if marker.exists():
        try:
            names = json.loads(marker.read_text(encoding='utf-8')).get('preimage_dir')
        except (OSError, ValueError, AttributeError):
            names = None
        if names is None or Path(names).resolve() != Path(preimage_dir).resolve():
            return {'refused': 'ANOTHER_APPLY_OR_ROLLBACK_IN_PROGRESS', 'restored': 0, 'removed': 0,
                    'added_files_left_because_changed': [], 'tree_matches_pre_release_manifest': False,
                    'problems': [f'APPLY_MARKER_NAMES {names}']}
    release_journal.durable_write(marker, {'operation': 'ROLLBACK', 'release': manifest['release'], 'commit': manifest['commit'],
                                           'preimage_dir': str(preimage_dir),
                                           'started_utc': datetime.now(timezone.utc).isoformat()})
    by_path = {item['path']: item for item in manifest['files']}
    kept = []
    for path in record['replaced']:
        (target / path).parent.mkdir(parents=True, exist_ok=True)  # an earlier package's rollback may have removed it
        shutil.copy2(preimage_dir / 'files' / path, target / path)
    for path in record['added']:
        destination = target / path
        if not destination.exists():
            continue
        if sha(destination) != by_path[path]['sha256']:
            kept.append(path)
            continue
        destination.unlink()
        parent = destination.parent
        while parent != target and not any(parent.iterdir()):  # folders the release created
            parent.rmdir()
            parent = parent.parent
    collector = record.get('collector_manifest')
    if collector is not None:
        shutil.copy2(preimage_dir / 'collector' / 'RELEASE_MANIFEST.json', collector['path'])
    identity = record.get('identity')
    if identity is not None:
        if identity.get('preexisting'):
            shutil.copy2(preimage_dir / 'files' / IDENTITY, target / IDENTITY)
        elif (target / IDENTITY).exists():
            (target / IDENTITY).unlink()
    collector_path = (record.get('collector_manifest') or {}).get('path')
    remaining = verify(target, manifest, collector_path)
    if not remaining and not kept:
        release_journal.durable_write(Path(preimage_dir) / ROLLED_BACK_RECORD,
                                      {'release': manifest['release'], 'commit': manifest['commit'],
                                       'at': datetime.now(timezone.utc).isoformat()})
        marker.unlink()  # this apply is fully undone
    return {'restored': len(record['replaced']), 'removed': len(record['added']) - len(kept), 'added_files_left_because_changed': kept,
            'tree_matches_pre_release_manifest': not remaining and not kept, 'problems': remaining}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=('verify', 'apply', 'rollback'))
    parser.add_argument('--target', type=Path, required=True)
    parser.add_argument('--preimage-dir', type=Path)
    parser.add_argument('--collector-manifest', type=Path)
    parser.add_argument('--state-db', type=Path, help='the store whose schema apply records and rollback must check')
    parser.add_argument('--migration-evidence', type=Path, help="migrate_state.py's printed outcome, when one ran")
    args = parser.parse_args()
    target, manifest = args.target.resolve(), load_manifest()
    if not (target / 'tools/ui1/run_ui_api.py').is_file():
        raise SystemExit('TARGET_IS_NOT_AN_APPLICATION_TREE')
    collector_manifest = args.collector_manifest.resolve() if args.collector_manifest else None
    if args.command == 'verify':
        problems = verify(target, manifest, collector_manifest)
        not_applied = applied_state(target, manifest)
        print(json.dumps({'release': manifest['release'], 'commit': manifest['commit'], 'target': str(target),
                          'delta_files': len(manifest['files']), 'ready_to_apply': not problems,
                          'already_applied': not not_applied, 'problems': problems[:20], 'problem_count': len(problems),
                          'python_processes_running_from_target': running_from(target)}, indent=1))
        raise SystemExit(0 if not problems or not not_applied else 1)
    if args.preimage_dir is None:
        raise SystemExit('PREIMAGE_DIR_REQUIRED')
    preimage_dir = args.preimage_dir.resolve()
    running = running_from(target)
    if running:
        print(json.dumps({'refused': 'APPLICATION_RUNNING_FROM_TARGET', 'processes': running}, indent=1))
        raise SystemExit(2)
    if args.command == 'apply':
        problems = verify(target, manifest, collector_manifest)
        if problems:
            print(json.dumps({'refused': 'TARGET_DOES_NOT_MATCH_THE_REVIEWED_PRE_IMAGES', 'problems': problems[:20]}, indent=1))
            raise SystemExit(1)
        state_db = args.state_db.resolve() if args.state_db else None
        record = apply(target, preimage_dir, manifest, collector_manifest=collector_manifest, state_db=state_db)
        wrong = applied_state(target, manifest)
        preserved = [item['path'] for item in manifest['preserve'] if sha(target / item['path']) != item['sha256']]
        print(json.dumps({'applied': record['complete'] and not wrong and not preserved, 'replaced': len(record['replaced']),
                          'added': len(record['added']), 'files_not_equal_to_release': wrong, 'preserved_files_changed': preserved,
                          'preimage_dir': str(preimage_dir)}, indent=1))
        raise SystemExit(0 if record['complete'] and not wrong and not preserved else 1)
    if args.state_db is None:
        raise SystemExit('STATE_DB_REQUIRED_FOR_ROLLBACK')
    evidence = json.loads(args.migration_evidence.read_text(encoding='utf-8')) if args.migration_evidence else None
    eligibility = rollback_eligibility(target, preimage_dir, manifest, args.state_db.resolve(), migration_evidence=evidence)
    if not eligibility['eligible']:
        print(json.dumps({'refused': 'ROLLBACK_NOT_ESTABLISHED_SAFE', **eligibility}, indent=1, default=str))
        raise SystemExit(3)
    outcome = {**rollback(target, preimage_dir, manifest), 'schema_classification': eligibility['classification']}
    print(json.dumps(outcome, indent=1))
    raise SystemExit(0 if outcome['tree_matches_pre_release_manifest'] else 1)


if __name__ == '__main__':
    main()
