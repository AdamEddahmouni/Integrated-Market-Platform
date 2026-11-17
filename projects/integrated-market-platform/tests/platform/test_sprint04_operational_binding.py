"""Actual staged entrypoints, real installer/checkpoints, disposable service-control evidence."""
from __future__ import annotations

import contextlib
import copy
import faulthandler
import io
import json
import runpy
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from market_platform_foundation.local_state import integrity_receipt as R
from tests.platform.test_release_financial_checkpoint import POLICY, Store, OPEN_BOOK
from tests.platform.test_release_rehearsal import Chain, FINAL, HARNESS
from tests.platform.test_release_journal_rollback import SERVING, digest
from tests.platform.test_release_preflight import supply
from tools.release_candidate import financial_checkpoint as F, release_journal as J
from tools.release.write_build_identity import write as identity_write

PROJECT = Path(__file__).resolve().parents[2]
SCRIPTS = PROJECT / 'tools/release_candidate/sprint04_v1'


def save(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body, indent=1), encoding='utf-8')


class Fixture:
    def __init__(self, root, *, trades=None):
        self.root = root
        self.chain = Chain(root)
        self.store = Store(root / 'paper.sqlite3', **({} if trades is None else {'trades': trades}))
        # Install the real financial-runtime dependency graph used by this fixture. Fresh target replay must never
        # borrow cached application code from the test runner or its source paths.
        self.store.take()
        runtime_source = PROJECT / 'src'
        for name, module in list(sys.modules.items()):
            filename = getattr(module, '__file__', None)
            if name.startswith('market_platform_foundation.') and filename and Path(filename).is_relative_to(runtime_source):
                destination = self.chain.app / 'src' / Path(filename).relative_to(runtime_source)
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(Path(filename).read_bytes())
        identity_write(self.chain.app, revision=SERVING, release='serving', replace=True)
        self.stream = root / 'stream.sqlite3'
        self.stream.write_bytes(b'synthetic stream')
        for p in (self.store.path, self.stream):
            R.write_receipt(p, elapsed_seconds=0, label='synthetic-offline')
        (root / 'ISOLATED-RELEASE.json').write_text(json.dumps({'schema': 'imp-isolated-release/1', 'root': str(root.resolve())}))
        self.hold = root / 'HOLD.md'
        self.hold.write_text('**Status: LIFTED** (synthetic only)\n')
        self.acceptance = root / 'acceptance.json'
        save(self.acceptance, {'candidate_revision': FINAL, 'accepted': True, 'harness_identity_sha256': HARNESS})
        now = time.time()
        streams = supply(updated_at=now)
        for row in streams['targets']:
            row.update(last_commit_ns=int((now - 2) * 1e9), last_received_ns=int((now - 2.1) * 1e9))
        self.machine = root / 'machine.json'
        save(self.machine, {'running': True, 'processes': [], 'disk_free': {'C': 1 << 40, 'D': 1 << 40},
              'memory_available': 8 << 30, 'market_supply': streams,
              'keeper': {'heartbeat_epoch': now, 'paused': False, 'opend': {'healthy': True}}, 'task': {'enabled': True},
              'paper': {'account_id': self.store.account, 'policy_id': POLICY, 'status': 'STOPPED', 'desired_state': 'STOPPED',
                        'worker_alive': False, 'positions': 0, 'open_positions': 0, 'working_orders': 0, 'carry_pending': [],
                        'emergency': None, 'armed': True, 'arming_id': 'ARM-S04-SYNTHETIC',
                        'acknowledgement': 'ARM_PAPER_ONLY_AUTOMATION', 'live_capital': False,
                        'allow_paid_inference': False, 'execution_mode': 'INTERNAL_SIMULATION',
                        'execution_authority': 'PAPER_ONLY', 'execution_provider': 'INTERNAL'}})
        self.config = {'schema': 'imp-operational-release/1', 'isolation_root': str(root), 'target': str(self.chain.app),
              'machine': {'kind': 'offline', 'path': str(self.machine)}, 'state_db': str(self.store.path),
              'stores': {'state': str(self.store.path), 'stream': str(self.stream)}, 'account_id': self.store.account,
              'policy_id': POLICY, 'hold_record': str(self.hold), 'acceptance_record': str(self.acceptance),
              'harness_identity_sha256': HARNESS, 'window_seconds': 3600, 'evidence_dir': str(root / 'evidence'),
              'plan': {'release': 's04-binding-synthetic', 'from_revision': SERVING, 'account_id': self.store.account,
                       'policy_id': POLICY, 'packages': []}}
        for p in self.chain.packages:
            self.config['plan']['packages'].append({k: str(p[k]) for k in ('name', 'commit', 'rc', 'manifest_sha256', 'preimage_dir')})
        self.path = root / 'config.json'
        self.write()

    def write(self):
        save(self.path, self.config)

    def change_machine(self, **values):
        body = json.loads(self.machine.read_text())
        body.update(values)
        save(self.machine, body)

    def command(self, script='deploy_chain.py', *args):
        stream = io.StringIO()
        argv = [str(SCRIPTS / script), '--config', str(self.path), *args]
        with mock.patch.object(sys, 'argv', argv), contextlib.redirect_stdout(stream):
            try:
                runpy.run_path(str(SCRIPTS / script), run_name='__main__')
            except SystemExit as exc:
                code = exc.code
            else:
                code = 0
        output = stream.getvalue()
        body = json.loads(output.splitlines()[-1]) if output.strip() else {}
        return code, body


class OperationalBindingTests(unittest.TestCase):
    def setUp(self):
        print('OPERATIONAL_TEST_START ' + self.id(), file=sys.stderr, flush=True)
        faulthandler.dump_traceback_later(90)
        self.addCleanup(faulthandler.cancel_dump_traceback_later)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def fixture(self, **kw):
        self.assertTrue((SCRIPTS / 'deploy_chain.py').is_file(), 'staged deploy successor is missing')
        self.assertTrue((SCRIPTS / 'resume_paper.py').is_file(), 'staged resume successor is missing')
        return Fixture(self.root, **kw)

    def test_actual_entrypoints_commit_then_separately_authorize_resume(self):
        f = self.fixture()
        before = f.store.take()
        code, result = f.command()
        self.assertEqual((code, result['outcome']), (0, 'COMMITTED'), result)
        self.assertEqual(F.compare(before, f.store.take())['classification'], 'EXACT')
        self.assertEqual(J.inspect(f.chain.app)['status'], 'COMMITTED')
        machine = json.loads(f.machine.read_text())
        self.assertEqual(machine['paper']['desired_state'], 'STOPPED')
        code, result = f.command('resume_paper.py')
        self.assertEqual((code, result['outcome']), (0, 'ELIGIBLE'), result)
        self.assertEqual(json.loads(f.machine.read_text())['paper']['desired_state'], 'STOPPED')
        code, result = f.command('resume_paper.py', '--activate', '--acknowledgement', 'ARM_PAPER_ONLY_AUTOMATION')
        self.assertEqual((code, result['outcome']), (0, 'RESUMED'), result)
        self.assertEqual(json.loads(f.machine.read_text())['paper']['arming_id'], 'ARM-S04-SYNTHETIC')

    def test_active_hold_refuses_before_journal_and_source_mutation(self):
        f = self.fixture()
        f.hold.write_text('Status: ACTIVE\n')
        original = f.chain.tree.tree_bytes()
        code, result = f.command()
        self.assertEqual((code, result['outcome']), (2, 'REFUSED'), result)
        self.assertIn('hold', result['failed'])
        self.assertEqual(original, f.chain.tree.tree_bytes())
        self.assertFalse(J.journal_path(f.chain.app).exists())

    def test_missing_acceptance_refuses_before_source_mutation(self):
        f = self.fixture()
        f.acceptance.unlink()
        code, result = f.command()
        self.assertEqual(code, 2, result)
        self.assertIn('acceptance', result['failed'])
        self.assertFalse(J.journal_path(f.chain.app).exists())

    def test_nonflat_real_ledger_refuses(self):
        f = self.fixture(trades=OPEN_BOOK)
        before = f.store.take()
        code, result = f.command()
        self.assertEqual(code, 2, result)
        self.assertIn('account', result['failed'])
        self.assertEqual(F.compare(before, f.store.take())['classification'], 'EXACT')

    def test_one_stale_stream_refuses_despite_collecting_aggregate(self):
        f = self.fixture()
        body = json.loads(f.machine.read_text())
        body['market_supply']['targets'][0]['state'] = 'STALE'
        save(f.machine, body)
        code, result = f.command()
        self.assertEqual(code, 2, result)
        self.assertIn('streams', result['failed'])

    def test_competing_verification_refuses(self):
        f = self.fixture()
        f.change_machine(processes=[{'pid': 12, 'command': 'python verify_state_store.py --store synthetic'}])
        code, result = f.command()
        self.assertEqual(code, 2, result)
        self.assertIn('resources', result['failed'])

    def test_changed_package_payload_refuses_before_shutdown(self):
        f = self.fixture()
        p = f.chain.packages[1]
        path = p['rc'] / 'delta/src/market_platform_foundation/m0.py'
        path.write_bytes(b'unreviewed payload')
        code, result = f.command()
        self.assertEqual(code, 2, result)
        self.assertFalse(J.journal_path(f.chain.app).exists())
        self.assertTrue(json.loads(f.machine.read_text())['running'])

    def test_resume_never_interprets_deleted_journal_as_normal_startup(self):
        f = self.fixture()
        self.assertEqual(f.command()[0], 0)
        J.journal_path(f.chain.app).unlink()
        code, result = f.command('resume_paper.py')
        self.assertEqual(code, 2, result)
        self.assertIn('RELEASE_JOURNAL_MISSING', str(result))

    def test_resume_refuses_financial_divergence_without_repair(self):
        f = self.fixture()
        self.assertEqual(f.command()[0], 0)
        f.store.sql("UPDATE paper_sessions SET starting_cash_minor=starting_cash_minor+1")
        changed = f.store.take()
        code, result = f.command('resume_paper.py', '--activate', '--acknowledgement', 'ARM_PAPER_ONLY_AUTOMATION')
        self.assertEqual(code, 2, result)
        self.assertIn('FINANCIAL', str(result))
        self.assertEqual(F.compare(changed, f.store.take())['classification'], 'EXACT')

    def test_keeper_refuses_a_missing_journal_with_durable_release_evidence(self):
        f = self.fixture()
        self.assertEqual(f.command()[0], 0)
        J.journal_path(f.chain.app).unlink()
        self.assertFalse(J.inspect(f.chain.app)['may_start_services'])

    def test_resume_rehashes_checkpoint_content_instead_of_trusting_its_hash_field(self):
        f = self.fixture()
        self.assertEqual(f.command()[0], 0)
        binding = json.loads((J.release_dir(f.chain.app) / 'OPERATIONAL.json').read_text())
        path = Path(binding['checkpoint'])
        body = json.loads(path.read_text())
        body['account_id'] = 'edited checkpoint'
        save(path, body)
        code, result = f.command('resume_paper.py')
        self.assertEqual(code, 2, result)
        self.assertIn('CHECKPOINT_IDENTITY_INVALID', str(result))

    def test_resume_refuses_deleted_installer_record(self):
        f = self.fixture()
        self.assertEqual(f.command()[0], 0)
        (Path(f.chain.packages[0]['preimage_dir']) / 'APPLIED.json').unlink()
        code, result = f.command('resume_paper.py')
        self.assertEqual(code, 2, result)
        self.assertIn('INSTALLATION_RECORD', str(result))

    def test_resume_refuses_a_conflicting_writer(self):
        f = self.fixture()
        self.assertEqual(f.command()[0], 0)
        f.change_machine(processes=[{'pid': 21, 'command': 'synthetic writer', 'ledger_writer': True}])
        self.assertEqual(f.command('resume_paper.py', '--activate', '--acknowledgement', 'ARM_PAPER_ONLY_AUTOMATION')[0], 2)

    def test_owner_lock_prevents_a_second_deploy(self):
        f = self.fixture()
        from tools.release_candidate.sprint04_v1.binding import Owner
        with Owner(f.chain.app):
            code, result = f.command()
        self.assertEqual(code, 2, result)
        self.assertIn('RELEASE_OWNER_LOCK_BUSY', str(result))
        self.assertFalse(J.journal_path(f.chain.app).exists())

    def test_hold_changed_after_quiescence_abandons_before_installation(self):
        f = self.fixture()
        from tools.release_candidate.sprint04_v1.binding import OfflineMachine
        original = OfflineMachine.shutdown
        def shutdown(machine):
            original(machine)
            f.hold.write_text('Status: ACTIVE\n')
        with mock.patch.object(OfflineMachine, 'shutdown', shutdown):
            code, result = f.command()
        self.assertEqual(result['outcome'], 'ABANDONED', result)
        self.assertIn('hold', result['reason'])
        self.assertFalse(any(Path(p['preimage_dir']).exists() for p in f.chain.packages))

    def test_stop_acknowledgement_without_quiescence_never_installs(self):
        f = self.fixture()
        from tools.release_candidate.sprint04_v1.binding import OfflineMachine
        with mock.patch.object(OfflineMachine, 'shutdown', lambda machine: None):
            code, result = f.command()
        self.assertEqual(result['outcome'], 'ABANDONED', result)
        self.assertFalse(any(Path(p['preimage_dir']).exists() for p in f.chain.packages))

    def test_recovery_refuses_a_different_manifest_before_restoring_anything(self):
        f = self.fixture()
        from tools.release_candidate.sprint04_v1.binding import Operations
        with mock.patch.object(Operations, 'bring_up', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                f.command()
        manifest = f.chain.packages[0]['rc'] / 'RC_MANIFEST.json'
        manifest.write_text(manifest.read_text() + ' ')
        code, result = f.command('deploy_chain.py', '--recover')
        self.assertEqual(code, 2, result)
        self.assertFalse(any((Path(p['preimage_dir']) / 'ROLLED_BACK.json').exists() for p in f.chain.packages))

    def test_recovery_does_not_start_under_an_active_planned_hold(self):
        f = self.fixture()
        from tools.release_candidate.sprint04_v1.binding import Operations
        with mock.patch.object(Operations, 'bring_up', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                f.command()
        f.hold.write_text('Status: ACTIVE\n')
        code, result = f.command('deploy_chain.py', '--recover')
        self.assertEqual(code, 2, result)
        self.assertFalse(any((Path(p['preimage_dir']) / 'ROLLED_BACK.json').exists() for p in f.chain.packages))

    def test_unreferenced_store_set_cannot_omit_stream_receipts(self):
        f = self.fixture()
        f.config['stores'] = {'state': str(f.store.path), 'coverage': str(f.stream)}
        f.write()
        code, result = f.command()
        self.assertEqual(code, 2, result)
        self.assertIn('STATE_AND_STREAM_STORES_REQUIRED', str(result))

    def test_manifest_cannot_write_release_control_state(self):
        f = self.fixture()
        package = f.chain.packages[0]
        manifest = package['manifest']
        payload = package['rc'] / 'delta/.local/release/JOURNAL.json'
        payload.parent.mkdir(parents=True)
        payload.write_bytes(b'{}')
        manifest['files'].append({'path': '.local/release/JOURNAL.json', 'sha256': digest(b'{}'), 'serving_preimage_sha256': None})
        path = package['rc'] / 'RC_MANIFEST.json'
        save(path, manifest)
        f.config['plan']['packages'][0]['manifest_sha256'] = digest(path.read_bytes())
        f.write()
        code, result = f.command()
        self.assertEqual(code, 2, result)
        self.assertFalse(J.journal_path(f.chain.app).exists())

    def test_receipt_failures_refuse_at_the_actual_entrypoint(self):
        f = self.fixture()
        path = R.receipt_path(f.stream)
        original = path.read_bytes()
        for case in ('missing', 'malformed', 'expired', 'foreign', 'interrupted'):
            with self.subTest(case=case):
                path.write_bytes(original)
                R.status_path(f.stream).unlink(missing_ok=True)
                if case == 'missing':
                    path.unlink()
                elif case == 'malformed':
                    path.write_text('{bad')
                elif case == 'foreign':
                    path.write_bytes(R.receipt_path(f.store.path).read_bytes())
                elif case == 'expired':
                    receipt = json.loads(original)
                    receipt['checked_at_epoch'] -= 49 * 3600
                    save(path, receipt)
                else:
                    checked = json.loads(original)['checked_at_epoch']
                    save(R.status_path(f.stream), {'schema': R.STATUS_SCHEMA, 'pid': 1, 'label': 'killed-fixture',
                         'state': 'VERIFYING', 'started_epoch': checked + 3600, 'heartbeat_epoch': 1})
                code, result = f.command()
                self.assertEqual(code, 2, result)
                self.assertIn('receipts', result['failed'])
                self.assertFalse(J.journal_path(f.chain.app).exists())

    def test_each_nonterminal_order_status_refuses_without_cancellation(self):
        f = self.fixture()
        for state in ('SUBMITTED', 'CREATED', 'CANCEL_PENDING'):
            body = json.loads(f.machine.read_text())
            body['paper']['working_orders'] = [{'order_id': 'synthetic', 'state': state}]
            save(f.machine, body)
            code, result = f.command()
            self.assertEqual(code, 2, result)
            self.assertIn('account', result['failed'])
            self.assertEqual(json.loads(f.machine.read_text())['paper']['working_orders'][0]['state'], state)

    def test_post_install_financial_mismatch_is_a_failed_deploy_even_after_safe_source_rollback(self):
        f = self.fixture()
        from tools.release_candidate.sprint04_v1.binding import OfflineMachine
        original = OfflineMachine.bring_up
        changed = []
        def bring_up(machine):
            original(machine)
            if not changed:
                f.store.sql('UPDATE paper_sessions SET starting_cash_minor=starting_cash_minor+1')
                changed.append(True)
        with mock.patch.object(OfflineMachine, 'bring_up', bring_up):
            code, result = f.command()
        self.assertEqual(code, 2, result)
        self.assertEqual(result['outcome'], 'FAILED_UNCERTAIN')
        self.assertIn('FINANCIAL', result['reason'])
        self.assertEqual(f.command('resume_paper.py')[0], 2)


if __name__ == '__main__':
    unittest.main()
