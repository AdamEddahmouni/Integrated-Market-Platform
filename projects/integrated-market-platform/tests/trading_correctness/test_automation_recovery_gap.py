"""Actual automation PREVIEWED intents adopt durable orders after loss of the secondary row."""
from __future__ import annotations

import copy
import json

from tests.trading_correctness.test_paper_automation import AutoBase


class AutomationRecoveryGapTests(AutoBase):
    def check_gap(self, volume, filled):
        a = self.auto
        self.feed.volume = volume
        a.quote("AAPL", 150, 2)
        a.opportunity("AAPL")
        a.go()
        a.cycle()
        a.select("AAPL")
        outcomes = [outcome for _ in range(2) for outcome in a.cycle()["actions"]]
        submitted = next(o for o in outcomes if o["outcome"] == "SUBMITTED")
        self.assertEqual(submitted["filled_quantity"], filled)
        decision = next(d for d in a.actions.history("AAPL") if d["action_state"] == "ENTER")
        intent = a.service.repository.get_intent(submitted["intent_id"])
        before = copy.deepcopy(self.store.paper_ledger._project_ledger())
        # Fault fixture: restore exactly the pre-final-intent/pre-protection durable boundary.
        intent["state"] = "PREVIEWED"
        for field in ("order_id", "order_state", "filled_quantity", "fill_price_minor"):
            intent.pop(field, None)
        connection = a.service.repository.connection
        with connection.transaction():
            connection.execute("DELETE FROM paper_idempotency WHERE session_id=?", (self.store.paper_ledger.session_id,))
            connection.execute("UPDATE paper_automation_intents SET state='PREVIEWED',payload=? WHERE intent_id=?",
                               (json.dumps(intent), intent["intent_id"]))
        original_run = a.service._controller()["run"]["run_id"]
        self.clock.value += 600
        b = self.restart()
        self.assertEqual(b.service._controller()["run"]["run_id"], original_run)
        work = dict(b.service._controller())
        policy = b.service.repository.get_policy(work["policy_id"])
        recovered = b.service.execute_decision(decision, policy, work, b.session(self.clock()))
        self.assertEqual((recovered["outcome"], recovered["reason_codes"], recovered["filled_quantity"]),
                         ("SUBMITTED", ["RECOVERED_EXISTING_ORDER"], filled))
        self.assertEqual(b.service.repository.get_intent(intent["intent_id"])["state"], "SUBMITTED")
        self.assertIsNone(b.service.execute_decision(decision, policy, work, b.session(self.clock())))
        self.assertEqual(self.store.paper_ledger._project_ledger(), before)
        self.assertEqual(sum(e["event_type"] == "OrderSubmitted" for e in self.store.paper_ledger.events), 1)
        self.assertEqual(len(self.store.paper_ledger.project_fills()), int(filled > 0))
        self.assertEqual(self.store.paper_ledger.position_shares_for("AAPL"), filled)
        self.assertTrue(b.service.resume_on_startup(threaded=False)["resumed"])
        gap = b.events("NOT_OBSERVED")[0]
        self.assertEqual((gap["evaluations_backfilled"], gap["orders_backfilled"]), (0, 0))
        self.assertEqual(self.store.paper_ledger._project_ledger(), before)

    def test_zero_fill_intent_adopts_order_without_secondary_protection(self):
        self.check_gap(0, 0)

    def test_partial_fill_intent_adopts_order_without_secondary_protection(self):
        self.check_gap(400, 4)

    def test_complete_fill_intent_adopts_order_without_secondary_protection(self):
        self.check_gap(1_000_000, 6)
