"""Fractional crypto remains inside BUILD22 opportunity and independent risk gates."""
import json
import unittest
from decimal import Decimal
from dataclasses import replace

from market_platform_foundation.intelligence.execution import PreTradeRiskEngine, risk_decision_v1_from_dict, risk_decision_v1_to_dict
from market_platform_foundation.intelligence.execution.types import MarketQuoteV1, RiskDecisionKind
from market_platform_foundation.intelligence.execution.serialization import paper_portfolio_snapshot_v1_from_dict, paper_portfolio_snapshot_v1_to_dict
from market_platform_foundation.intelligence.execution.snapshot import snapshot_from_paper_ledger
from market_platform_foundation.intelligence.contracts.trade_proposal import trade_proposal_v1_to_dict, trade_proposal_v1_from_dict
from tests.intelligence.execution_fixtures import default_execution_policy, flat_portfolio, sample_opportunity
from tests.intelligence.outcome_fixtures import T
from tests.trading_correctness.test_paper_exact_execution import crypto, ledger, submit, bars


class FractionalExecutionGovernanceTests(unittest.TestCase):
    def proposal(self, **overrides):
        ref = crypto()
        ref['instrument_id'] = 'inst-biya'
        kwargs = dict(opportunity=sample_opportunity(), policy=default_execution_policy(), portfolio=flat_portfolio(),
            # Quote prices are already in the ledger's minor unit; 1012 = $10.12 at scale 100.
            quote=MarketQuoteV1(instrument_id='inst-biya', bid_minor=1012, ask_minor=1013, available_time_ns=T),
            proposal_time_ns=T+2_000_000_000, instrument_id='inst-biya', symbol='BTC/USD',
            instrument=ref, allocation_desired_quantity='0.125')
        kwargs.update(overrides)
        return PreTradeRiskEngine().build_proposal(**kwargs)

    def assess(self, proposal, **overrides):
        kwargs = dict(proposal=proposal, opportunity=sample_opportunity(), policy=default_execution_policy(), portfolio=flat_portfolio(),
            decision_time_ns=T+2_000_000_000, symbol='BTC/USD')
        kwargs.update(overrides)
        return PreTradeRiskEngine().assess(**kwargs)

    def test_governed_proposal_risk_roundtrip_retains_exact_quantity_and_money(self):
        proposal = self.proposal()
        self.assertEqual(proposal.requested_quantity, Decimal('0.125'))
        self.assertEqual(proposal.requested_notional_minor, 127)
        payload = json.loads(json.dumps(trade_proposal_v1_to_dict(proposal)))
        self.assertEqual(payload['requested_quantity'], '0.125')
        restored = trade_proposal_v1_from_dict(payload)
        self.assertEqual(restored, proposal)
        risk = self.assess(restored)
        self.assertEqual(risk.decision, RiskDecisionKind.APPROVE)
        self.assertEqual(risk.approved_quantity, Decimal('0.125'))
        self.assertEqual(risk.approved_notional_minor, 127)
        self.assertEqual(risk_decision_v1_from_dict(json.loads(json.dumps(risk_decision_v1_to_dict(risk)))), risk)

    def test_expired_and_duplicate_opportunities_still_block_fractional_crypto(self):
        proposal = self.proposal()
        duplicate = self.assess(proposal, submitted_opportunity_ids=frozenset({proposal.opportunity_id}))
        self.assertEqual(duplicate.decision, RiskDecisionKind.REJECT)
        expired = self.assess(proposal, decision_time_ns=proposal.expires_at_ns)
        self.assertEqual(expired.decision, RiskDecisionKind.FAIL_CLOSED)

    def test_fractional_risk_reduces_to_cash_on_step_without_borrowing(self):
        proposal = self.proposal()
        risk = self.assess(proposal, portfolio=flat_portfolio(cash_minor=110))
        self.assertEqual(risk.decision, RiskDecisionKind.REDUCE)
        self.assertGreater(risk.approved_quantity, Decimal(0))
        self.assertLessEqual(risk.approved_notional_minor, 110)
        self.assertEqual(risk.approved_quantity % Decimal('0.00001'), 0)

    def test_fractional_snapshot_does_not_truncate_positions_or_working_orders(self):
        book = ledger()
        submit(book, feed=bars(volume='0.1'))
        book.apply_live_mark(mark_minor=101234, mark_provider='KRAKEN', mark_as_of_ns=T, mark_quality='PASS', instrument_id='BTC/USD')
        snapshot = snapshot_from_paper_ledger(book, captured_at_ns=T)
        self.assertEqual(snapshot.positions[0].quantity, Decimal('0.1'))
        self.assertEqual(snapshot.open_orders[0].quantity, Decimal('0.025'))
        self.assertGreater(snapshot.reserved_cash_minor, 0)
        self.assertEqual(snapshot.positions[0].market_value_minor, 101)
        payload = json.loads(json.dumps(paper_portfolio_snapshot_v1_to_dict(snapshot)))
        self.assertEqual(paper_portfolio_snapshot_v1_from_dict(payload), snapshot)
