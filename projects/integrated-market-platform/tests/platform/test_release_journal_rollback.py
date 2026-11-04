"""Sprint 04 REL-14 (interrupted installs, durable journal) and REL-9 (schema-aware rollback). Disposable trees,
packages and synthetic SQLite stores only; no serving tree, store, keeper or process is touched."""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from tools.release_candidate import apply_release as A
from tools.release_candidate import release_journal as J
from tools.release.write_build_identity import verify as identity_verify, write as identity_write

SERVING, CANDIDATE = '1' * 40, '2' * 40
SCHEMA_PY = 'src/market_platform_foundation/local_state/schema.py'


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def make_store(path: Path, versions=(11, 12, 13), *, with_meta=True) -> Path:
    with closing(sqlite3.connect(path)) as conn:
        if with_meta:
            conn.execute('CREATE TABLE schema_meta (schema_version INTEGER NOT NULL, applied_at TEXT NOT NULL)')
            conn.executemany('INSERT INTO schema_meta VALUES (?, ?)', [(v, f'2026-10-{v:02d}') for v in versions])
        conn.execute('CREATE TABLE notes (id INTEGER PRIMARY KEY, body TEXT)')
        conn.commit()
    return path


class ReleaseTree:
    """A disposable application tree on SERVING plus one package to CANDIDATE, built like the real ones."""

    def __init__(self, root: Path, *, reader=13, release_reader=None, declaration='same', extra_files=0):
        self.root, self.app, self.rc = root, root / 'app', root / 'rc'
        (self.app / 'tools' / 'ui1').mkdir(parents=True)
        (self.app / 'tools' / 'ui1' / 'run_ui_api.py').write_text('print("stub")\n', encoding='utf-8')
        self.files = {f'src/market_platform_foundation/m{i}.py': (f'OLD_{i} = 1\n'.encode(), f'NEW_{i} = 2\n'.encode())
                      for i in range(3 + extra_files)}
        self.files[SCHEMA_PY] = (f'SCHEMA_VERSION = {reader}\n'.encode(),
                                 f'SCHEMA_VERSION = {release_reader or reader}\n'.encode())
        delta = dict(self.files) if release_reader else {k: v for k, v in self.files.items() if k != SCHEMA_PY}
        for rel, (old, _) in self.files.items():
            (self.app / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.app / rel).write_bytes(old)
        for rel, (_, new) in delta.items():
            (self.rc / 'delta' / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.rc / 'delta' / rel).write_bytes(new)
        identity_write(self.app, revision=SERVING, release='serving', replace=False)
        self.manifest = {'release': 'rehearsal-release', 'commit': CANDIDATE, 'baseline_commit': SERVING, 'conflicts': [],
                         'preserve': [], 'files': [{'path': rel, 'sha256': digest(new), 'serving_preimage_sha256': digest(old),
                                                    'status': 'replaced'} for rel, (old, new) in delta.items()]}
        if declaration == 'same':
            self.manifest['schema_compatibility'] = {'store_schema_before': 13, 'store_schema_after': 13, 'ddl': False,
                                                     'migrations': [], 'older_reader_compatible': True}
        elif isinstance(declaration, dict):
            self.manifest['schema_compatibility'] = declaration
        self.rc.mkdir(parents=True, exist_ok=True)
        (self.rc / 'RC_MANIFEST.json').write_text(json.dumps(self.manifest, indent=1), encoding='utf-8')
        self.preimage = root / 'preimage'
        self.store = make_store(root / 'state.sqlite3')

    def tree_bytes(self):
        return {p.relative_to(self.app).as_posix(): p.read_bytes() for p in sorted(self.app.rglob('*'))
                if p.is_file() and '.local' not in p.parts}

    def apply(self, **kwargs):
        kwargs.setdefault('state_db', self.store)
        return A.apply(self.app, self.preimage, self.manifest, rc=self.rc, **kwargs)


class TreeCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def tree(self, **kwargs) -> ReleaseTree:
        return ReleaseTree(self.root, **kwargs)


class JournalTests(TreeCase):
    def begin(self, app, **overrides):
        values = dict(from_revision=SERVING, release='r', packages=[{'name': 'p', 'commit': CANDIDATE, 'manifest_sha256': 'f' * 64,
                                                                      'preimage_dir': str(self.root / 'pre')}],
                      preflight_sha256='1' * 64, financial_checkpoint_sha256='2' * 64)
        values.update(overrides)
        return J.begin(app, **values)

    def test_phases_advance_only_along_the_table_and_only_for_their_own_release(self):
        app = self.root / 'app'
        body = self.begin(app)
        rid = body['release_id']
        with self.assertRaisesRegex(J.JournalError, 'TRANSITION_NOT_ALLOWED'):
            J.advance(app, release_id=rid, expected=J.PREPARED, phase=J.COMMITTED)
        with self.assertRaisesRegex(J.JournalError, 'ANOTHER_RELEASE'):
            J.advance(app, release_id='REL-other', expected=J.PREPARED, phase=J.INSTALLING)
        J.advance(app, release_id=rid, expected=J.PREPARED, phase=J.INSTALLING)
        with self.assertRaisesRegex(J.JournalError, 'JOURNAL_PHASE_IS_INSTALLING'):
            J.advance(app, release_id=rid, expected=J.PREPARED, phase=J.INSTALLING)  # a stale step cannot replay
        with self.assertRaisesRegex(J.JournalError, 'RELEASE_UNFINISHED'):
            self.begin(app)  # no second release over an unfinished one
        history = [json.loads(line) for line in (J.release_dir(app) / J.HISTORY).read_text(encoding='utf-8').splitlines()]
        self.assertEqual([h['phase'] for h in history], [J.PREPARED, J.INSTALLING])

    def test_an_edited_journal_cannot_authorize_another_build(self):
        app = self.root / 'app'
        self.begin(app)
        body = json.loads(J.journal_path(app).read_text(encoding='utf-8'))
        body['to_revision'] = body['packages'][0]['commit'] = '3' * 40
        body['phase'] = J.COMMITTED
        J.journal_path(app).write_text(json.dumps(body), encoding='utf-8')
        status = J.inspect(app)
        self.assertEqual((status['status'], status['reason'], status['may_start_services']), ('MALFORMED', 'JOURNAL_RELEASE_ID_MISMATCH', False))
        with self.assertRaises(J.JournalError):
            self.begin(app)

    def test_a_finished_release_is_not_confused_with_a_later_failed_attempt(self):
        app = self.root / 'app'
        (app).mkdir(parents=True)
        (app / 'BUILD-IDENTITY.json').write_text(json.dumps({'source_revision': SERVING}), encoding='utf-8')
        first = self.begin(app)
        J.advance(app, release_id=first['release_id'], expected=J.PREPARED, phase=J.ABANDONED)
        self.assertEqual(J.inspect(app)['status'], J.ABANDONED)
        second = self.begin(app)  # same packages, same second: still a different attempt
        self.assertNotEqual(first['release_id'], second['release_id'])
        J.advance(app, release_id=second['release_id'], expected=J.PREPARED, phase=J.INSTALLING)
        status = J.inspect(app)
        self.assertEqual((status['status'], status['phase'], status['may_resume_paper']), ('INCOMPLETE', J.INSTALLING, False))
        with self.assertRaisesRegex(J.JournalError, 'JOURNAL_PHASE_IS_INSTALLING'):
            J.advance(app, release_id=second['release_id'], expected=J.PREPARED, phase=J.ABANDONED)

    def test_inspection_is_read_only_and_repeatable(self):
        app = self.root / 'app'
        self.begin(app)
        snapshot = {p: p.read_bytes() for p in J.release_dir(app).iterdir()}
        results = [J.inspect(app) for _ in range(5)]
        self.assertTrue(all(r == results[0] for r in results))
        self.assertEqual({p: p.read_bytes() for p in J.release_dir(app).iterdir()}, snapshot)

    def test_a_finished_release_later_changed_outside_the_journal_is_superseded_not_an_outage(self):
        app = self.root / 'app'
        app.mkdir(parents=True)
        (app / 'BUILD-IDENTITY.json').write_text(json.dumps({'source_revision': SERVING}), encoding='utf-8')
        body = self.begin(app)
        J.advance(app, release_id=body['release_id'], expected=J.PREPARED, phase=J.ABANDONED)
        (app / 'BUILD-IDENTITY.json').write_text(json.dumps({'source_revision': '5' * 40}), encoding='utf-8')  # a later deploy, old path
        status = J.inspect(app)
        self.assertEqual((status['status'], status['may_start_services'], status['may_resume_paper']), (J.SUPERSEDED, True, False))
        self.assertEqual(status['installed_revision'], '5' * 40)
        body = self.begin(app, from_revision='5' * 40)  # the next journalled release may start from it
        J.advance(app, release_id=body['release_id'], expected=J.PREPARED, phase=J.INSTALLING)
        self.assertFalse(J.inspect(app)['may_start_services'])  # unfinished phases still withhold whatever the identity


class InterruptedApplyTests(TreeCase):
    """Crash points inside one package apply, and what the keeper and rollback make of each."""

    def test_missing_and_mismatched_manifest_stop_before_any_write(self):
        tree = self.tree()
        before = tree.tree_bytes()
        (tree.rc / 'RC_MANIFEST.json').unlink()
        with self.assertRaises(FileNotFoundError):
            A.load_manifest(tree.rc)
        (tree.app / 'src/market_platform_foundation/m0.py').write_bytes(b'DRIFTED = 1\n')
        self.assertIn('PREIMAGE_CHANGED src/market_platform_foundation/m0.py', A.verify(tree.app, tree.manifest, None))
        self.assertFalse(tree.preimage.exists())
        before['src/market_platform_foundation/m0.py'] = b'DRIFTED = 1\n'
        self.assertEqual(tree.tree_bytes(), before)

    def test_a_partial_file_replacement_is_visible_and_rolls_back_exactly(self):
        tree = self.tree()
        before = tree.tree_bytes()
        real, calls = shutil.copyfile, []

        def dies_on_second(src, dst, *args, **kwargs):
            if 'delta' not in Path(src).parts:  # a pre-image being saved, not the release being installed
                return real(src, dst, *args, **kwargs)
            calls.append(dst)
            if len(calls) == 2:
                Path(dst).write_bytes(b'HALF')  # the process dies with this file half written
                raise OSError('power cut')
            return real(src, dst, *args, **kwargs)
        with mock.patch.object(A.shutil, 'copyfile', side_effect=dies_on_second), self.assertRaises(OSError):
            tree.apply()
        status = J.inspect(tree.app)
        self.assertEqual((status['status'], status['reason'], status['may_start_services']), ('INCOMPLETE', 'APPLY_IN_PROGRESS', False))
        record = A.read_record(tree.preimage)
        self.assertEqual((len(record['replaced']), record['complete']), (2, False))
        outcome = A.rollback(tree.app, tree.preimage, tree.manifest)
        self.assertTrue(outcome['tree_matches_pre_release_manifest'], outcome)
        self.assertEqual(tree.tree_bytes(), before)
        self.assertEqual(J.inspect(tree.app)['status'], 'NO_RELEASE')  # marker cleared only by a complete undo

    def test_an_interrupted_identity_update_is_restored_by_rollback(self):
        tree = self.tree()
        before = tree.tree_bytes()
        with mock.patch.object(A.write_build_identity, 'write', side_effect=OSError('killed')), self.assertRaises(OSError):
            tree.apply()
        record = A.read_record(tree.preimage)
        self.assertEqual((record['complete'], record['identity']), (True, {'preexisting': True}))
        self.assertEqual(J.inspect(tree.app)['reason'], 'APPLY_IN_PROGRESS')
        self.assertTrue(A.rollback(tree.app, tree.preimage, tree.manifest)['tree_matches_pre_release_manifest'])
        self.assertEqual(tree.tree_bytes(), before)
        self.assertEqual(identity_verify(tree.app)['source_revision'], SERVING)

    def test_files_applied_then_killed_before_verification_stays_unstartable(self):
        tree = self.tree()
        tree.apply()
        # A complete apply alone clears its marker; the orchestrated release therefore journals INSTALLING first, and
        # FILES_APPLIED without VERIFIED is never startable.
        self.assertEqual(J.inspect(tree.app)['status'], 'NO_RELEASE')
        other = ReleaseTree(self.root / 'second')
        journal = J.begin(other.app, from_revision=SERVING, release='r', packages=[{'name': 'p', 'commit': CANDIDATE,
                          'manifest_sha256': 'f' * 64, 'preimage_dir': str(other.preimage)}], preflight_sha256='1' * 64,
                          financial_checkpoint_sha256='2' * 64)
        J.advance(other.app, release_id=journal['release_id'], expected=J.PREPARED, phase=J.INSTALLING)
        other.apply()
        J.advance(other.app, release_id=journal['release_id'], expected=J.INSTALLING, phase=J.FILES_APPLIED)
        status = J.inspect(other.app)
        self.assertEqual((status['status'], status['may_start_services'], status['may_resume_paper']), ('INCOMPLETE', False, False))
        J.advance(other.app, release_id=journal['release_id'], expected=J.FILES_APPLIED, phase=J.VERIFIED)
        status = J.inspect(other.app)
        self.assertEqual((status['status'], status['may_start_services'], status['may_resume_paper']), ('AWAITING_COMMIT', True, False))

    def test_a_missing_or_corrupted_undo_record_restores_nothing(self):
        for damage in ('record_missing', 'preimage_changed', 'preimage_missing', 'record_for_other_release'):
            with self.subTest(damage=damage):
                tree = ReleaseTree(self.root / damage)
                tree.apply()
                applied = tree.tree_bytes()
                if damage == 'record_missing':
                    (tree.preimage / A.RECORD).unlink()
                elif damage == 'preimage_changed':
                    (tree.preimage / 'files/src/market_platform_foundation/m1.py').write_bytes(b'TAMPERED\n')
                elif damage == 'preimage_missing':
                    (tree.preimage / 'files/src/market_platform_foundation/m2.py').unlink()
                else:
                    record = A.read_record(tree.preimage)
                    record['commit'] = '9' * 40
                    (tree.preimage / A.RECORD).write_text(json.dumps(record), encoding='utf-8')
                outcome = A.rollback(tree.app, tree.preimage, tree.manifest)
                self.assertEqual(outcome['refused'], 'UNDO_RECORD_INVALID')
                self.assertFalse(outcome['tree_matches_pre_release_manifest'])
                self.assertEqual(tree.tree_bytes(), applied)  # not one file restored from an untrusted record
                self.assertFalse(A.rollback_eligibility(tree.app, tree.preimage, tree.manifest, tree.store)['eligible'])

    def test_repeated_rollback_is_idempotent(self):
        tree = self.tree()
        before = tree.tree_bytes()
        tree.apply()
        first = A.rollback(tree.app, tree.preimage, tree.manifest)
        second = A.rollback(tree.app, tree.preimage, tree.manifest)
        self.assertTrue(first['tree_matches_pre_release_manifest'] and second['tree_matches_pre_release_manifest'])
        self.assertEqual(tree.tree_bytes(), before)

    def test_a_rollback_killed_part_way_is_as_visible_as_an_interrupted_apply(self):
        tree = self.tree()
        before = tree.tree_bytes()
        tree.apply()
        self.assertEqual(J.inspect(tree.app)['status'], 'NO_RELEASE')  # an apply and rollback run by hand: no journal
        real, restores = shutil.copy2, []

        def killed_on_second(src, dst, *args, **kwargs):
            restores.append(dst)
            if len(restores) == 2:
                raise KeyboardInterrupt  # the rollback process dies with one file restored: no handler runs
            return real(src, dst, *args, **kwargs)
        with mock.patch.object(A.shutil, 'copy2', side_effect=killed_on_second), self.assertRaises(KeyboardInterrupt):
            A.rollback(tree.app, tree.preimage, tree.manifest)
        status = J.inspect(tree.app)
        self.assertEqual((status['status'], status['reason'], status['may_start_services']), ('INCOMPLETE', 'APPLY_IN_PROGRESS', False))
        self.assertEqual(status['apply']['operation'], 'ROLLBACK')
        self.assertFalse((tree.preimage / A.ROLLED_BACK_RECORD).exists())
        self.assertTrue(A.rollback(tree.app, tree.preimage, tree.manifest)['tree_matches_pre_release_manifest'])
        self.assertEqual(tree.tree_bytes(), before)
        self.assertEqual(J.inspect(tree.app)['status'], 'NO_RELEASE')
        self.assertTrue((tree.preimage / A.ROLLED_BACK_RECORD).is_file())

    def test_a_rollback_refuses_while_another_apply_or_rollback_is_unfinished(self):
        tree = self.tree()
        tree.apply()
        applied = tree.tree_bytes()
        J.durable_write(J.apply_marker_path(tree.app), {'release': 'other', 'commit': '3' * 40, 'preimage_dir': str(self.root / 'other')})
        outcome = A.rollback(tree.app, tree.preimage, tree.manifest)
        self.assertEqual((outcome['refused'], outcome['restored'], outcome['tree_matches_pre_release_manifest']),
                         ('ANOTHER_APPLY_OR_ROLLBACK_IN_PROGRESS', 0, False))
        self.assertEqual(tree.tree_bytes(), applied)

    def test_an_apply_refuses_while_another_apply_is_unfinished(self):
        tree = self.tree()
        J.durable_write(J.apply_marker_path(tree.app), {'release': 'other', 'commit': '3' * 40, 'preimage_dir': 'x'})
        before = tree.tree_bytes()
        with self.assertRaisesRegex(RuntimeError, 'APPLY_IN_PROGRESS_MARKER_PRESENT'):
            tree.apply()
        self.assertEqual(tree.tree_bytes(), before)
        self.assertFalse(tree.preimage.exists())


class RollbackCompatibilityTests(TreeCase):
    """REL-9: the eligibility matrix. Each refusal leaves the store and the tree byte for byte as they were."""

    def eligibility(self, tree, **kwargs):
        store_before, tree_before = tree.store.read_bytes(), tree.tree_bytes()
        result = A.rollback_eligibility(tree.app, tree.preimage, tree.manifest, tree.store, **kwargs)
        self.assertEqual(tree.store.read_bytes(), store_before)
        self.assertEqual(tree.tree_bytes(), tree_before)
        return result

    def migrate(self, tree, *versions):
        with closing(sqlite3.connect(tree.store)) as conn:
            conn.executemany('INSERT INTO schema_meta VALUES (?, ?)', [(v, '2026-11-04') for v in versions])
            conn.commit()

    def test_no_schema_change_release_may_roll_back(self):
        tree = self.tree()
        tree.apply()
        result = self.eligibility(tree)
        self.assertEqual((result['eligible'], result['classification']), (True, 'NO_SCHEMA_CHANGE'))
        self.assertEqual(result['evidence']['recorded']['store_version_at_apply'], 13)
        self.assertEqual(result['evidence']['recorded']['pre_release_reader_version'], 13)

    def test_additive_ddl_without_a_version_change_declared_reader_compatible(self):
        tree = self.tree(declaration={'store_schema_before': 13, 'store_schema_after': 13, 'ddl': True, 'migrations': [],
                                      'older_reader_compatible': True})
        tree.apply()
        with closing(sqlite3.connect(tree.store)) as conn:
            conn.execute('CREATE TABLE IF NOT EXISTS added_by_release (id INTEGER)')
            conn.commit()
        self.assertEqual(self.eligibility(tree)['classification'], 'ADDITIVE_READER_COMPATIBLE')

    def test_reader_compatible_payload_addition(self):
        tree = self.tree(declaration={'store_schema_before': 13, 'store_schema_after': 13, 'ddl': False, 'migrations': [],
                                      'older_reader_compatible': True, 'payload_additions': ['fill.participation_evidence']})
        tree.apply()
        self.assertEqual(self.eligibility(tree)['classification'], 'PAYLOAD_ADDITION_READER_COMPATIBLE')

    def test_a_versioned_migration_is_refused_once_the_store_has_moved_past_the_old_reader(self):
        tree = self.tree(release_reader=14, declaration={'store_schema_before': 13, 'store_schema_after': 14, 'ddl': True,
                                                         'migrations': [14], 'older_reader_compatible': True})
        tree.apply()
        self.migrate(tree, 14)
        result = self.eligibility(tree)
        self.assertEqual((result['eligible'], result['classification']), (False, 'OLDER_READER_REFUSES_NEWER_SCHEMA'))
        self.assertIn('STORE_SCHEMA_14_PRE_RELEASE_READER_13', result['reasons'])

    def test_an_explicitly_incompatible_migration_is_refused_even_before_it_ran(self):
        tree = self.tree(release_reader=14, declaration={'store_schema_before': 13, 'store_schema_after': 14, 'ddl': True,
                                                         'migrations': [14], 'older_reader_compatible': False})
        tree.apply()
        self.assertEqual(self.eligibility(tree)['classification'], 'INCOMPATIBLE_DECLARED')

    def test_unknown_schema_identity(self):
        tree = self.tree()
        tree.store.unlink()
        make_store(tree.store, with_meta=False)
        tree.apply()
        self.assertEqual(self.eligibility(tree)['classification'], 'UNKNOWN_SCHEMA_IDENTITY')
        other = ReleaseTree(self.root / 'reader')
        (other.app / SCHEMA_PY).write_text('SCHEMA_VERSION = 13\nSCHEMA_VERSION = 14\n', encoding='utf-8')
        other.manifest['files'] = [f for f in other.manifest['files'] if f['path'] != SCHEMA_PY]
        other.apply()
        self.assertIn('READER_SCHEMA_VERSION_UNKNOWN', self.eligibility(other)['reasons'])

    def test_missing_migration_evidence(self):
        undeclared = ReleaseTree(self.root / 'undeclared', declaration=None)
        undeclared.apply()
        result = self.eligibility(undeclared)
        self.assertEqual((result['classification'], result['reasons']),
                         ('SCHEMA_EVIDENCE_MISSING', ['MANIFEST_HAS_NO_SCHEMA_COMPATIBILITY_DECLARATION']))
        unobserved = ReleaseTree(self.root / 'unobserved')
        unobserved.apply(state_db=None)
        self.assertEqual(self.eligibility(unobserved)['classification'], 'UNKNOWN_SCHEMA_IDENTITY')
        legacy = ReleaseTree(self.root / 'legacy')
        legacy.apply()
        record = A.read_record(legacy.preimage)
        record.pop('schema')  # an undo record written by the pre-Sprint-04 apply_release
        (legacy.preimage / A.RECORD).write_text(json.dumps(record), encoding='utf-8')
        self.assertEqual(self.eligibility(legacy)['classification'], 'SCHEMA_EVIDENCE_MISSING')

    def test_failed_migration(self):
        tree = self.tree(release_reader=14, declaration={'store_schema_before': 13, 'store_schema_after': 14, 'ddl': True,
                                                         'migrations': [14], 'older_reader_compatible': True})
        tree.apply()
        result = self.eligibility(tree, migration_evidence={'migrated': False, 'error': ['IntegrityError']})
        self.assertEqual(result['classification'], 'FAILED_MIGRATION')

    def test_rollback_after_a_partial_migration(self):
        tree = self.tree(release_reader=15, declaration={'store_schema_before': 13, 'store_schema_after': 15, 'ddl': True,
                                                         'migrations': [14, 15], 'older_reader_compatible': True})
        tree.apply()
        self.migrate(tree, 14)
        self.assertEqual(self.eligibility(tree)['classification'], 'PARTIAL_MIGRATION')
        same = ReleaseTree(self.root / 'meta')
        same.apply()
        with closing(sqlite3.connect(same.store)) as conn:
            conn.execute("UPDATE schema_meta SET applied_at='rewritten' WHERE schema_version=13")
            conn.commit()
        self.assertEqual(self.eligibility(same)['classification'], 'PARTIAL_MIGRATION')

    def test_inconsistent_release_manifest(self):
        cases = {
            'wrong_base': {'store_schema_before': 12, 'store_schema_after': 12, 'ddl': False, 'migrations': [], 'older_reader_compatible': True},
            'versions_vs_migrations': {'store_schema_before': 13, 'store_schema_after': 13, 'ddl': True, 'migrations': [14],
                                       'older_reader_compatible': True},
            'newer_than_its_reader': {'store_schema_before': 13, 'store_schema_after': 14, 'ddl': True, 'migrations': [14],
                                      'older_reader_compatible': True},
            'incomplete': {'store_schema_before': 13, 'ddl': False},
        }
        for name, declaration in cases.items():
            with self.subTest(case=name):
                tree = ReleaseTree(self.root / name, declaration=declaration)
                tree.apply()
                self.assertEqual(self.eligibility(tree)['classification'], 'INCONSISTENT_MANIFEST')


if __name__ == '__main__':
    unittest.main()
