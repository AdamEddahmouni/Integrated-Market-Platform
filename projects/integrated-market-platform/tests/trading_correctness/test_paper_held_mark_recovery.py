"""A held crypto pair with no stream evidence recovers its mark from the venue ticker.

2026-11-12: the portfolio held a SOL/USD short whose Kraken book/trade subscription was never
acknowledged. ``PaperMarketEvidence.quote`` refused it, the mark stayed RESTORED, valuation
stayed DEGRADED and every entry -- including US equities, whose own data was healthy -- was
blocked PORTFOLIO_VALUATION_NOT_CURRENT. A mark only needs the venue's current price, so the
mark path reads the pair's ticker while execution still requires stream evidence.
"""

import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import patch

from market_platform_foundation.intelligence.inference.paper_automation import entry_risk_blockers
from market_platform_foundation.paper.contracts import build_instrument_ref
from market_platform_foundation.paper.execution import submit_interactive_order
from market_platform_foundation.paper.ledger import PaperExecutionLedger
from market_platform_foundation.risk.policy import build_risk_policy
from market_platform_foundation.ui_api.live_projections import _apply_portfolio_marks

INSTRUMENT = "BTC/USD"


def instrument():
    return dict(build_instrument_ref(instrument_id=INSTRUMENT, symbol=INSTRUMENT, asset_class="CRYPTO",
        venue="KRAKEN", instrument_kind="CRYPTO_PAIR", tradability="TRADABLE"), tick_size="0.0001",
        quantity_step="0.00001", minimum_quantity="0.0001", price_scale=10000)


def book():
    """A real portfolio account holding 0.125 BTC/USD, marked RESTORED as a restart would."""
    policy = build_risk_policy(initial_cash_minor=100000, participation_cap_numerator=1, participation_cap_denominator=1)
    ledger = PaperExecutionLedger.open_session(replay_session_id="marks", instrument_id="SEED", symbol="SEED",
        policy=policy, execution_mode="INTERNAL_SIMULATION", execution_authority="PAPER_ONLY",
        experiment_id="held-mark-test")
    reference = instrument()
    bars = [dict(available_time=200, normalized_event_id="bar",
                 bar_payload=dict(open="10.1234", close="10.1234", high="10.1234", low="10.1234", volume="1"))]
    submit_interactive_order(ledger=ledger, bars=bars, symbol=reference["symbol"], instrument_id=INSTRUMENT,
        instrument=reference, quantity="0.125", side="BUY", observation_time=100, client_order_id="entry",
        idempotency_key="entry")
    ledger.data_mode = "LIVE_OBSERVATIONAL"
    ledger.apply_live_mark(instrument_id=INSTRUMENT, mark_minor=9000, mark_provider="KRAKEN",
                           mark_as_of_ns=1, mark_quality="RESTORED", freshness_ms=None)
    return ledger


class FakeCrypto:
    def __init__(self, quote):
        self.quote, self.calls = dict(quote), 0

    def mark_quote(self, instrument_id):
        self.calls += 1
        return dict(self.quote)


def live_ticker(age_seconds=0.4, price="10.1234"):
    return dict(state="LIVE", reason=None, price=price, bid="10.1200", ask="10.1300",
                as_of=datetime.now(UTC).isoformat().replace("+00:00", "Z"), age_seconds=age_seconds,
                source="KRAKEN_SPOT_PUBLIC")


def run(ledger, ticker):
    store = SimpleNamespace(paper_ledger=ledger, data_mode="LIVE_OBSERVATIONAL")
    with patch("market_platform_foundation.ui_api.paper_market_evidence.PaperMarketEvidence.quote",
               return_value=dict(admissible=False, reason="CRYPTO_SUBSCRIPTION_UNVERIFIED")), \
         patch("market_platform_foundation.ui_api.screener_crypto.crypto_screener_service", return_value=ticker), \
         patch("market_platform_foundation.local_state.startup.persist_ledger"):
        _apply_portfolio_marks(store, None)


class HeldMarkRecoveryTests(unittest.TestCase):
    def test_refused_stream_quote_recovers_current_mark_from_the_venue_ticker(self):
        ledger = book()
        self.assertEqual(ledger.project_valuation()["quality"], "DEGRADED")
        ticker = FakeCrypto(live_ticker())
        run(ledger, ticker)
        valuation = ledger.project_valuation()
        self.assertEqual(ticker.calls, 1)
        self.assertEqual(valuation["quality"], "CURRENT")
        self.assertEqual(valuation["degraded_instruments"], [])
        self.assertEqual(valuation["marks"][0]["quality"], "PASS")
        self.assertEqual(valuation["marks"][0]["mark_minor"], 101234)
        self.assertEqual(valuation["marks"][0]["provider"], "KRAKEN")

    def test_recovered_mark_unblocks_a_us_equity_entry(self):
        ledger = book()
        run(ledger, FakeCrypto(live_ticker()))
        valuation = ledger.project_valuation()
        policy = dict(risk=dict(allow_entries=True, max_open_positions=3, max_aggregate_exposure_minor=10 ** 12,
                                max_daily_loss_minor=10 ** 9),
                      schedule=dict(no_new_entries_minutes_before_close=5))
        blockers = entry_risk_blockers(policy, positions=ledger.project_positions(), valuation=valuation,
            day_start_equity_minor=valuation["equity_minor"], pending_orders=[], minutes_to_close=30,
            session_label="REGULAR")
        self.assertNotIn("PORTFOLIO_VALUATION_NOT_CURRENT", blockers)
        self.assertNotIn("DAY_START_EQUITY_UNAVAILABLE", blockers)

    def test_unavailable_ticker_leaves_the_mark_restored_and_the_account_degraded(self):
        ledger = book()
        run(ledger, FakeCrypto(dict(state="UNAVAILABLE", reason="MARKET_SNAPSHOT_UNAVAILABLE", price=None,
                                    bid=None, ask=None, as_of=None, age_seconds=0.0)))
        self.assertEqual(ledger.project_valuation()["quality"], "DEGRADED")
        self.assertEqual(ledger.mark_for(INSTRUMENT)["mark_quality"], "RESTORED")
        self.assertEqual(ledger.mark_for(INSTRUMENT)["mark_minor"], 9000)

    def test_stale_cached_ticker_is_never_a_current_mark(self):
        ledger = book()
        run(ledger, FakeCrypto(live_ticker(age_seconds=60)))
        self.assertEqual(ledger.project_valuation()["quality"], "DEGRADED")

    def test_ticker_mark_is_never_admissible_execution_evidence(self):
        from market_platform_foundation.ui_api.paper_market_evidence import PaperMarketEvidence
        evidence = PaperMarketEvidence(crypto=FakeCrypto(live_ticker()), kraken_runtime=None)
        mark = evidence.ticker_mark(INSTRUMENT, instrument=instrument())
        self.assertTrue(mark["mark_eligible"])
        self.assertFalse(mark["admissible"])
        self.assertEqual(mark["last_price_minor"], 101234)


if __name__ == "__main__":
    unittest.main()
