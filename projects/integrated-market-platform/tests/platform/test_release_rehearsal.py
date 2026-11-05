"""Sprint 04 isolated release and rollback rehearsal: the whole planned-release contract (controlled_release.run /
recover / resume_gate) on a disposable two-package chain, a disposable application tree and a disposable Paper store,
with the real apply_release, build identity, journal, checkpoint and preflight code. Services are a fake that starts
only what the keeper's journal rule allows. Nothing here touches the serving tree, the live store, a port or a process.

Scenarios: A successful release, B refused preflight, C failure and kill during installation, D compatible rollback,
E incompatible rollback refused, F repeated recovery. ``REHEARSAL_EVIDENCE`` lines print each scenario's evidence."""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from market_platform_foundation.local_state import integrity_receipt as R
from market_platform_foundation.local_state.startup import session_record_from_ledger
from tests.platform.test_release_financial_checkpoint import POLICY, Store
from tests.platform.test_release_journal_rollback import CANDIDATE, SCHEMA_PY, SERVING, ReleaseTree, digest
from tests.platform.test_release_preflight import supply
from tests.trading_correctness.test_paper_short_selling import _Orders
from tools.release.write_build_identity import verify as identity_verify
from tools.release_candidate import apply_release as A
from tools.release_candidate import controlled_release as C
from tools.release_candidate import financial_checkpoint as F
from tools.release_candidate import release_journal as J
from tools.release_candidate import release_preflight as P

FINAL = '3' * 40
HARNESS = '4097c775990008675c0e3fade96b3a5197c280a429c9af1edba7a3905e83de4b'


class Chain:
    """SERVING -> package 'first' (CANDIDATE, 4 files) -> package 'second' (FINAL, 1 file on top of the first)."""

    def __init__(self, root: Path, *, declaration='same', release_reader=None):
        self.tree = ReleaseTree(root, declaration=declaration, release_reader=release_reader)
        self.app = self.tree.app
        self.serving_bytes = self.tree.tree_bytes()
        rel = 'src/market_platform_foundation/m0.py'
        old, new = self.tree.files[rel][1], b'NEWER_0 = 3\n'
        rc2 = root / 'rc2'
        (rc2 / 'delta' / rel).parent.mkdir(parents=True)
        (rc2 / 'delta' / rel).write_bytes(new)
        second = {'release': 'rehearsal-second', 'commit': FINAL, 'baseline_commit': CANDIDATE, 'conflicts': [], 'preserve': [],
                  'files': [{'path': rel, 'sha256': digest(new), 'serving_preimage_sha256': digest(old), 'status': 'replaced'}],
                  'schema_compatibility': copy.deepcopy(self.tree.manifest.get('schema_compatibility'))}
        if second['schema_compatibility'] and second['schema_compatibility'].get('migrations'):
            after = second['schema_compatibility']['store_schema_after']
            second['schema_compatibility'].update(store_schema_before=after, migrations=[])
        (rc2 / 'RC_MANIFEST.json').write_text(json.dumps(second, indent=1), encoding='utf-8')
        self.packages = []
        for name, rc, manifest in (('first', self.tree.rc, self.tree.manifest), ('second', rc2, second)):
            self.packages.append({'name': name, 'commit': manifest['commit'], 'rc': rc, 'manifest': manifest,
                                  'manifest_sha256': hashlib.sha256((rc / 'RC_MANIFEST.json').read_bytes()).hexdigest(),
                                  'preimage_dir': str(root / f'preimage-{name}-{manifest["commit"][:8]}')})


class RehearsalOps:
    """The machine as controlled_release sees it. ``fail`` injects one failure by step name."""

    def __init__(self, root: Path, chain: Chain, store: Store):
        self.root, self.chain, self.store = root, chain, store
        self.running, self.calls, self.saved, self.fail = True, [], {}, {}
        self.paper = {'desired_state': 'STOPPED', 'status': 'STOPPED', 'worker_alive': False, 'open_positions': 0, 'positions': 0,
                      'working_orders': 0, 'carry_pending': [], 'emergency': None, 'policy_id': POLICY}
        self.processes = [{'pid': 50, 'command': r'pythonw.exe imp_keeper.py run'}]
        self.supply = supply(updated_at=time.time())
        for t in self.supply['targets']:
            t.update(last_commit_ns=int((time.time() - 2) * 1e9), last_received_ns=int((time.time() - 2.1) * 1e9))
        self.state_store, self.stream_store = root / 'imp-state.sqlite3', root / 'imp-market-stream.sqlite3'
        for path in (self.state_store, self.stream_store):
            path.write_bytes(b'x' * 1024)
            R.write_receipt(path, elapsed_seconds=10, label='rehearsal')
        self.receipt_now = None
        self.acceptance = {'candidate_revision': FINAL, 'accepted': True, 'harness_identity_sha256': HARNESS}
        self.backup_verified = False
        self.hold = root / 'HOLD-RECORD.md'
        self.hold.write_text('**Status: LIFTED by the founder (rehearsal fixture).**\n', encoding='utf-8')

    def _step(self, name):
        self.calls.append(name)
        action = self.fail.get(name)
        if action is not None:
            self.fail.pop(name)
            action()

    # --- Operations
    def paper_summary(self):
        self._step('paper_summary')
        return dict(self.paper)

    def checkpoint(self, label):
        self._step(f'checkpoint:{label}')
        return F.take(self.store.path, self.store.account)

    def _receipts(self):
        return P.receipt_gate({'state': self.state_store, 'stream': self.stream_store}, receipts=R, window_seconds=3600,
                              now=self.receipt_now, env={})

    def _resources(self):
        return P.resource_gate(self.processes, disk_free={'C': 1 << 40, 'D': 1 << 40}, replaced_bytes=1024, memory_available=8 << 30)

    def preflight_gates(self, *, checkpoint, paper):
        self._step('preflight_gates')
        build = identity_verify(self.chain.app)
        packages = [{'name': p['name'], 'manifest': p['manifest'], 'verify': A.verify(self.chain.app, p['manifest'], None) if i == 0 else None}
                    for i, p in enumerate(self.chain.packages)]
        candidate = P.candidate_gate(serving_expected=SERVING, serving_build=build, packages=packages)
        return {'candidate': candidate,
                'acceptance': P.acceptance_gate(self.acceptance, final_revision=candidate['final_revision'], harness_identity_sha256=HARNESS),
                'receipts': self._receipts(), 'streams': P.stream_readiness(self.supply),
                'account': P.account_gate(checkpoint, paper, account_id=self.store.account, policy_id=POLICY, flat_problems=F.flat_problems),
                'resources': self._resources(),
                'rollback_plan': P.rollback_plan_gate([p['manifest'] for p in self.chain.packages], backup_verified=self.backup_verified),
                'keeper': P.keeper_gate({'heartbeat_epoch': time.time(), 'paused': False}, now=time.time(), task={'enabled': True}),
                'hold': P.hold_gate(self.hold)}

    def recheck_gates(self):
        self._step('recheck_gates')
        return {'receipts': self._receipts(), 'resources': self._resources()}

    def shutdown(self):
        self._step('shutdown')
        self.running = False

    def bring_up(self):
        self._step('bring_up')
        verdict = J.inspect(self.chain.app)  # what the keeper would decide
        if not verdict['may_start_services']:
            raise C.ReleaseStop(f"KEEPER_WITHHELD:{verdict['status']}")
        self.running = True

    def services_stopped(self):
        return not self.running

    def _package(self, package):
        return next(p for p in self.chain.packages if p['name'] == package['name'])

    def verify_package(self, package):
        self._step(f"verify:{package['name']}")
        p = self._package(package)
        if hashlib.sha256((p['rc'] / 'RC_MANIFEST.json').read_bytes()).hexdigest() != package['manifest_sha256']:
            return ['MANIFEST_CHANGED_SINCE_PREPARED']
        return A.verify(self.chain.app, p['manifest'], None)

    def apply_package(self, package):
        self._step(f"apply:{package['name']}")
        p = self._package(package)
        record = A.apply(self.chain.app, Path(package['preimage_dir']), p['manifest'], rc=p['rc'], state_db=self.store.path)
        wrong = A.applied_state(self.chain.app, p['manifest'])
        return {'applied': record['complete'] and not wrong, 'replaced': len(record['replaced']), 'files_not_equal_to_release': wrong}

    def rollback_eligibility(self, package):
        self._step(f"eligibility:{package['name']}")
        return A.rollback_eligibility(self.chain.app, Path(package['preimage_dir']), self._package(package)['manifest'], self.store.path)

    def rollback_package(self, package):
        self._step(f"rollback:{package['name']}")
        return A.rollback(self.chain.app, Path(package['preimage_dir']), self._package(package)['manifest'])

    def build_verify(self):
        return identity_verify(self.chain.app)

    def save(self, name, body):
        self.saved[name] = json.loads(json.dumps(body, default=str))


class RehearsalCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def setup_release(self, **chain_kwargs):
        self.chain = Chain(self.root / 'install', **chain_kwargs)
        self.store = Store(self.root / 'install' / 'paper-state.sqlite3')
        self.ops = RehearsalOps(self.root, self.chain, self.store)
        self.plan = {'release': 'rehearsal', 'from_revision': SERVING, 'account_id': self.store.account, 'policy_id': POLICY,
                     'packages': [{k: p[k] for k in ('name', 'commit', 'manifest_sha256', 'preimage_dir')} for p in self.chain.packages]}
        self.initial = F.take(self.store.path, self.store.account)

    def phases(self):
        path = J.release_dir(self.chain.app) / J.HISTORY
        if not path.exists():
            return []
        return [h['phase'] for h in map(json.loads, path.read_text(encoding='utf-8').splitlines()) if h['event'] == 'PHASE']

    def evidence(self, scenario, outcome, **extra):
        identity = identity_verify(self.chain.app)
        record = {'scenario': scenario, 'starting_revision': SERVING, 'candidate_revisions': [p['commit'] for p in self.chain.packages],
                  'outcome': outcome, 'phases': self.phases(), 'journal': J.inspect(self.chain.app),
                  'preflight': (self.ops.saved.get('00-preflight.json') or {}).get('decision'),
                  'preflight_failed': (self.ops.saved.get('00-preflight.json') or {}).get('failed'),
                  'initial_checkpoint_sha256': self.initial['checkpoint_sha256'],
                  'final_identity': {k: identity.get(k) for k in ('status', 'source_revision')},
                  'final_cash_minor': F.take(self.store.path, self.store.account)['sessions'][self.store.ledger.session_id]['economic']['ledger']['cash_minor'],
                  'parity_vs_initial': F.compare(self.initial, F.take(self.store.path, self.store.account))['classification'],
                  'steps': self.ops.calls, **extra}
        print('REHEARSAL_EVIDENCE ' + json.dumps(record, sort_keys=True, default=str))
        return record


class SuccessfulReleaseTests(RehearsalCase):
    def test_A_compatible_release_commits_and_only_then_may_resume(self):
        self.setup_release()
        outcome = C.run(self.chain.app, self.ops, plan=self.plan)
        self.assertEqual(outcome['outcome'], J.COMMITTED, outcome)
        self.assertEqual(self.phases(), [J.PREPARED, J.INSTALLING, J.FILES_APPLIED, J.VERIFIED, J.RECOVERY_CHECKED, J.COMMITTED])
        identity = identity_verify(self.chain.app)
        self.assertEqual((identity['status'], identity['source_revision']), ('MATCH', FINAL))
        self.assertEqual((self.chain.app / 'src/market_platform_foundation/m0.py').read_bytes(), b'NEWER_0 = 3\n')
        self.assertEqual(self.ops.saved['10-parity-preflight-to-stopped.json']['classification'], 'EXACT')
        self.assertEqual(self.ops.saved['40-parity-stopped-to-after.json']['classification'], 'EXACT')
        self.assertEqual(self.ops.calls.index('shutdown') < self.ops.calls.index('apply:first') < self.ops.calls.index('bring_up'), True)
        self.assertEqual(F.compare(self.initial, F.take(self.store.path, self.store.account))['classification'], 'EXACT')
        self.assertEqual(self.ops.paper['desired_state'], 'STOPPED')  # the release itself never starts Paper
        gate = C.resume_gate(self.chain.app, readiness=P.stream_readiness(self.ops.supply),
                             parity=F.compare(self.initial, F.take(self.store.path, self.store.account)))
        self.assertTrue(gate['pass'], gate)
        self.assertFalse(J.apply_marker_path(self.chain.app).exists())
        self.evidence('A-successful-release', outcome['outcome'], resume_gate=gate['pass'])


class RefusedPreflightTests(RehearsalCase):
    def refused(self, label, mutate, expected_gate):
        self.setUp()
        self.setup_release()
        mutate(self)
        tree_before, store_before = self.chain.tree.tree_bytes(), self.store.path.read_bytes()
        outcome = C.run(self.chain.app, self.ops, plan=self.plan)
        self.assertEqual(outcome['outcome'], 'REFUSED', outcome)
        self.assertIn(expected_gate, outcome['failed'])
        self.assertEqual(self.chain.tree.tree_bytes(), tree_before)
        self.assertEqual(self.store.path.read_bytes(), store_before)
        self.assertNotIn('shutdown', self.ops.calls)
        self.assertFalse(J.journal_path(self.chain.app).exists())
        self.assertFalse(any(Path(p['preimage_dir']).exists() for p in self.plan['packages']))
        self.assertTrue(self.ops.running)
        self.evidence(f'B-refused-{label}', outcome['outcome'], failed=outcome['failed'], problems=outcome['problems'])

    def test_B_refusals_change_nothing(self):
        def stale(case):
            case.ops.receipt_now = time.time() + 47 * 3600

        def open_position(case):
            case.store.ledger.persist_sink = None
            with case.store.open() as (_, repo):
                case.store.ledger.persist_sink = lambda current, events: repo.persist_paper_events(
                    session=session_record_from_ledger(current), events=events, idempotency_index=current.idempotency_index)
                orders = _Orders(case.store.ledger)
                orders.count = 10
                orders.submit('DDD', 'BUY', 5, '10.00')
            case.initial = F.take(case.store.path, case.store.account)

        def unknown_source(case):
            (case.chain.app / 'src/market_platform_foundation/m1.py').write_bytes(b'HOTFIXED_BY_HAND = 1\n')

        def stream_stale(case):
            case.ops.supply['targets'][3].update(state='STALE', committed_recently=False)

        def competing_io(case):
            case.ops.processes.append({'pid': 77, 'command': r'python.exe D:\IMP\app\tools\platform\verify_state_store.py'})

        def unaccepted(case):
            case.ops.acceptance = None

        for label, mutate, gate in (('stale-receipts', stale, 'receipts'), ('non-flat-account', open_position, 'account'),
                                    ('unknown-source-identity', unknown_source, 'candidate'), ('stream-not-ready', stream_stale, 'streams'),
                                    ('competing-disk-io', competing_io, 'resources'), ('no-acceptance-evidence', unaccepted, 'acceptance')):
            with self.subTest(case=label):
                self.refused(label, mutate, gate)

    def test_B_ledger_moving_between_preflight_and_stop_abandons_before_any_write(self):
        self.setup_release()
        tree_before = self.chain.tree.tree_bytes()

        def a_late_fill():
            with self.store.open() as (_, repo):
                self.store.ledger.persist_sink = lambda current, events: repo.persist_paper_events(
                    session=session_record_from_ledger(current), events=events, idempotency_index=current.idempotency_index)
                orders = _Orders(self.store.ledger)
                orders.count = 20
                orders.submit('EEE', 'BUY', 1, '10.00')
        self.ops.fail['shutdown'] = a_late_fill
        outcome = C.run(self.chain.app, self.ops, plan=self.plan)
        self.assertEqual((outcome['outcome'], outcome['reason']), (J.ABANDONED, 'LEDGER_MOVED_BEFORE_INSTALL:UNEXPECTED_FINANCIAL_DIFFERENCE'))
        self.assertEqual(self.phases(), [J.PREPARED, J.ABANDONED])
        self.assertEqual(self.chain.tree.tree_bytes(), tree_before)
        self.assertTrue(self.ops.running)  # services brought back on the unchanged build
        self.evidence('B-ledger-moved-before-install', outcome['outcome'], reason=outcome['reason'])

    def test_B_a_receipt_or_competing_scan_appearing_after_the_stop_abandons(self):
        self.setup_release()

        def scan_starts():
            self.ops.processes.append({'pid': 88, 'command': 'python verify_state_store.py --label manual'})
        self.ops.fail['recheck_gates'] = scan_starts
        outcome = C.run(self.chain.app, self.ops, plan=self.plan)
        self.assertEqual((outcome['outcome'], outcome['reason']), (J.ABANDONED, 'RECHECK_FAILED:resources'))
        self.assertEqual(identity_verify(self.chain.app)['source_revision'], SERVING)
        self.evidence('B-recheck-after-stop', outcome['outcome'], reason=outcome['reason'])


class InstallationFailureTests(RehearsalCase):
    def test_C_a_failed_second_package_rolls_the_whole_chain_back(self):
        self.setup_release()
        real = A.shutil.copyfile

        def fails_in_second(src, dst, *args, **kwargs):
            if 'rc2' in Path(src).parts:
                Path(dst).write_bytes(b'HALF')
                raise OSError('disk error mid-copy')
            return real(src, dst, *args, **kwargs)
        with mock.patch.object(A.shutil, 'copyfile', side_effect=fails_in_second):
            outcome = C.run(self.chain.app, self.ops, plan=self.plan)
        self.assertEqual(outcome['outcome'], J.ROLLED_BACK, outcome)
        self.assertEqual(self.phases(), [J.PREPARED, J.INSTALLING, J.ROLLBACK_REQUIRED, J.ROLLED_BACK])
        self.assertEqual(self.chain.tree.tree_bytes(), self.chain.serving_bytes)
        self.assertEqual(outcome['rolled_back'], ['first', 'second'])
        self.assertEqual(self.ops.calls.index('rollback:second') < self.ops.calls.index('rollback:first'), True)
        self.assertEqual(outcome['parity'], 'EXACT')
        self.assertEqual(self.ops.paper['desired_state'], 'STOPPED')
        self.evidence('C-failed-install-rolled-back', outcome['outcome'], reason=outcome['reason'])

    def test_C_a_release_process_killed_mid_install_is_never_started_or_resumed(self):
        self.setup_release()
        real = A.shutil.copyfile

        def killed(src, dst, *args, **kwargs):
            if 'rc2' in Path(src).parts:
                raise KeyboardInterrupt  # the release process dies: no handler runs
            return real(src, dst, *args, **kwargs)
        with mock.patch.object(A.shutil, 'copyfile', side_effect=killed), self.assertRaises(KeyboardInterrupt):
            C.run(self.chain.app, self.ops, plan=self.plan)
        status = J.inspect(self.chain.app)
        self.assertEqual((status['status'], status['may_start_services'], status['may_resume_paper']), ('INCOMPLETE', False, False))
        with self.assertRaisesRegex(C.ReleaseStop, 'KEEPER_WITHHELD'):
            self.ops.bring_up()  # an unattended restart refuses the half-installed tree
        self.assertFalse(C.resume_gate(self.chain.app, readiness=P.stream_readiness(self.ops.supply),
                                       parity=F.compare(self.initial, F.take(self.store.path, self.store.account)))['pass'])
        self.ops.running = False
        recovered = C.recover(self.chain.app, self.ops, plan=self.plan)
        self.assertEqual(recovered['outcome'], J.ROLLED_BACK, recovered)
        self.assertEqual(self.chain.tree.tree_bytes(), self.chain.serving_bytes)
        self.assertEqual(J.inspect(self.chain.app)['status'], J.ROLLED_BACK)
        self.evidence('C-killed-mid-install-then-recovered', recovered['outcome'], journal_at_kill=status)


class RollbackTests(RehearsalCase):
    def test_D_compatible_rollback_after_a_failed_post_start_check_preserves_history(self):
        self.setup_release()

        def new_build_starts_paper():
            self.ops.paper['desired_state'] = 'RUNNING'
        self.ops.fail['checkpoint:40-after'] = new_build_starts_paper
        outcome = C.run(self.chain.app, self.ops, plan=self.plan)
        self.assertEqual((outcome['outcome'], outcome['reason']), (J.ROLLED_BACK, 'PAPER_STATE_CHANGED_AFTER_START'))
        self.assertEqual(self.phases(), [J.PREPARED, J.INSTALLING, J.FILES_APPLIED, J.VERIFIED, J.ROLLBACK_REQUIRED, J.ROLLED_BACK])
        self.assertEqual({k: v['classification'] for k, v in self.ops.saved['90-rollback-eligibility.json'].items()},
                         {'first': 'NO_SCHEMA_CHANGE', 'second': 'NO_SCHEMA_CHANGE'})
        self.assertEqual(self.chain.tree.tree_bytes(), self.chain.serving_bytes)
        self.assertEqual(outcome['parity'], 'EXACT')
        self.assertEqual(F.compare(self.initial, F.take(self.store.path, self.store.account))['classification'], 'EXACT')
        self.evidence('D-compatible-rollback', outcome['outcome'], reason=outcome['reason'],
                      eligibility=self.ops.saved['90-rollback-eligibility.json'])

    def test_D_a_new_build_that_moved_the_ledger_is_rolled_back_without_deleting_history(self):
        self.setup_release()
        def new_build_trades():
            with self.store.open() as (_, repo):
                self.store.ledger.persist_sink = lambda current, events: repo.persist_paper_events(
                    session=session_record_from_ledger(current), events=events, idempotency_index=current.idempotency_index)
                orders = _Orders(self.store.ledger)
                orders.count = 30
                orders.submit('FFF', 'BUY', 1, '10.00')
                orders.submit('FFF', 'SELL', 1, '10.00')
        self.ops.fail['checkpoint:40-after'] = new_build_trades
        outcome = C.run(self.chain.app, self.ops, plan=self.plan)
        self.assertEqual((outcome['outcome'], outcome['reason']), (J.FAILED_UNCERTAIN, 'FINANCIAL_PARITY:UNEXPECTED_FINANCIAL_DIFFERENCE'))
        after = F.take(self.store.path, self.store.account)
        session = after['sessions'][self.store.ledger.session_id]
        self.assertEqual(session['events']['chain'][:len(self.initial['sessions'][self.store.ledger.session_id]['events']['chain'])],
                         self.initial['sessions'][self.store.ledger.session_id]['events']['chain'])
        self.assertGreater(session['events']['count'], self.initial['sessions'][self.store.ledger.session_id]['events']['count'])
        self.assertEqual(outcome['parity'], 'UNEXPECTED_FINANCIAL_DIFFERENCE')  # recorded, not repaired
        gate = C.resume_gate(self.chain.app, readiness=P.stream_readiness(self.ops.supply), parity=F.compare(self.initial, after))
        self.assertFalse(gate['pass'])
        self.assertIn('FINANCIAL_PARITY:UNEXPECTED_FINANCIAL_DIFFERENCE', gate['problems'])
        self.evidence('D-rollback-history-preserved', outcome['outcome'], reason=outcome['reason'], resume_gate=gate['problems'])

    def test_E_incompatible_rollback_is_refused_and_the_account_is_untouched(self):
        declaration = {'store_schema_before': 13, 'store_schema_after': 14, 'ddl': True, 'migrations': [14], 'older_reader_compatible': True}
        self.setup_release(declaration=declaration, release_reader=14)
        self.ops.backup_verified = True  # the schema release's own preflight requirement

        def new_build_migrates_then_fails():
            with closing(sqlite3.connect(self.store.path)) as conn:
                conn.execute("INSERT INTO schema_meta VALUES (14, '2026-11-04T23:00:00Z')")
                conn.commit()
            self.ops.paper['policy_id'] = 'PAP-SOMETHING-ELSE'
        self.ops.fail['checkpoint:40-after'] = new_build_migrates_then_fails
        events_before = self.initial['sessions'][self.store.ledger.session_id]['events']
        outcome = C.run(self.chain.app, self.ops, plan=self.plan)
        self.assertEqual((outcome['outcome'], outcome['rollback_reason']), (J.FAILED_UNCERTAIN, 'ROLLBACK_NOT_ESTABLISHED_SAFE'))
        self.assertEqual(outcome['refused']['first'][0], 'OLDER_READER_REFUSES_NEWER_SCHEMA')
        self.assertFalse(any(c.startswith('rollback:') for c in self.ops.calls))
        identity = identity_verify(self.chain.app)
        self.assertEqual((identity['status'], identity['source_revision']), ('MATCH', FINAL))  # not downgraded
        after = F.take(self.store.path, self.store.account)
        self.assertEqual(after['sessions'][self.store.ledger.session_id]['events'], events_before)
        self.assertEqual(after['store_schema_version'], 14)
        status = J.inspect(self.chain.app)
        self.assertEqual((status['status'], status['may_start_services']), ('INCOMPLETE', False))
        self.assertEqual(C.recover(self.chain.app, self.ops, plan=self.plan)['outcome'], 'OWNER_REQUIRED')
        self.evidence('E-incompatible-rollback-refused', outcome['outcome'], refused=outcome['refused'])


class RepeatedRecoveryTests(RehearsalCase):
    def test_F_recovery_is_idempotent_including_after_a_kill_mid_rollback(self):
        self.setup_release()

        def killed_after_verification():
            raise KeyboardInterrupt
        self.ops.fail['bring_up'] = killed_after_verification
        with self.assertRaises(KeyboardInterrupt):
            C.run(self.chain.app, self.ops, plan=self.plan)
        self.assertEqual(J.inspect(self.chain.app)['phase'], J.VERIFIED)
        store_before = self.store.path.read_bytes()
        real = A.rollback

        def killed_mid_rollback(*args, **kwargs):
            raise KeyboardInterrupt
        with mock.patch.object(A, 'rollback', side_effect=killed_mid_rollback), self.assertRaises(KeyboardInterrupt):
            C.recover(self.chain.app, self.ops, plan=self.plan)
        self.assertEqual(J.inspect(self.chain.app)['phase'], J.ROLLBACK_REQUIRED)
        outcomes = [C.recover(self.chain.app, self.ops, plan=self.plan)['outcome'] for _ in range(3)]
        self.assertEqual(outcomes, [J.ROLLED_BACK, 'NOTHING_TO_RECOVER', 'NOTHING_TO_RECOVER'])
        self.assertEqual(self.chain.tree.tree_bytes(), self.chain.serving_bytes)
        self.assertEqual(self.store.path.read_bytes(), store_before)  # recovery never writes the account
        self.assertEqual(F.compare(self.initial, F.take(self.store.path, self.store.account))['classification'], 'EXACT')
        self.assertEqual(self.phases(), [J.PREPARED, J.INSTALLING, J.FILES_APPLIED, J.VERIFIED, J.ROLLBACK_REQUIRED, J.ROLLED_BACK])
        self.evidence('F-repeated-recovery', outcomes[-1], outcomes=outcomes)
        self.assertIs(A.rollback, real)

    def test_F_a_chain_rollback_killed_part_way_resumes_with_what_is_not_yet_undone(self):
        self.setup_release()

        def killed_after_verification():
            raise KeyboardInterrupt
        self.ops.fail['bring_up'] = killed_after_verification
        with self.assertRaises(KeyboardInterrupt):
            C.run(self.chain.app, self.ops, plan=self.plan)
        real, first_restores = shutil.copy2, []

        def killed_inside_the_first_packages_rollback(src, dst, *args, **kwargs):
            if 'preimage-first-' in str(src):
                first_restores.append(dst)
                if len(first_restores) == 2:
                    raise KeyboardInterrupt  # 'second' fully undone, 'first' partly: a mixed tree
            return real(src, dst, *args, **kwargs)
        with mock.patch.object(A.shutil, 'copy2', side_effect=killed_inside_the_first_packages_rollback), \
                self.assertRaises(KeyboardInterrupt):
            C.recover(self.chain.app, self.ops, plan=self.plan)
        status = J.inspect(self.chain.app)
        self.assertEqual((status['status'], status['reason'], status['may_start_services']), ('INCOMPLETE', 'APPLY_IN_PROGRESS', False))
        with self.assertRaisesRegex(C.ReleaseStop, 'KEEPER_WITHHELD'):
            self.ops.bring_up()  # the mixed tree is not started
        self.ops.calls.clear()
        outcome = C.recover(self.chain.app, self.ops, plan=self.plan)
        self.assertEqual(outcome['outcome'], J.ROLLED_BACK, outcome)
        self.assertIn('rollback:first', self.ops.calls)
        self.assertNotIn('rollback:second', self.ops.calls)  # not re-undone over a partly restored tree
        self.assertEqual(self.chain.tree.tree_bytes(), self.chain.serving_bytes)
        self.assertEqual(J.inspect(self.chain.app)['status'], J.ROLLED_BACK)
        self.assertEqual(C.recover(self.chain.app, self.ops, plan=self.plan)['outcome'], 'NOTHING_TO_RECOVER')
        self.evidence('F-chain-rollback-killed-between-packages', outcome['outcome'], journal_at_kill=status)


if __name__ == '__main__':
    unittest.main()
