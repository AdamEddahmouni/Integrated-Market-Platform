"""Actual hard-exit faults in a test-created Paper store. Never a serving entrypoint."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from unittest.mock import patch

from market_platform_foundation.local_state.connection import LocalStateConnection
from market_platform_foundation.local_state.paper_automation import PaperAutomationRepository
from market_platform_foundation.local_state.repository import LocalStateRepository
from market_platform_foundation.local_state.startup import ledger_from_session, session_record_from_ledger
from market_platform_foundation.paper import execution, recovery
from tests.trading_correctness.test_idempotency_replay import _ledger
from tests.trading_correctness.test_recovery_idempotency import submit

PHASES = ("before_persistence", "after_admission", "after_identity", "after_order", "after_protection",
          "zero_fill", "partial_fill", "complete_fill", "terminal", "during_reconstruction",
          "after_reconstruction", "repeated_recovery")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--store", required=True)
    parser.add_argument("--phase", choices=PHASES, required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    store = Path(args.store).resolve()
    if not (store.parent / "S03-DISPOSABLE").is_file():
        raise ValueError("DISPOSABLE_STORE_REQUIRED")
    os.environ["IMP_PAPER_EXECUTION"] = "1"
    connection = LocalStateConnection(store, verify=False)
    repo = LocalStateRepository(connection)
    ledger = _ledger()
    record = session_record_from_ledger(ledger)
    repo.persist_paper_events(session=record, events=ledger.events, idempotency_index={})
    ledger.persist_sink = lambda current, events: repo.persist_paper_events(
        session=session_record_from_ledger(current), events=events, idempotency_index=current.idempotency_index)
    automation = PaperAutomationRepository(connection)
    intent = dict(intent_id="s03-intent", account_id=ledger.paper_account_id,
                  decision_id="S03-SYNTHETIC-DECISION", state="PREVIEWED", updated_epoch=1)
    automation.put_intent(intent, now=1)
    controller = dict(account_id=ledger.paper_account_id, updated_epoch=1, policy_id="S03-POLICY",
                      desired_state="RUNNING", arming=dict(arming_id="S03-ARMING"), run=dict(run_id="S03-RUN"))
    automation.save_controller(controller)
    automation.acquire_lease(ledger.paper_account_id, "S03-PROCESS", now=1, lease_seconds=180)

    def crash():
        events = repo.load_events(ledger.session_id)
        Path(args.output).write_text(json.dumps(dict(
            phase=args.phase, pid=os.getpid(), store=str(store), account=ledger.paper_account_id,
            session=ledger.session_id, event_count=len(events),
            orders=sum(e["event_type"] == "OrderSubmitted" for e in events),
            fills=sum(e["event_type"] == "FillRecorded" for e in events),
            protection=repo.load_idempotency(ledger.session_id),
            financial=ledger._project_ledger(), intent=automation.get_intent("s03-intent"),
            controller=automation.get_controller(ledger.paper_account_id),
        )), encoding="utf-8")
        os._exit(73)  # kernel releases the Paper fence; no close(), finally or atexit

    def die_after(original):
        def wrapped(*args, **kwargs):
            original(*args, **kwargs)
            crash()
        return wrapped

    phase = args.phase
    if phase == "before_persistence":
        crash()
    if phase == "after_admission":
        execution._enforce_pretrade_admission = die_after(execution._enforce_pretrade_admission)
    elif phase == "after_identity":
        execution.execute_order_intent = die_after(execution.execute_order_intent)
    elif phase in {"after_order", "zero_fill"}:
        ledger.append_order = die_after(ledger.append_order)
    elif phase == "after_protection":
        ledger.record_idempotent_order = die_after(ledger.record_idempotent_order)
    elif phase in {"partial_fill", "complete_fill"}:
        ledger.append_fill = die_after(ledger.append_fill)
    volume = 0 if phase == "zero_fill" else 500 if phase in {"partial_fill", "terminal"} else 1000
    submission = submit(ledger, volume=volume)
    if phase == "terminal":
        execution.cancel_interactive_order(ledger=ledger, order_id=submission["order_id"])
        crash()
    if phase in {"during_reconstruction", "after_reconstruction", "repeated_recovery"}:
        if phase == "during_reconstruction":
            recovery.recover_order_ownership = die_after(recovery.recover_order_ownership)
        for _ in range(3 if phase == "repeated_recovery" else 1):
            with patch("market_platform_foundation.local_state.startup.open_local_state", return_value=None):
                ledger = ledger_from_session(record, repo.load_events(ledger.session_id), repo.load_idempotency(ledger.session_id))
            ledger.persist_sink = None
        crash()
    raise AssertionError("fault point was not reached")


if __name__ == "__main__":
    main()
