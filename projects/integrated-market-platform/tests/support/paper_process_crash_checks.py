"""Explicit fault selector: tests.support.paper_process_crash_checks.

Kept outside ordinary test_* discovery because hard deaths deliberately produce
incomplete A3 child receipts, preserved as fault evidence.

All assertion results and financial snapshots remain useful; this module's guarded
outer exit is expected to be 1, never canonical validation acceptance.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from market_platform_foundation.local_state.connection import LocalStateConnection
from market_platform_foundation.local_state.paper_automation import PaperAutomationRepository
from market_platform_foundation.local_state.repository import LocalStateRepository
from market_platform_foundation.local_state.startup import ledger_from_session, session_record_from_ledger
from tests.support.paper_crash_worker import PHASES
from tests.trading_correctness.test_recovery_idempotency import submit

ROOT = Path(__file__).resolve().parents[2]


class ProcessCrashTests(unittest.TestCase):
    def check_phase(self, phase):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "S03-DISPOSABLE").touch()
            store, output = folder / "imp-state.sqlite3", folder / "crash.json"
            env = {k: v for k, v in os.environ.items() if not k.startswith("IMP_")}
            child = subprocess.run([sys.executable, str(ROOT / "tests/support/paper_crash_worker.py"),
                                    "--store", str(store), "--phase", phase, "--output", str(output)],
                                   cwd=folder, env=env, capture_output=True, timeout=25)
            self.assertEqual(child.returncode, 73, child.stderr.decode(errors="replace"))
            before = json.loads(output.read_text(encoding="utf-8"))
            with LocalStateConnection(store, verify=False) as connection:
                repo = LocalStateRepository(connection)
                row = repo.latest_open_session()
                # Real reacquisition after a hard death, not a manually removed lock file.
                connection.claim_paper_writer(row["paper_account_id"])
                events = repo.load_events(row["session_id"])
                with patch("market_platform_foundation.local_state.startup.open_local_state", return_value=None):
                    ledger = ledger_from_session(row, events, repo.load_idempotency(row["session_id"]))
                ledger.persist_sink = lambda current, pending: repo.persist_paper_events(
                    session=session_record_from_ledger(current), events=pending, idempotency_index=current.idempotency_index)
                self.assertEqual(ledger._project_ledger(), before["financial"])
                automation = PaperAutomationRepository(connection)
                self.assertEqual(automation.get_intent("s03-intent")["state"], "PREVIEWED")
                self.assertEqual(automation.get_controller(row["paper_account_id"]), before["controller"])
                if phase == "after_order":
                    with self.assertRaisesRegex(ValueError, "FILL_QUANTITY_MISMATCH"):
                        submit(ledger)
                    recovery_result = "REFUSED_UNCERTAIN"
                else:
                    result = submit(ledger, volume=0 if phase == "zero_fill" else 500 if phase in {"partial_fill", "terminal"} else 1000)
                    self.assertEqual(result["duplicate"], before["orders"] == 1)
                    recovery_result = "EXISTING_ORDER" if result["duplicate"] else "NEW_ORDER_ADMITTED"
                after_events = repo.load_events(row["session_id"])
                self.assertEqual(sum(e["event_type"] == "OrderSubmitted" for e in after_events), 1)
                expected_fills = 0 if phase in {"after_order", "zero_fill"} else 1
                self.assertEqual(sum(e["event_type"] == "FillRecorded" for e in after_events), expected_fills)
                financial = ledger._project_ledger()
                qty = 0 if expected_fills == 0 else 5 if phase in {"partial_fill", "terminal"} else 10
                self.assertEqual(financial["position_shares"], qty)
                self.assertEqual(financial["cash_minor"], int(ledger.policy["initial_cash_minor"]) - qty * 1000
                                 - int(financial["total_commission_minor"]) - int(financial["total_fees_minor"]))
                self.assertEqual(financial["realized_pnl_minor"], -financial["total_commission_minor"] - financial["total_fees_minor"])
                order = ledger.project_orders()[0]
                if phase == "terminal":
                    self.assertEqual(order["state"], "CANCELLED")
                self.assertEqual(int(order["cumulative_filled_quantity"]), qty)
                for _ in range(3):
                    with patch("market_platform_foundation.local_state.startup.open_local_state", return_value=None):
                        again = ledger_from_session(row, after_events, repo.load_idempotency(row["session_id"]))
                    self.assertEqual(again._project_ledger(), financial)
                    self.assertEqual([e["event_id"] for e in again.events], [e["event_id"] for e in ledger.events])
                evidence = dict(before=before, result=recovery_result, financial_after=financial,
                                order=order, durable_events_after=len(after_events), parent_pid=os.getpid(),
                                ownership=ledger.idempotency_index, recovery_errors=ledger.idempotency_recovery_errors,
                                equity_at_fixture_mark_minor=financial["cash_minor"] + qty * 1000)
                target = Path(tempfile.gettempdir()) / ("s03-crash-evidence-" + phase + ".json")
                target.write_text(json.dumps(evidence, indent=2), encoding="utf-8")


def _case(phase):
    def test(self):
        self.check_phase(phase)
    return test


for _phase in PHASES:
    setattr(ProcessCrashTests, "test_hard_exit_" + _phase, _case(_phase))


if __name__ == "__main__":
    unittest.main()
