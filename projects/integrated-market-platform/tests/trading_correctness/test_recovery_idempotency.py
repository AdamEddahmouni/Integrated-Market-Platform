"""Sprint 03: immutable orders must survive loss of the secondary protection row."""
from __future__ import annotations

import copy
import unittest
from unittest.mock import patch

from market_platform_foundation.local_state.startup import ledger_from_session, session_record_from_ledger
from market_platform_foundation.paper.execution import submit_interactive_order
from tests.trading_correctness.test_idempotency_replay import _bars, _ledger


def submit(ledger, key="s03-intent", volume=1000):
    return submit_interactive_order(
        ledger=ledger, bars=_bars(volume), symbol="BIYA", instrument_id="BIYA",
        side="BUY", quantity=10, observation_time=1,
        client_order_id=key, idempotency_key=key,
    )


def restore(ledger, protection=None, events=None):
    # Restoring an INTERNAL_SIMULATION ledger re-derives authority from the
    # paper gate; this in-memory fixture must opt in explicitly.
    with patch.dict("os.environ", {"IMP_PAPER_EXECUTION": "1"}), \
            patch("market_platform_foundation.local_state.startup.open_local_state", return_value=None):
        recovered = ledger_from_session(session_record_from_ledger(ledger),
                                        copy.deepcopy(ledger.events if events is None else events),
                                        {} if protection is None else protection)
        recovered.persist_sink = None  # this helper is an explicitly in-memory historical reader fixture
        return recovered


class RecoveryIdempotencyTests(unittest.TestCase):
    def test_zero_fill_durable_order_without_protection_is_not_resubmitted(self):
        ledger = _ledger()
        first = submit(ledger, volume=0)
        recovered = restore(ledger)
        before = copy.deepcopy(recovered.events)
        self.assertEqual(recovered.lookup_idempotent_order("s03-intent"), first["order_id"])
        self.assertTrue(submit(recovered, volume=0)["duplicate"])
        self.assertEqual(recovered.events, before)
        self.assertEqual((len(recovered.project_orders()), len(recovered.project_fills())), (1, 0))

    def test_partial_and_complete_fills_are_never_replayed(self):
        for volume in (500, 1000):
            with self.subTest(volume=volume):
                ledger = _ledger()
                first = submit(ledger, volume=volume)
                original = ledger._project_ledger()
                recovered = restore(ledger)
                self.assertEqual(recovered.lookup_idempotent_order("s03-intent"), first["order_id"])
                self.assertTrue(submit(recovered, volume=volume)["duplicate"])
                self.assertEqual(recovered._project_ledger(), original)
                self.assertEqual(len(recovered.project_fills()), 1)
                self.assertEqual(len(recovered.project_orders()), 1)

    def test_protection_without_order_refuses_with_exact_key_and_reason(self):
        recovered = restore(_ledger(), {"s03-intent": "missing-order"})
        with self.assertRaisesRegex(ValueError, "IDEMPOTENCY_RECOVERY_UNCERTAIN.*s03-intent.*PROTECTION_ORDER_MISSING"):
            submit(recovered)
        self.assertEqual(recovered.project_orders(), [])

    def test_two_orders_claiming_one_key_refuse_in_any_read_order(self):
        ledger = _ledger()
        submit(ledger)
        events = copy.deepcopy(ledger.events)
        other = copy.deepcopy(next(e for e in events if e["event_type"] == "OrderSubmitted"))
        other["event_id"] = "synthetic-conflicting-event"
        other["sequence"] = max(e["sequence"] for e in events) + 1
        other["payload"]["order"]["order_id"] = "synthetic-conflicting-order"
        events.append(other)
        for ordered in (events, list(reversed(events))):
            recovered = restore(ledger, events=ordered)
            with self.assertRaisesRegex(ValueError, "IDEMPOTENCY_RECOVERY_UNCERTAIN.*MULTIPLE_ORDERS"):
                submit(recovered)

    def test_unknown_intent_is_uncertain_and_new_independent_key_stays_eligible(self):
        ledger = _ledger()
        submit(ledger, volume=0)
        events = copy.deepcopy(ledger.events)
        next(e for e in events if e["event_type"] == "OrderSubmitted")["payload"]["intent_id"] = "unknown"
        recovered = restore(ledger, events=events)
        with self.assertRaisesRegex(ValueError, "IDEMPOTENCY_RECOVERY_UNCERTAIN.*INTENT_MISSING"):
            submit(recovered, volume=0)
        self.assertFalse(submit(recovered, key="s03-new-decision", volume=0)["duplicate"])

    def test_missing_fill_unknown_state_and_malformed_evidence_fail_closed(self):
        ledger = _ledger()
        submit(ledger)
        cases = []
        missing_fill = [e for e in ledger.events if e["event_type"] not in {"FillRecorded", "PositionChanged"}]
        cases.append((missing_fill, "FILL_QUANTITY_MISMATCH"))
        state = copy.deepcopy(ledger.events)
        next(e for e in state if e["event_type"] == "OrderStateChanged")["payload"]["state"] = "UNCERTAIN"
        cases.append((state, "ORDER_STATE_UNKNOWN"))
        malformed = copy.deepcopy(ledger.events)
        next(e for e in malformed if e["event_type"] == "OrderSubmitted")["payload"] = None
        cases.append((malformed, "MALFORMED_EVENT"))
        duplicate_fill = copy.deepcopy(ledger.events)
        extra = copy.deepcopy(next(e for e in duplicate_fill if e["event_type"] == "FillRecorded"))
        extra["sequence"] = max(e["sequence"] for e in duplicate_fill) + 1
        extra["event_id"] = "synthetic-duplicate-fill"
        duplicate_fill.append(extra)
        cases.append((duplicate_fill, "DUPLICATE_FILL"))
        for events, reason in cases:
            with self.subTest(reason=reason):
                recovered = restore(ledger, events=events)
                before = copy.deepcopy(recovered.events)
                with self.assertRaisesRegex(ValueError, reason):
                    submit(recovered)
                self.assertEqual(recovered.events, before)

    def test_repeated_recovery_and_reordered_reads_keep_the_same_finances_and_owners(self):
        ledger = _ledger()
        submit(ledger, volume=500)
        for _ in range(4):
            recovered = restore(ledger, events=list(reversed(ledger.events)))
            self.assertEqual(recovered._project_ledger(), ledger._project_ledger())
            self.assertEqual(recovered.idempotency_index, ledger.idempotency_index)
            self.assertEqual(recovered.idempotency_recovery_errors, {})
            ledger = recovered

    def test_open_order_count_is_per_order_not_per_state_event(self):
        ledger = _ledger()
        order = submit(ledger, volume=500)["order"]
        ledger.append_order_state(order_id=order["order_id"], prior_state="PARTIALLY_FILLED", state="PARTIALLY_FILLED")
        self.assertEqual(restore(ledger).open_order_count, 1)

    def test_persistence_failure_requires_recovery_before_another_submission(self):
        ledger = _ledger()
        def fail(_ledger, _events):
            raise OSError("S03_INJECTED_COMMIT_FAILURE")
        ledger.persist_sink = fail
        with self.assertRaisesRegex(OSError, "S03_INJECTED"):
            submit(ledger)
        before = copy.deepcopy(ledger.events)
        ledger.persist_sink = None
        with self.assertRaisesRegex(ValueError, "PERSISTENCE_UNCERTAIN"):
            submit(ledger)
        self.assertEqual(ledger.events, before)

    def test_conflicting_protection_evidence_survives_repeated_recovery_and_new_decisions(self):
        ledger = _ledger()
        submit(ledger, volume=0)
        recovered = restore(ledger, {"s03-intent": "ZZZ-CONFLICTING-MISSING-ORDER"})
        for turn in range(3):
            with self.subTest(turn=turn):
                with self.assertRaisesRegex(ValueError, "PROTECTION_ORDER_MISSING"):
                    recovered.lookup_idempotent_order("s03-intent")
                recovered.recover_idempotency()
                with self.assertRaisesRegex(ValueError, "PROTECTION_ORDER_MISSING"):
                    recovered.lookup_idempotent_order("s03-intent")
                submit(recovered, key="S03-NEW-DECISION-" + str(turn), volume=0)

    def test_missing_or_zero_filled_outcome_on_filled_order_is_uncertain(self):
        ledger = _ledger()
        submit(ledger, volume=0)
        for quantity in (None, 0):
            with self.subTest(quantity=quantity):
                events = copy.deepcopy(ledger.events)
                order = next(e for e in events if e["event_type"] == "OrderSubmitted")["payload"]["order"]
                order["state"] = "FILLED"
                if quantity is None:
                    order.pop("filled_quantity", None)
                else:
                    order["filled_quantity"] = quantity
                next(e for e in events if e["event_type"] == "OrderStateChanged")["payload"]["state"] = "FILLED"
                recovered = restore(ledger, events=events)
                with self.assertRaisesRegex(ValueError, "ORDER_OUTCOME_(MISSING|INCONSISTENT)"):
                    submit(recovered, volume=0)


if __name__ == "__main__":
    unittest.main()
