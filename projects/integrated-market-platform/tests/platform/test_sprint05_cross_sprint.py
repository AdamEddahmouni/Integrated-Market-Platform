"""S05: sibling-branch capabilities exercised together on synthetic stores only.

Breaks caught: lost provenance during recovery; duplicated persisted order/fill;
checkpoint replay borrowing incompatible source; config reaching production paths.
Historical BIYA replay is used only by the existing fixture loader.
"""
from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from tests.trading_correctness import test_decision_evidence_continuity as evidence
from tests.trading_correctness.test_paper_automation import AutoBase
from tests.platform.test_sprint04_operational_binding import Fixture
from tools.release_candidate import financial_checkpoint as F, release_journal as J
from tools.release_candidate.sprint04_v1 import binding as B


def save_result(name, body):
    (Path(tempfile.gettempdir()) / (name + '.json')).write_text(json.dumps(body, indent=2, default=str), encoding='utf-8')


class CrossSprintRecoveryTests(evidence.PinnedProvenance, AutoBase):
    def setUp(self):
        super().setUp()
        self.auto.provider = self.auto.ai.provider = evidence.ReportingProvider()

    def check_recovery(self, volume, quantity):
        a = self.auto
        self.feed.volume = volume
        a.quote('AAPL', 150, 2)
        a.opportunity('AAPL')
        a.go()
        a.cycle()
        a.select('AAPL')
        outcomes = [o for _ in range(2) for o in a.cycle()['actions']]
        submitted = next(o for o in outcomes if o['outcome'] == 'SUBMITTED')
        self.assertEqual(submitted['filled_quantity'], quantity)
        decision = next(d for d in a.actions.history('AAPL') if d['action_state'] == 'ENTER')
        intent = a.service.repository.get_intent(submitted['intent_id'])
        self.assertEqual(decision['build_provenance'], self.build)
        self.assertEqual(intent['created_build_provenance'], self.build)
        self.assertEqual(decision['inference_config']['runtime']['model_revision'], 'fixture-rev')
        ledger = self.store.paper_ledger
        account, sid = ledger.paper_account_id, ledger.session_id
        path = Path(self._tmp.name) / 'imp-state.sqlite3'
        before = copy.deepcopy(ledger._project_ledger())
        event_ids = [e['event_id'] for e in ledger.events]
        order_id = intent['order_id']
        original_run = a.service._controller()['run']['run_id']
        # Deliberate durable-boundary fixture, not a claimed process kill.
        intent['state'] = 'PREVIEWED'
        for key in ('order_id', 'order_state', 'filled_quantity', 'fill_price_minor'):
            intent.pop(key, None)
        conn = a.service.repository.connection
        with conn.transaction():
            conn.execute('DELETE FROM paper_idempotency WHERE session_id=?', (sid,))
            conn.execute("UPDATE paper_automation_intents SET state='PREVIEWED',payload=? WHERE intent_id=?",
                         (json.dumps(intent), intent['intent_id']))
        self.clock.value += 600
        b = self.restart()
        self.assertEqual(b.service._controller()['run']['run_id'], original_run)
        self.assertEqual(b.service._controller()['run']['build_provenance'], self.build)
        work = dict(b.service._controller())
        policy = b.service.repository.get_policy(work['policy_id'])
        recovered = b.service.execute_decision(decision, policy, work, b.session(self.clock()))
        self.assertEqual((recovered['outcome'], recovered['reason_codes'], recovered['filled_quantity']),
                         ('SUBMITTED', ['RECOVERED_EXISTING_ORDER'], quantity))
        after_intent = b.service.repository.get_intent(intent['intent_id'])
        self.assertEqual(after_intent['order_id'], order_id)
        self.assertEqual(after_intent['created_build_provenance'], self.build)
        self.assertEqual(b.actions.repository.get('decision', decision['decision_id']), decision)
        checkpoint = F.take(path, account)
        self.assertEqual((checkpoint['status'], checkpoint['problems']), ('COMPLETE', []))
        for _ in range(2):
            self.assertIsNone(b.service.execute_decision(decision, policy, work, b.session(self.clock())))
            self.assertEqual(F.compare(checkpoint, F.take(path, account))['classification'], 'EXACT')
        self.assertEqual(self.store.paper_ledger._project_ledger(), before)
        self.assertEqual([e['event_id'] for e in self.store.paper_ledger.events], event_ids)
        self.assertEqual((len(self.store.paper_ledger.project_orders()), len(self.store.paper_ledger.project_fills())),
                         (1, int(quantity > 0)))
        self.assertTrue(b.service.resume_on_startup(threaded=False)['resumed'])
        gap = b.events('NOT_OBSERVED')[0]
        self.assertEqual((gap['evaluations_backfilled'], gap['orders_backfilled']), (0, 0))
        self.assertEqual(self.store.paper_ledger._project_ledger(), before)
        save_result('s05-cross-recovery-' + str(quantity), {'quantity': quantity, 'financial': before,
                    'checkpoint': checkpoint, 'event_ids': event_ids, 'intent': after_intent,
                    'decision': decision, 'controller_run': original_run, 'gap': gap,
                    'repeated_recovery_parity': 'EXACT', 'real_process_kill': False})

    def test_zero_fill_provenance_recovery_checkpoint_and_controller(self):
        self.check_recovery(0, 0)

    def test_partial_fill_provenance_recovery_checkpoint_and_controller(self):
        self.check_recovery(400, 4)

    def test_complete_fill_provenance_recovery_checkpoint_and_controller(self):
        self.check_recovery(1_000_000, 6)


class ProductionBoundaryTests(unittest.TestCase):
    def test_operational_adapter_refuses_production_paths_before_open_or_mutation(self):
        with tempfile.TemporaryDirectory() as folder:
            f = Fixture(Path(folder))
            original = copy.deepcopy(f.config)
            production = B.PRODUCTION
            for field, value in [('target', production/'projects/integrated-market-platform'),
                                 ('state_db', production/'state-normal/imp-state.sqlite3'),
                                 ('evidence_dir', production/'projects/integrated-market-platform/tools'),
                                 ('hold_record', production/'collector/RELEASE_MANIFEST.json')]:
                with self.subTest(field=field):
                    f.config = copy.deepcopy(original)
                    f.config[field] = str(value)
                    f.write()
                    with self.assertRaisesRegex(ValueError, 'PATH_OUTSIDE_DISPOSABLE_ROOT|PRODUCTION_PATH_FORBIDDEN'):
                        B.load_config(f.path)
            f.config = copy.deepcopy(original)
            f.config['machine']['kind'] = 'production'
            f.write()
            with self.assertRaisesRegex(ValueError, 'ONLY_ISOLATED_OFFLINE_SERVICE_CONTROL_IS_AUTHORIZED'):
                B.load_config(f.path)
            self.assertFalse(J.journal_path(f.chain.app).exists())


if __name__ == '__main__': unittest.main()
