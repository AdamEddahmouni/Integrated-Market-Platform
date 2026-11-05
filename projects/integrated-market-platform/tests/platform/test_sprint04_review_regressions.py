"""Regressions for the bounded independent Sprint 04 review."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from tests.platform.test_sprint04_operational_binding import Fixture, save
from tools.release_candidate import financial_checkpoint as F
from tools.release_candidate.sprint04_v1 import binding as B


class ReviewRegressions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_external_collector_override_is_refused_during_configuration(self):
        (self.root / 'fixture').mkdir()
        f = Fixture(self.root / 'fixture')
        with mock.patch.dict(os.environ, {'IMP_COLLECTOR_RELEASE_MANIFEST': str(self.root / 'external.json')}):
            with self.assertRaisesRegex(ValueError, 'COLLECTOR_MANIFEST_OUTSIDE_DISPOSABLE_ROOT'):
                B.load_config(f.path)

    def test_checkpoint_reconstructs_from_target_code_despite_cached_launch_runtime(self):
        target = self.root / 'app'
        source = target / 'src/market_platform_foundation/local_state/startup.py'
        source.parent.mkdir(parents=True)
        source.write_text('def ledger_from_session(*args, **kwargs):\n    raise RuntimeError("target replay rejects fixture")\n')
        from tests.platform.test_release_financial_checkpoint import Store
        store = Store(self.root / 'paper.sqlite3')
        ops = B.Operations({'target': str(target), '_root': str(self.root), 'evidence_dir': str(self.root / 'evidence'),
                            'machine': {'path': str(self.root / 'machine.json')}, 'state_db': str(store.path),
                            'account_id': store.account}, owner=None)
        with mock.patch.object(ops, 'save'):
            cp = ops.checkpoint('probe')
        self.assertEqual(cp['status'], 'INCOMPLETE', cp)
        self.assertIn('REPLAY_FAILED', str(cp['problems']))

    def test_resume_machine_refuses_changed_arming_before_mutation(self):
        path = self.root / 'machine.json'
        initial = {'paper': {'armed': True, 'policy_id': 'old', 'desired_state': 'STOPPED'}}
        save(path, initial)
        machine = B.OfflineMachine(path, self.root / 'app')
        observed = machine.observe()
        changed = machine.observe()
        changed['paper']['armed'] = False
        save(path, changed)
        self.assertTrue(callable(getattr(machine, 'conditional_resume', None)), 'conditional activation missing')
        with self.assertRaisesRegex(Exception, 'MACHINE_OBSERVATION_CHANGED'):
            machine.conditional_resume(observed)
        self.assertEqual(json.loads(path.read_text())['paper']['desired_state'], 'STOPPED')

    def test_schema_admission_matches_observed_store_before_any_source_write(self):
        from tests.platform.test_release_journal_rollback import ReleaseTree
        tree = ReleaseTree(self.root)
        p = {'rc': str(tree.rc), 'name': 'p', 'commit': tree.manifest['commit'],
             'manifest_sha256': B.sha(tree.rc / 'RC_MANIFEST.json'), 'preimage_dir': str(tree.preimage)}
        cfg = {'target': str(tree.app), '_root': str(self.root), 'evidence_dir': str(self.root / 'evidence'),
               'machine': {'path': str(self.root / 'machine.json')}, 'state_db': str(tree.store), 'plan': {'packages': [p]}}
        tree.manifest['schema_compatibility']['store_schema_before'] = 12
        save(tree.rc / 'RC_MANIFEST.json', tree.manifest)
        p['manifest_sha256'] = B.sha(tree.rc / 'RC_MANIFEST.json')
        ops = B.Operations(cfg, owner=None)
        check = getattr(ops, 'schema_gate', None)
        self.assertTrue(callable(check), 'observed schema admission missing')
        self.assertFalse(check()['pass'])
        self.assertFalse(tree.preimage.exists())

    def test_recovery_requires_parity_before_clearing_unresolved_state(self):
        import inspect
        from tools.release_candidate import controlled_release as C, release_journal as J
        self.assertIn('reference', inspect.signature(C.recover).parameters, 'recovery checkpoint input missing')
        from tests.platform.test_release_rehearsal import Chain, RehearsalOps
        from tests.platform.test_release_financial_checkpoint import Store, POLICY
        from tests.platform.test_release_journal_rollback import SERVING
        chain = Chain(self.root)
        store = Store(self.root / 'paper.sqlite3')
        ops = RehearsalOps(self.root, chain, store)
        plan = {'release': 'review-recovery', 'from_revision': SERVING, 'account_id': store.account,
                'policy_id': POLICY, 'packages': chain.packages}
        reference = store.take()
        ops.fail['bring_up'] = lambda: (_ for _ in ()).throw(KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            C.run(chain.app, ops, plan=plan)
        store.sql('UPDATE paper_sessions SET starting_cash_minor=starting_cash_minor+1')
        result = C.recover(chain.app, ops, plan=plan, reference=reference)
        self.assertEqual(result['outcome'], J.FAILED_UNCERTAIN, result)
        self.assertFalse(J.inspect(chain.app)['may_start_services'])

    def test_prepared_recovery_cannot_abandon_financial_divergence(self):
        from tools.release_candidate import controlled_release as C, release_journal as J
        from tests.platform.test_release_rehearsal import Chain, RehearsalOps
        from tests.platform.test_release_financial_checkpoint import Store, POLICY
        from tests.platform.test_release_journal_rollback import SERVING
        chain = Chain(self.root)
        store = Store(self.root / 'paper.sqlite3')
        ops = RehearsalOps(self.root, chain, store)
        plan = {'release': 'review-prepared-recovery', 'from_revision': SERVING, 'account_id': store.account,
                'policy_id': POLICY, 'packages': chain.packages}
        reference = store.take()
        ops.fail['checkpoint:10-stopped'] = lambda: (_ for _ in ()).throw(KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            C.run(chain.app, ops, plan=plan)
        store.sql('UPDATE paper_sessions SET starting_cash_minor=starting_cash_minor+1')
        result = C.recover(chain.app, ops, plan=plan, reference=reference)
        self.assertEqual(result['outcome'], J.FAILED_UNCERTAIN, result)
        self.assertFalse(J.inspect(chain.app)['may_start_services'])

    def test_target_replay_ignores_stale_same_size_timestamp_bytecode(self):
        import py_compile
        from tests.platform.test_release_financial_checkpoint import Store
        target = self.root / 'app'
        source = target / 'src/market_platform_foundation/local_state/startup.py'
        source.parent.mkdir(parents=True)
        old = 'open_local_state = None\ndef ledger_from_session(*a, **kw):\n    raise ValueError("old")\n'
        source.write_text(old)
        stamp = source.stat()
        py_compile.compile(str(source), doraise=True)
        source.write_text(old.replace('ValueError', 'IndexError'))
        os.utime(source, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        store = Store(self.root / 'paper.sqlite3')
        ops = B.Operations({'target': str(target), '_root': str(self.root), 'evidence_dir': str(self.root / 'evidence'),
                            'machine': {'path': str(self.root / 'machine.json')}, 'state_db': str(store.path),
                            'account_id': store.account}, owner=None)
        with mock.patch.object(ops, 'save'):
            cp = ops.checkpoint('probe')
        self.assertIn('IndexError', str(cp['problems']), cp['problems'])


if __name__ == '__main__':
    unittest.main()
