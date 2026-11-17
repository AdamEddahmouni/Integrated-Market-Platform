"""Fractional preview claims survive JSON and bind the exact account state."""
import copy
import json
import unittest
from decimal import Decimal

from market_platform_foundation.paper.preview import PreviewStore, PreviewRecord, verify_preview_submit, portfolio_state_revision
from market_platform_foundation.paper.execution import preview_interactive_order
from tests.trading_correctness.test_paper_exact_execution import crypto, bars, ledger, submit


class FractionalPreviewTests(unittest.TestCase):
    def claims(self, quantity="0.125"):
        return dict(account_id="ACCOUNT", mode="PAPER", instrument_id="BTC/USD", intent_digest="intent", side="BUY", quantity=quantity,
            order_type="MARKET", risk_policy_revision="policy", portfolio_revision="portfolio", observation_time=100)

    def test_fractional_preview_roundtrip_and_matching_submit(self):
        store = PreviewStore()
        record = store.issue(**self.claims(), now_ns=1)
        decoded = PreviewRecord.from_dict(json.loads(json.dumps(record.to_dict())))
        self.assertEqual(decoded.quantity, "0.125")
        claims = self.claims(Decimal("0.1250"))
        claims.pop("observation_time")
        self.assertEqual(verify_preview_submit(store, preview_id=record.preview_id, now_ns=2, limit_price_minor=None, **claims), record)

    def test_fractional_size_change_is_not_rounded_to_same_claim(self):
        store = PreviewStore()
        record = store.issue(**self.claims(), now_ns=1)
        claims = self.claims("0.12501")
        claims.pop("observation_time")
        with self.assertRaisesRegex(ValueError, "PREVIEW_INTENT_MISMATCH"):
            verify_preview_submit(store, preview_id=record.preview_id, now_ns=2, limit_price_minor=None, **claims)

    def test_preview_rejects_binary_float_bool_and_nonfinite(self):
        for qty in (0.125, True, "NaN", "Infinity", "0", "-1"):
            with self.subTest(quantity=qty), self.assertRaises(ValueError):
                PreviewStore().issue(**self.claims(qty))

    def test_fractional_working_orders_and_positions_have_stable_revision(self):
        book = ledger()
        before = portfolio_state_revision(book)
        submit(book, feed=bars(volume="0.1"))
        after = portfolio_state_revision(book)
        self.assertNotEqual(before, after)
        restored = type(book)(paper_account_id=book.paper_account_id, session_id=book.session_id,
            policy=book.policy.copy(), events=json.loads(json.dumps(book.events)), execution_mode="INTERNAL_SIMULATION", execution_authority="PAPER_ONLY")
        self.assertEqual(portfolio_state_revision(restored), after)

    def test_fractional_preview_envelope_is_json_without_numeric_loss(self):
        ref = crypto()
        envelope = preview_interactive_order(ledger=ledger(), bars=bars(), symbol=ref['symbol'], instrument_id=ref['instrument_id'],
            instrument=ref, side="BUY", quantity="0.125", observation_time=100, client_order_id="a", idempotency_key="a")
        self.assertEqual(json.loads(json.dumps(envelope))["quantity"], "0.125")

    def test_fill_history_and_position_change_retain_exact_quantity(self):
        book = ledger()
        submit(book, feed=bars(volume="0.1"))
        event = next(e for e in book.events if e['event_type'] == 'PositionChanged')
        self.assertEqual(event['payload']['position_quantity'], '0.1')
        trades = book.project_trades()
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]['filled_quantity'], '0.1')
        json.dumps(dict(events=book.events, positions=book.project_positions(), orders=book.project_orders(), trades=trades))

    def test_market_admission_uses_the_actual_eligible_bar_price(self):
        book = ledger(cash=100)
        feed = [*bars('20.0000'), *bars('1.0000', available_time=300)]
        with self.assertRaisesRegex(ValueError, 'INSUFFICIENT_CASH'):
            submit(book, quantity='0.1', feed=feed)
        self.assertEqual(len(book.events), 2)

    def test_restart_duplicate_does_not_fill_again(self):
        book = ledger()
        original = submit(book)
        restored = type(book)(paper_account_id=book.paper_account_id, session_id=book.session_id, policy=book.policy.copy(),
            events=json.loads(json.dumps(book.events)), idempotency_index=book.idempotency_index.copy(),
            execution_mode='INTERNAL_SIMULATION', execution_authority='PAPER_ONLY')
        before = json.dumps(restored.events)
        duplicate = submit(restored, quantity='0.12500')
        self.assertTrue(duplicate['duplicate'])
        self.assertEqual(duplicate['order_id'], original['order_id'])
        self.assertEqual(json.dumps(restored.events), before)
