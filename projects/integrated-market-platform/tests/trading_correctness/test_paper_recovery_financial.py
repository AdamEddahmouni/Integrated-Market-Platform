"""Durable non-flat long/short recovery with explicit synthetic transaction costs."""
from __future__ import annotations

import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from market_platform_foundation.local_state.connection import LocalStateConnection
from market_platform_foundation.local_state.repository import LocalStateRepository
from market_platform_foundation.local_state.startup import ledger_from_session, persist_ledger, session_record_from_ledger
from tests.trading_correctness.test_paper_short_selling import _ledger, _Orders, _mark


class FinancialRecoveryTests(unittest.TestCase):
    def test_a_concurrent_newer_cache_does_not_turn_a_committed_batch_into_an_uncertain_fill(self):
        with tempfile.TemporaryDirectory() as folder, LocalStateConnection(Path(folder) / "state.sqlite3", verify=False) as connection:
            repo = LocalStateRepository(connection)
            ledger = _ledger()
            original = repo.save_snapshot
            def newer_cache(**kwargs):
                ledger._append("ReconciliationRecorded", {"report_id": "S03-SYNTHETIC-ADVANCE"})
                repo.persist_paper_events(session=session_record_from_ledger(ledger), events=ledger.events, idempotency_index={})
                original(session_id=ledger.session_id, last_event_sequence=ledger.events[-1]["sequence"], projection={"newer": True})
                original(**kwargs)  # the old mark cache must be rejected, without hiding a financial commit
            with patch("market_platform_foundation.local_state.startup.open_local_state", return_value=repo), \
                 patch.object(repo, "save_snapshot", side_effect=newer_cache):
                persist_ledger(ledger)
            self.assertEqual(repo.load_snapshot(ledger.session_id), {"newer": True})
            self.assertEqual(len(repo.load_events(ledger.session_id)), 3)
            self.assertEqual(ledger.project_fills(), [])

    def test_nonflat_long_short_fees_borrow_and_realized_pnl_reconstruct_exactly(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "synthetic-finances.sqlite3"
            ledger = _ledger()
            # Test-only policy with explicit nonzero costs; no active policy or economics changed.
            ledger.policy = dict(ledger.policy, commission_minor_per_share=2, fee_minor_per_order=7)
            with LocalStateConnection(path, verify=False) as connection:
                repo = LocalStateRepository(connection)
                repo.persist_paper_events(session=session_record_from_ledger(ledger), events=ledger.events, idempotency_index={})
                ledger.persist_sink = lambda current, events: repo.persist_paper_events(
                    session=session_record_from_ledger(current), events=events, idempotency_index=current.idempotency_index)
                orders = _Orders(ledger)
                for iid, side, qty, price in (("AAA", "BUY", 60, "50.00"), ("AAA", "SELL", 20, "52.00"),
                                               ("BBB", "SELL", 100, "20.00"), ("BBB", "BUY", 30, "19.00")):
                    orders.submit(iid, side, qty, price)
                _mark(ledger, "AAA", 5100)
                _mark(ledger, "BBB", 1950)
                fee = ledger.accrue_short_borrow_fees(accrual_date="2026-11-02", as_of_ns=1)
                self.assertEqual(fee[0]["payload"]["fee_minor"], 2)
                before = copy.deepcopy(ledger._project_ledger())
                identities = [e["event_id"] for e in ledger.events]
                self.assertEqual((before["cash_minor"], before["realized_pnl_minor"], before["total_commission_minor"],
                                  before["total_fees_minor"], before["total_borrow_fees_minor"]), (9_946_550, 6550, 420, 28, 2))
                self.assertEqual(ledger.project_valuation()["equity_minor"], 10_014_050)
            for _ in range(3):
                with LocalStateConnection(path, verify=False) as connection:
                    repo = LocalStateRepository(connection)
                    row = repo.latest_open_session()
                    connection.claim_paper_writer(row["paper_account_id"])
                    with patch("market_platform_foundation.local_state.startup.open_local_state", return_value=None):
                        recovered = ledger_from_session(row, repo.load_events(row["session_id"]), {})
                    self.assertEqual(recovered._project_ledger(), before)
                    self.assertEqual(recovered.idempotency_index, ledger.idempotency_index)
                    self.assertEqual(recovered.idempotency_recovery_errors, {})
                    self.assertEqual(recovered.project_fills(), ledger.project_fills())
                    self.assertEqual({p["instrument_id"]: p["quantity"] for p in recovered.project_positions()}, {"AAA": 40, "BBB": -70})
                    _mark(recovered, "AAA", 5100)
                    _mark(recovered, "BBB", 1950)
                    self.assertEqual(recovered.project_valuation()["equity_minor"], 10_014_050)
                    self.assertEqual(recovered.accrue_short_borrow_fees(accrual_date="2026-11-02", as_of_ns=1), [])
                    self.assertEqual([e["event_id"] for e in repo.load_events(row["session_id"])], identities)


if __name__ == "__main__":
    unittest.main()
