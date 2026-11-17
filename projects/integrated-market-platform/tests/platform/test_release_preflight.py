"""Sprint 04 planned-release preflight: REL-13 receipts, REL-8 per-stream readiness, resource and I/O gates and the
combined decision. Disposable store files with receipts written by the real integrity_receipt module; stream evidence
in the shape of the captured /provider/health market_supply. No live store, port or process is read."""
from __future__ import annotations

import copy
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from market_platform_foundation.intelligence.inference.paper_automation import IntentState
from market_platform_foundation.local_state import integrity_receipt as R
from tools.release_candidate import financial_checkpoint as F
from tools.release_candidate import release_preflight as P

HOUR = 3600.0
NOW = 1_800_000_000.0
NS = 1_000_000_000


class ReceiptGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.state, self.stream = self.root / 'imp-state.sqlite3', self.root / 'imp-market-stream.sqlite3'
        for store in (self.state, self.stream):
            store.write_bytes(b'x' * 4096)
            R.write_receipt(store, elapsed_seconds=60, label='test-nightly')
        self.checked = R.read_receipt(self.state)['checked_at_epoch']
        self.boot = R.read_receipt(self.state)['boot_epoch']

    def gate(self, *, at=None, window=2 * HOUR, env=None, boot=None):
        return P.receipt_gate({'state': self.state, 'stream': self.stream}, receipts=R, window_seconds=window,
                              now=self.checked + 60 if at is None else at, boot=self.boot if boot is None else boot, env=env or {})

    def status(self, store, **fields):
        R.status_path(store).write_text(json.dumps({'schema': R.STATUS_SCHEMA, 'pid': 1, 'label': 'test', **fields}), encoding='utf-8')

    def test_fresh_receipts_valid_through_the_window_pass(self):
        gate = self.gate()
        self.assertTrue(gate['pass'], gate)
        self.assertEqual(gate['stores']['stream']['result'], 'ok')

    def test_missing_expired_and_expiring_receipts_refuse(self):
        R.receipt_path(self.stream).unlink()
        self.assertIn('stream:NO_RECEIPT', self.gate()['problems'])
        self.assertIn('state:RECEIPT_EXPIRED', self.gate(at=self.checked + 49 * HOUR)['problems'])
        # Valid now, but it would expire inside the release window: the restart would rescan the whole store.
        self.assertIn('state:RECEIPT_EXPIRES_DURING_RELEASE_WINDOW', self.gate(at=self.checked + 47 * HOUR)['problems'])

    def test_failed_malformed_and_foreign_receipts_refuse(self):
        R.invalidate(self.state, 'integrity failed', label='test')
        self.assertIn('state:RECEIPT_INVALIDATED', self.gate()['problems'])
        R.receipt_path(self.state).write_text('{"schema": "imp-store-verified/1.0.0", "result": "ok"', encoding='utf-8')
        self.assertIn('state:RECEIPT_MALFORMED', self.gate()['problems'])
        R.receipt_path(self.state).write_bytes(R.receipt_path(self.stream).read_bytes())  # another store's receipt
        problems = self.gate()['problems']
        self.assertIn('state:STORE_REPLACED', problems)
        self.assertIn('state:RECEIPT_NAMES_ANOTHER_STORE', problems)

    def test_a_timed_out_nightly_verification_is_not_success(self):
        # The production shape of 2026-11-04: an older ok receipt, then a check killed at the 3 h timeout.
        self.status(self.stream, state='VERIFYING', started_epoch=self.checked + 20 * HOUR, heartbeat_epoch=self.checked + 23 * HOUR)
        gate = self.gate(at=self.checked + 24 * HOUR)
        self.assertIn('stream:LAST_VERIFICATION_INTERRUPTED', gate['problems'])
        self.status(self.stream, state='DONE', result='database disk image is malformed', started_epoch=self.checked + 20 * HOUR,
                    heartbeat_epoch=self.checked + 21 * HOUR)
        self.assertIn('stream:LAST_VERIFICATION_FAILED:database disk image is malformed', self.gate(at=self.checked + 24 * HOUR)['problems'])
        self.status(self.stream, state='DONE', result='ok', started_epoch=self.checked, heartbeat_epoch=self.checked + 60)
        self.assertTrue(self.gate()['pass'])  # the check that wrote this receipt

    def test_a_competing_verification_reboot_or_age_override_refuses(self):
        self.status(self.state, state='VERIFYING', started_epoch=self.checked + 100, heartbeat_epoch=self.checked + 110)
        self.assertIn('state:COMPETING_VERIFICATION_ACTIVE', self.gate(at=self.checked + 120)['problems'])
        self.assertIn('stream:REBOOTED_SINCE_CHECK', self.gate(boot=self.boot + 4 * HOUR)['problems'])
        self.assertIn('RECEIPT_AGE_OVERRIDE_PRESENT', self.gate(env={'IMP_STATE_VERIFY_MAX_AGE_HOURS': '168'})['problems'])
        self.stream.unlink()
        self.assertIn('stream:STORE_MISSING', self.gate()['problems'])

    def test_the_gate_reads_only(self):
        before = {p.name: p.read_bytes() for p in self.root.iterdir()}
        for _ in range(3):
            self.gate()
        self.assertEqual({p.name: p.read_bytes() for p in self.root.iterdir()}, before)

    def test_planned_release_preflight_is_not_part_of_keeper_recovery(self):
        keeper = (Path(__file__).resolve().parents[2] / 'tools' / 'platform' / 'imp_keeper.py').read_text(encoding='utf-8')
        self.assertNotIn('release_preflight', keeper)
        self.assertNotIn('receipt_gate', keeper)


def supply(**overrides):
    """market_supply as /provider/health reported it at 2026-11-04 13:51Z (7/7 collecting), with overrides."""
    updated = NOW
    targets = [{'source': src, 'capability': cap, 'symbol': sym, 'state': 'COLLECTING', 'reason': None, 'subscription_requested': True,
                'subscription_active': True, 'committed_recently': True, 'last_commit_ns': int((updated - 2) * NS),
                'last_received_ns': int((updated - 2.1) * NS)}
               for src, cap, sym in (('kraken', 'CRYPTO_TRADES', 'XA01:0E22980FF7DD1901'), ('kraken', 'CRYPTO_TRADES', 'XA01:F879CBEBC0863EE6'),
                                     ('moomoo', 'US_EQUITY_L1', 'AAPL'), ('moomoo', 'US_EQUITY_L1', 'MSFT'), ('moomoo', 'US_EQUITY_L1', 'NVDA'),
                                     ('moomoo', 'US_EQUITY_L1', 'QQQ'), ('moomoo', 'US_EQUITY_L1', 'SPY'))]
    body = {'state': 'COLLECTING', 'stale_after_seconds': 300.0, 'updated_at': updated, 'reported_by': 'HEADLESS_CHILD_EVIDENCE',
            'providers': {'kraken': {'available': True, 'connection': 'CONNECTED', 'maintenance': False, 'recovery_pending': False,
                                     'session': {'data_expected': True, 'label': 'CONTINUOUS'}},
                          'moomoo': {'available': True, 'connection': 'CONNECTED', 'maintenance': False, 'recovery_pending': False,
                                     'session': {'data_expected': True, 'label': 'REGULAR'}}},
            'targets': targets, 'worker_alive': True,
            'writer': {'state': 'READY', 'error': None, 'backlog': 0, 'peak_backlog': 512, 'known_gaps': 881, 'unreconciled': 0,
                       'ownership': 'HELD'}}
    body.update(overrides)
    return body


def target(body, symbol):
    return next(t for t in body['targets'] if t['symbol'] == symbol)


class StreamReadinessTests(unittest.TestCase):
    def setUp(self):
        clock = mock.patch.object(P.time, 'time', return_value=NOW + 5)  # the snapshot was read 5 s after it was written
        clock.start()
        self.addCleanup(clock.stop)

    def test_all_required_streams_healthy(self):
        gate = P.stream_readiness(supply())
        self.assertTrue(gate['pass'], gate['problems'])
        self.assertEqual((gate['ready'], len(gate['streams'])), (7, 7))
        self.assertEqual(gate['streams']['moomoo:US_EQUITY_L1:AAPL']['commit_age_seconds'], 2.0)

    def test_one_required_stream_stale_with_an_aggregate_that_still_says_collecting(self):
        body = supply()
        target(body, 'NVDA').update(state='STALE', committed_recently=False, last_commit_ns=int((NOW - 900) * NS))
        gate = P.stream_readiness(body)
        self.assertFalse(gate['pass'])
        self.assertEqual(gate['problems'], ['moomoo:US_EQUITY_L1:NVDA:NOT_READY:STALE'])
        self.assertEqual(gate['aggregate'], 'COLLECTING')  # kept as evidence, never trusted on its own

    def test_an_optional_stream_may_be_unavailable(self):
        body = supply()
        target(body, 'QQQ').update(state='BLOCKED', reason='PROVIDER_REQUEST_FAILED', subscription_active=False)
        required = [(t['source'], t['capability'], t['symbol']) for t in body['targets'] if t['symbol'] != 'QQQ']
        gate = P.stream_readiness(body, required=required, optional=[('moomoo', 'US_EQUITY_L1', 'QQQ')])
        self.assertTrue(gate['pass'], gate['problems'])
        self.assertEqual(gate['streams']['moomoo:US_EQUITY_L1:QQQ']['status'], P.NOT_READY)
        self.assertFalse(P.stream_readiness(body)['pass'])  # required by default: every stream the collector was asked for

    def test_a_legitimately_closed_market_is_idle_not_healthy(self):
        body = supply()
        body['providers']['moomoo']['session'] = {'data_expected': False, 'label': 'CLOSED'}
        for t in body['targets'][2:]:
            t.update(state='SESSION_CLOSED', committed_recently=False, last_commit_ns=int((NOW - 50_000) * NS))
        gate = P.stream_readiness(body)
        self.assertTrue(gate['pass'], gate['problems'])
        self.assertEqual((gate['ready'], gate['idle_expected']), (2, 5))
        self.assertEqual(gate['streams']['moomoo:US_EQUITY_L1:SPY']['reason'], 'MARKET_CLOSED:CLOSED')
        body['providers']['moomoo'].update(connection='DISCONNECTED', available=False, recovery_pending=True)
        gate = P.stream_readiness(body)
        self.assertFalse(gate['pass'])
        self.assertIn('moomoo:US_EQUITY_L1:SPY:NOT_READY:PROVIDER_DISCONNECTED', gate['problems'])

    def test_collector_alive_but_one_stream_without_data(self):
        body = supply()
        target(body, 'MSFT').update(state='ACTIVE_NO_DATA', committed_recently=False, last_commit_ns=None)
        self.assertEqual(P.stream_readiness(body)['problems'], ['moomoo:US_EQUITY_L1:MSFT:NOT_READY:NO_DATA'])

    def test_missing_stream_and_missing_status(self):
        self.assertEqual(P.stream_readiness(None)['problems'], ['MARKET_SUPPLY_STATUS_MISSING'])
        gate = P.stream_readiness(supply(), required=[('moomoo', 'US_EQUITY_L1', 'IWM')])
        self.assertIn('moomoo:US_EQUITY_L1:IWM:UNKNOWN:STREAM_STATUS_MISSING', gate['problems'])
        no_writer = supply()
        no_writer.pop('writer')
        self.assertIn('WRITER_STATUS_MISSING', P.stream_readiness(no_writer)['problems'])

    def test_conflicting_timestamps(self):
        body = supply()
        target(body, 'SPY')['last_commit_ns'] = int((NOW + 30) * NS)
        self.assertIn('moomoo:US_EQUITY_L1:SPY:UNKNOWN:CONFLICTING_TIMESTAMPS:COMMIT_AFTER_OBSERVATION', P.stream_readiness(body)['problems'])
        body = supply()
        target(body, 'SPY')['last_commit_ns'] = int((NOW - 900) * NS)  # says fresh, is fifteen minutes old
        self.assertIn('moomoo:US_EQUITY_L1:SPY:UNKNOWN:CONFLICTING_EVIDENCE:COLLECTING_BUT_OLDER_THAN_STALE_LIMIT',
                      P.stream_readiness(body)['problems'])

    def test_an_unexpected_capture_gap_or_ingestion_failure(self):
        baseline = supply()
        later = supply()
        later['writer']['known_gaps'] = 885
        gate = P.stream_readiness(later, baseline=baseline)
        self.assertIn('UNEXPECTED_CAPTURE_GAP', gate['problems'])
        self.assertTrue(all(s['status'] == P.NOT_READY for s in gate['streams'].values()))
        failing = supply()
        failing['writer'].update(state='RETRYING', error='database is locked', unreconciled=12)
        problems = P.stream_readiness(failing)['problems']
        self.assertTrue({'WRITER_ERROR', 'WRITER_RETRYING', 'WRITER_UNRECONCILED_ROWS'} <= set(problems))

    def test_partial_readiness_lists_every_failing_stream(self):
        body = supply()
        for symbol in ('AAPL', 'MSFT'):
            target(body, symbol).update(state='STALE', committed_recently=False)
        gate = P.stream_readiness(body)
        self.assertEqual((gate['pass'], gate['ready'], len(gate['problems'])), (False, 5, 2))

    def test_expired_child_evidence_is_not_readiness(self):
        body = supply(reason='SUPPLY_STATUS_EXPIRED', state='STALE')
        for t in body['targets']:
            t.update(state='UNKNOWN', subscription_active=False, committed_recently=False)
        gate = P.stream_readiness(body)
        self.assertIn('SUPPLY_STATUS_EXPIRED', gate['problems'])
        self.assertEqual(gate['ready'], 0)

    def test_a_frozen_or_cached_snapshot_is_not_evidence_however_fresh_it_says_its_streams_are(self):
        gate = P.stream_readiness(supply(), observed_at=NOW + 301)  # internally consistent, but 301 s old when read
        self.assertFalse(gate['pass'])
        self.assertIn('SUPPLY_STATUS_STALE', gate['problems'])
        self.assertTrue(P.stream_readiness(supply(), observed_at=NOW + 299)['pass'])
        unreadable = P.stream_readiness(supply(updated_at='2026-11-04T23:00:00Z'))
        self.assertFalse(unreadable['pass'])
        self.assertIn('SUPPLY_UPDATED_AT_UNREADABLE', unreadable['problems'])


class ResourceGateTests(unittest.TestCase):
    FREE = {'C': 40_000_000_000, 'D': 150_000_000_000}

    def gate(self, processes=(), **kwargs):
        values = dict(disk_free=dict(self.FREE), replaced_bytes=2_000_000, memory_available=6 << 30, own_pid=10)
        values.update(kwargs)
        return P.resource_gate(None if processes is None else list(processes), **values)

    def test_quiet_machine_passes_and_reports_the_throughput_gap(self):
        gate = self.gate([{'pid': 1, 'command': r'D:\IMP\runtime\llama-server.exe --model qwen3-4b.gguf'},
                          {'pid': 10, 'command': r'python.exe deploy_chain.py --through keeper imp.py validate full'}])
        self.assertTrue(gate['pass'], gate['problems'])
        self.assertEqual(gate['disk_throughput'], 'NOT_MEASURED_NO_COUNTER_SOURCE')

    def test_competing_disk_work_refuses(self):
        rows = [{'pid': 2, 'command': r'"D:\IMP\runtime\python.exe" -B D:/IMP/app/tools/platform/verify_state_store.py --label nightly'},
                {'pid': 3, 'command': r'python.exe -I -B D:\IMP\continuation-20261103\harness-v2\guarded_test_v4.py --label x'},
                {'pid': 4, 'command': r'robocopy D:\IMP\state-normal E:\copy /E'}]
        gate = self.gate(rows)
        self.assertEqual(gate['problems'], ['COMPETING_IO:BULK_COPY', 'COMPETING_IO:STORE_VERIFICATION', 'COMPETING_IO:VALIDATION'])

    def test_unknowns_refuse(self):
        self.assertIn('PROCESS_INVENTORY_UNAVAILABLE', self.gate(None)['problems'])
        self.assertIn('MEMORY_UNMEASURED', self.gate(memory_available=None)['problems'])
        self.assertIn('DISK_D_FREE_UNMEASURED', self.gate(disk_free={'C': 1 << 40})['problems'])

    def test_low_disk_counts_the_pre_images_and_low_memory_refuses(self):
        self.assertIn('LOW_DISK_D', self.gate(disk_free={'C': 1 << 40, 'D': 5_000_000_000 + 3_000_000})['problems'])
        self.assertIn('LOW_DISK_C', self.gate(disk_free={'C': 1_000_000_000, 'D': 1 << 40})['problems'])
        self.assertIn('LOW_MEMORY', self.gate(memory_available=256 << 20)['problems'])


class IdentityAccountAndDecisionTests(unittest.TestCase):
    SERVING, C1, C2 = 'a' * 40, 'b' * 40, 'c' * 40

    def packages(self):
        return [{'name': 'one', 'manifest': {'commit': self.C1, 'baseline_commit': self.SERVING, 'conflicts': []}, 'verify': []},
                {'name': 'two', 'manifest': {'commit': self.C2, 'baseline_commit': self.C1, 'conflicts': []}, 'verify': None}]

    def test_candidate_identity(self):
        match = {'status': 'MATCH', 'source_revision': self.SERVING}
        gate = P.candidate_gate(serving_expected=self.SERVING, serving_build=match, packages=self.packages())
        self.assertEqual((gate['pass'], gate['final_revision']), (True, self.C2))
        self.assertIn('SERVING_TREE_NOT_VERIFIED:TREE_CHANGED_SINCE_BUILD', P.candidate_gate(
            serving_expected=self.SERVING, serving_build={'status': 'TREE_CHANGED_SINCE_BUILD'}, packages=self.packages())['problems'])
        self.assertIn('SERVING_REVISION_CHANGED', P.candidate_gate(
            serving_expected=self.SERVING, serving_build={**match, 'source_revision': self.C1}, packages=self.packages())['problems'])
        broken = self.packages()
        broken[1]['manifest']['baseline_commit'] = self.SERVING
        broken[0]['verify'] = ['PREIMAGE_CHANGED x']
        problems = P.candidate_gate(serving_expected=self.SERVING, serving_build=match, packages=broken)['problems']
        self.assertEqual(problems, ['one:TARGET_DOES_NOT_MATCH_PREIMAGES', f'two:BASELINE_IS_NOT_{self.C1[:8]}'])

    def test_acceptance_evidence(self):
        harness = '4097c775990008675c0e3fade96b3a5197c280a429c9af1edba7a3905e83de4b'
        self.assertEqual(P.acceptance_gate(None, final_revision=self.C2, harness_identity_sha256=harness)['problems'],
                         ['ACCEPTANCE_RECORD_MISSING'])
        record = {'candidate_revision': self.C1, 'accepted': True, 'harness_identity_sha256': harness}
        self.assertEqual(P.acceptance_gate(record, final_revision=self.C2, harness_identity_sha256=harness)['problems'],
                         ['ACCEPTANCE_FOR_ANOTHER_REVISION'])
        self.assertTrue(P.acceptance_gate({**record, 'candidate_revision': self.C2}, final_revision=self.C2,
                                          harness_identity_sha256=harness)['pass'])

    def test_flat_paused_account_under_the_known_policy(self):
        checkpoint = {'status': 'COMPLETE', 'account_id': 'ACC', 'controller': {'policy_id': 'PAP'}, 'sessions': {}, 'intents': {'unresolved': []}}
        paper = {'desired_state': 'STOPPED', 'status': 'STOPPED', 'worker_alive': False, 'open_positions': 0, 'positions': 0,
                 'working_orders': 0, 'carry_pending': [], 'emergency': None, 'policy_id': 'PAP'}
        gate = lambda c, p: P.account_gate(c, p, account_id='ACC', policy_id='PAP', flat_problems=F.flat_problems)  # noqa: E731
        self.assertTrue(gate(checkpoint, paper)['pass'])
        self.assertIn('PAPER_NOT_PAUSED', gate(checkpoint, {**paper, 'worker_alive': True})['problems'])
        self.assertIn('PAPER_NOT_FLAT', gate(checkpoint, {**paper, 'positions': 1})['problems'])
        self.assertIn('UNRESOLVED_INTENTS:1', gate({**checkpoint, 'intents': {'unresolved': ['I']}}, paper)['problems'])
        self.assertIn('PAPER_POLICY_CHANGED', gate(checkpoint, {**paper, 'policy_id': 'OTHER'})['problems'])
        self.assertIn('FINANCIAL_CHECKPOINT_INCOMPLETE', gate({**checkpoint, 'status': 'INCOMPLETE'}, paper)['problems'])

    def test_intent_vocabulary_matches_the_platform(self):
        self.assertEqual(F.RESOLVED_INTENT_STATES | F.UNRESOLVED_INTENT_STATES, {str(s) for s in IntentState})

    def test_order_vocabulary_matches_the_platform_and_any_non_terminal_order_is_working(self):
        from market_platform_foundation.paper.contracts import ORDER_LIFECYCLE_TERMINAL_STATES

        self.assertEqual(F.TERMINAL_ORDER_STATES, set(ORDER_LIFECYCLE_TERMINAL_STATES))
        orders = [{'order_id': o, 'state': s} for o, s in (('a', 'SUBMITTED'), ('b', 'CANCEL_PENDING'), ('c', 'CREATED'),
                                                           ('d', 'A_STATE_NOT_KNOWN_HERE'), ('e', 'FILLED'), ('f', 'CANCELLED'),
                                                           ('g', 'RISK_REJECTED'))]
        checkpoint = {'sessions': {'S': {'status': 'OPEN', 'economic': {'positions': [], 'orders': orders}}}, 'intents': {'unresolved': []}}
        self.assertEqual(F.flat_problems(checkpoint), ['WORKING_ORDERS:4'])

    def test_rollback_plan_keeper_and_hold(self):
        same = {'release': 'r', 'schema_compatibility': {'store_schema_before': 13, 'store_schema_after': 13, 'ddl': False,
                                                          'migrations': [], 'older_reader_compatible': True}}
        migrating = copy.deepcopy(same)
        migrating['schema_compatibility'].update(store_schema_after=14, migrations=[14])
        self.assertTrue(P.rollback_plan_gate([same], backup_verified=False)['pass'])
        self.assertEqual(P.rollback_plan_gate([migrating], backup_verified=False)['problems'], ['SCHEMA_RELEASE_NEEDS_VERIFIED_BACKUP'])
        self.assertTrue(P.rollback_plan_gate([migrating], backup_verified=True)['pass'])
        self.assertEqual(P.rollback_plan_gate([{'release': 'old'}], backup_verified=True)['problems'], ['old:SCHEMA_COMPATIBILITY_UNDECLARED'])
        now = time.time()
        task = {'enabled': True}
        self.assertTrue(P.keeper_gate({'heartbeat_epoch': now - 20, 'paused': False}, now=now, task=task)['pass'])
        self.assertIn('KEEPER_HEARTBEAT_STALE', P.keeper_gate({'heartbeat_epoch': now - 600}, now=now, task=task)['problems'])
        self.assertIn('KEEPER_TASK_NOT_ENABLED', P.keeper_gate({'heartbeat_epoch': now}, now=now, task=None)['problems'])
        with tempfile.TemporaryDirectory() as folder:
            record = Path(folder) / 'HOLD-RECORD.md'
            record.write_text('# H-1a hold\n\n**Status: ACTIVE.** The founder decided H-1a.\n', encoding='utf-8')
            self.assertEqual(P.hold_gate(record)['problems'], ['HOLD_H1A_ACTIVE'])
            record.write_text('# H-1a hold\n\n**Status: LIFTED by the founder 2026-11-06.**\n', encoding='utf-8')
            self.assertTrue(P.hold_gate(record)['pass'])
            self.assertEqual(P.hold_gate(Path(folder) / 'missing.md')['problems'], ['HOLD_RECORD_UNREADABLE'])
            for wording in ('**Status:** ACTIVE', 'Status: ACTIVE', '**Status: Active**', '- status: active'):
                record.write_text(f'# H-1a hold\n\n{wording}\n', encoding='utf-8')
                self.assertEqual(P.hold_gate(record)['problems'], ['HOLD_H1A_ACTIVE'], wording)
            for wording in ('**Status: UNDER REVIEW**', 'No status line at all.', '**Status:** ~~ACTIVE~~ LIFTED?'):
                record.write_text(f'# H-1a hold\n\n{wording}\n', encoding='utf-8')
                self.assertFalse(P.hold_gate(record)['pass'], wording)  # only an explicit LIFTED passes
            self.assertEqual(P.hold_gate(None)['problems'], ['HOLD_RECORD_NOT_NAMED'])

    def test_go_needs_every_gate(self):
        passing = {name: {'pass': True, 'problems': []} for name in P.GATE_ORDER}
        self.assertEqual(P.evaluate(passing)['decision'], 'GO')
        partial = dict(passing)
        partial.pop('receipts')
        self.assertEqual((P.evaluate(partial)['decision'], P.evaluate(partial)['missing']), ('REFUSED', ['receipts']))
        failing = {**passing, 'streams': {'pass': False, 'problems': ['x:NOT_READY:STALE']}}
        decision = P.evaluate(failing)
        self.assertEqual((decision['decision'], decision['failed'], decision['problems']), ('REFUSED', ['streams'], {'streams': ['x:NOT_READY:STALE']}))


if __name__ == '__main__':
    unittest.main()
