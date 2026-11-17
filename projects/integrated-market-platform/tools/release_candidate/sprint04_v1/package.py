"""Stage the Sprint 04 toolchain in an application-like layout; never applies a candidate.

The bundle manifest pins every shipped byte. Existing C1-C3 packages are never rebuilt.
Application runtime sources remain an explicit installed-target dependency (see manifest).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
import shutil

MODULES = (
    'tools/release_candidate/apply_release.py', 'tools/release_candidate/release_journal.py',
    'tools/release_candidate/release_preflight.py', 'tools/release_candidate/financial_checkpoint.py',
    'tools/release_candidate/controlled_release.py', 'tools/release_candidate/backup_state.py',
    'tools/release_candidate/migrate_state.py', 'tools/release/write_build_identity.py',
    'tools/platform/imp_keeper.py', 'tools/platform/restart_log.py', 'tools/platform/local_launcher.py',
    'tools/release_candidate/sprint04_v1/__init__.py', 'tools/release_candidate/sprint04_v1/binding.py',
    'tools/release_candidate/sprint04_v1/deploy_chain.py', 'tools/release_candidate/sprint04_v1/resume_paper.py',
    'tools/release_candidate/sprint04_v1/package.py',
)
MANIFEST = 'SPRINT04-TOOLCHAIN.json'
ALIASES = {'tools/release_candidate/write_build_identity.py': 'tools/release/write_build_identity.py'}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(root):
    root = Path(root).resolve()
    try:
        body = json.loads((root / MANIFEST).read_text(encoding='utf-8'))
        identity = {k: v for k, v in body.items() if k != 'build_id'}
        expected = 'S04-TOOLS-' + hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:24]
        if (body['schema'] != 'imp-s04-toolchain/1' or set(body['files']) != set(MODULES)
                or body.get('aliases') != ALIASES or body.get('build_id') != expected):
            return ['TOOLCHAIN_MANIFEST_INVALID']
        problems = ['TOOLCHAIN_FILE_MISSING_OR_CHANGED:' + rel for rel, expected in body['files'].items()
                if not (root / rel).is_file() or sha(root / rel) != expected]
        for alias, source in body.get('aliases', {}).items():
            if not (root / alias).is_file() or sha(root / alias) != body['files'].get(source):
                problems.append('TOOLCHAIN_ALIAS_CHANGED:' + alias)
        return problems
    except (OSError, ValueError, KeyError, TypeError):
        return ['TOOLCHAIN_MANIFEST_UNREADABLE']


def verify_runtime(root):
    root = Path(root)
    if (root / MANIFEST).exists():
        return verify(root)
    development_checkout = root.parent.name == 'projects' and (root.parent.parent / '.git').exists()
    if not development_checkout:
        return ['TOOLCHAIN_MANIFEST_MISSING']
    return ['TOOLCHAIN_DEPENDENCY_MISSING:' + rel for rel in MODULES if not (root / rel).is_file()]


def stage(project, out, *, source_revision=None):
    project, out = Path(project).resolve(), Path(out).resolve()
    if source_revision is not None and not re.fullmatch('[0-9a-f]{40}', source_revision):
        raise ValueError('FULL_SOURCE_REVISION_REQUIRED')
    out.mkdir(parents=True, exist_ok=False)
    for rel in MODULES:
        source, dest = project / rel, out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
    # A direct invocation of apply_release.py imports its two sibling dependencies.
    # Copy verified bytes, not a second implementation of either tool.
    for name, relative in (('write_build_identity.py', 'tools/release/write_build_identity.py'),):
        shutil.copyfile(out / relative, out / 'tools/release_candidate' / name)
    body = {'schema': 'imp-s04-toolchain/1', 'files': {rel: sha(out / rel) for rel in MODULES},
            'source_revision': source_revision, 'source_state': 'VERSIONED' if source_revision else 'UNCOMMITTED_WORKTREE',
            'aliases': ALIASES,
            'scope': 'ISOLATED_DEVELOPMENT_ONLY', 'production_deployment_authorized': False,
            'runtime_dependency': 'Verified target BUILD-IDENTITY plus fresh target-only application module graph; origin and SHA256 recorded per checkpoint. Pinned Python 3.11.',
            'schema_compatibility': {'store_schema_before': 13, 'store_schema_after': 13, 'ddl': False,
                                      'migrations': [], 'older_reader_compatible': True},
            'existing_C2_C3': 'No schema declaration or new journal dependency. Preserved; not interchangeable with this bundle.'}
    body['build_id'] = 'S04-TOOLS-' + hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:24]
    (out / MANIFEST).write_text(json.dumps(body, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    assert not verify(out)
    return body


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--source-revision')
    args = parser.parse_args(argv)
    body = stage(args.project, args.out, source_revision=args.source_revision)
    print(json.dumps({'out': str(args.out), 'files': len(body['files']), 'manifest_sha256': sha(args.out / MANIFEST)}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
