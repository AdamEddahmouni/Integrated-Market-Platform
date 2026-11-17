"""Parity coverage for the indexed historical quote lookup.

The index is an optimization only: every answer must be the exact event the
pre-existing scan would have selected, and every trade classification must be
identical.  These cases deliberately include the shapes that make a naive
binary search unsafe: duplicate timestamps, unsorted input, future availability,
out-of-window probes and empty/sparse quote sets.
"""

from __future__ import annotations

import random
import unittest
from dataclasses import replace

from market_platform_foundation.intelligence.signals.calculators.base import CalculatorContext
from market_platform_foundation.intelligence.signals.calculators.order_flow import (
    CvdCalculator,
    NetSignedShareCalculator,
)
from market_platform_foundation.intelligence.signals.models import SignalComputationRequest
from market_platform_foundation.intelligence.signals.prepared import PreparedSnapshotState
from market_platform_foundation.intelligence.signals.trade_direction import (
    TradeSide,
    classify_trade_side,
    classify_trades_in_window,
    nearest_quote_before,
    quote_before_index,
)
from tests.intelligence.test_signal_fixtures import (
    INSTRUMENT,
    ONE_SEC,
    T,
    quote_event,
    resolved_snapshot,
    trade_event,
)


def _prepared(quotes, trades, *, decision_time_ns: int = T) -> PreparedSnapshotState:
    return PreparedSnapshotState.from_resolved(
        resolved_snapshot("m3-quote-lookup", decision_time_ns=decision_time_ns, events=tuple(quotes) + tuple(trades))
    )


def _scan_classification(prepared: PreparedSnapshotState, *, window_ns: int):
    """The original per-trade scan, retained here as an independent oracle."""
    selected = prepared.events_in_time_window(prepared.trades, window_ns=window_ns)
    ordered = sorted(selected, key=lambda event: (event.event_time_ns, event.event_id))
    classified = []
    prev_price = None
    prev_dir = 0.0
    for trade in ordered:
        side, signed, method = classify_trade_side(
            trade,
            prepared=prepared,
            prev_price=prev_price,
            prev_dir=prev_dir,
        )
        classified.append((trade, side, signed, method))
        try:
            price = float(trade.payload.get("price"))
            if prev_price is not None:
                if price > prev_price:
                    prev_dir = 1.0
                elif price < prev_price:
                    prev_dir = -1.0
            prev_price = price
        except (TypeError, ValueError):
            pass
    return classified, prev_price, prev_dir


def _dense_quotes(count: int) -> list:
    quotes = []
    # Pairs share event_time_ns, so the available_time_ns/event_id tie-break is
    # exercised while the tuple is still supplied out of chronological order.
    for i in range(count):
        at = T - ((count - i) // 2) * 2_000_000
        available = at + (5 * ONE_SEC if i % 37 == 0 else 0)
        quotes.append(
            quote_event(
                f"q-{i:05d}",
                event_time_ns=at,
                available_time_ns=available,
                bid=100.0 + (i % 17) / 100.0,
                ask=100.05 + (i % 17) / 100.0,
            )
        )
    # Deliberately unsorted provider-callback order, not a simple reverse.
    rng = random.Random(20261106)
    rng.shuffle(quotes)
    return quotes


def _dense_trades(count: int) -> list:
    trades = []
    for i in range(count):
        at = T - ((count - i) // 2) * 3_000_000
        side = "BUY" if i % 11 == 0 else ("SELL" if i % 13 == 0 else None)
        trades.append(
            trade_event(
                f"t-{i:05d}",
                event_time_ns=at,
                price=100.0 + (i % 23) / 10.0,
                quantity=1 + (i % 7),
                aggressor_side=side,
            )
        )
    rng = random.Random(20261107)
    rng.shuffle(trades)
    return trades


class QuoteIndexEquivalenceTests(unittest.TestCase):
    def test_index_matches_scan_on_18k_dense_quotes(self):
        quotes = tuple(_dense_quotes(18_000))
        prepared = _prepared(quotes, ())
        before = quote_before_index(quotes, decision_time_ns=prepared.decision_time_ns)
        probes = {
            T - 400 * ONE_SEC,
            T - 300 * ONE_SEC,
            T - ONE_SEC,
            T - 1,
            T,
            T + 1,
            T + ONE_SEC,
        }
        probes.update(event.event_time_ns for event in quotes[::173])
        probes.update(event.event_time_ns + 1 for event in quotes[::211])
        for probe in probes:
            self.assertIs(
                before(probe),
                nearest_quote_before(quotes, event_time_ns=probe, decision_time_ns=prepared.decision_time_ns),
                probe,
            )

    def test_duplicate_timestamps_choose_the_same_tie_broken_event(self):
        quotes = (
            quote_event("q-a", event_time_ns=T - ONE_SEC, available_time_ns=T - ONE_SEC),
            quote_event("q-b", event_time_ns=T, available_time_ns=T),
            quote_event("q-c", event_time_ns=T, available_time_ns=T),
            # Available only after the decision: neither implementation may see it.
            quote_event("q-future", event_time_ns=T, available_time_ns=T + 1),
        )
        before = quote_before_index(quotes, decision_time_ns=T)
        self.assertEqual(before(T).event_id, "q-c")
        for probe in (T - 2 * ONE_SEC, T - ONE_SEC, T, T + ONE_SEC):
            self.assertIs(
                before(probe),
                nearest_quote_before(quotes, event_time_ns=probe, decision_time_ns=T),
            )

    def test_empty_all_future_and_sparse_sets_have_no_invented_quote(self):
        future = (quote_event("future-1", event_time_ns=T, available_time_ns=T + 1),
                  quote_event("future-2", event_time_ns=T + 1, available_time_ns=T + 1))
        for quotes, probes in (
            ((), (T, T - ONE_SEC, T + ONE_SEC)),
            (future, (T, T - ONE_SEC, T + ONE_SEC)),
            ((quote_event("sparse", event_time_ns=T - 100 * ONE_SEC),),
             (T - 200 * ONE_SEC, T - 101 * ONE_SEC, T - 99 * ONE_SEC, T)),
        ):
            before = quote_before_index(quotes, decision_time_ns=T)
            for probe in probes:
                self.assertIs(before(probe), nearest_quote_before(quotes, event_time_ns=probe, decision_time_ns=T))

    def test_boundary_and_out_of_window_probes_are_equivalent(self):
        quotes = (
            quote_event("before", event_time_ns=T - 10 * ONE_SEC),
            quote_event("at-decision", event_time_ns=T),
            quote_event("after-decision", event_time_ns=T + 1),
            quote_event("available-late", event_time_ns=T - ONE_SEC, available_time_ns=T + 1),
        )
        before = quote_before_index(quotes, decision_time_ns=T)
        for probe in (T - 11 * ONE_SEC, T - 10 * ONE_SEC, T - 1, T, T + 1, T + ONE_SEC):
            self.assertIs(before(probe), nearest_quote_before(quotes, event_time_ns=probe, decision_time_ns=T))

    def test_index_is_built_for_the_decision_not_for_a_wall_clock(self):
        quotes = (
            quote_event("only", event_time_ns=T - 5 * ONE_SEC),
            quote_event("later", event_time_ns=T + 5 * ONE_SEC),
        )
        before = quote_before_index(quotes, decision_time_ns=T)
        self.assertEqual(before(T + 10 * ONE_SEC).event_id, "only")
        self.assertIsNone(before(T - 6 * ONE_SEC))


class ClassificationParityTests(unittest.TestCase):
    def test_trade_classification_matches_the_scan_with_interleaved_quotes(self):
        quotes = _dense_quotes(18_000)
        trades = _dense_trades(1_200)
        prepared = _prepared(quotes, trades)
        candidate = classify_trades_in_window(prepared, window_ns=300 * ONE_SEC)
        reference = _scan_classification(prepared, window_ns=300 * ONE_SEC)
        self.assertEqual(len(candidate[0]), 1_200)
        self.assertEqual(candidate, reference)

    def test_cvd_and_net_signed_share_match_the_scan_oracle(self):
        quotes = _dense_quotes(4_000)
        trades = _dense_trades(600)
        prepared = _prepared(quotes, trades)
        window_ns = 300 * ONE_SEC
        reference, _, _ = _scan_classification(prepared, window_ns=window_ns)
        known = [(side, signed) for _trade, side, signed, _method in reference if side != TradeSide.UNKNOWN]
        buyer_volume = sum(abs(signed) for side, signed in known if side == TradeSide.BUY)
        seller_volume = sum(abs(signed) for side, signed in known if side == TradeSide.SELL)
        classified_volume = buyer_volume + seller_volume
        expected_cvd = buyer_volume - seller_volume
        self.assertGreater(classified_volume, 0)
        expected_nss = expected_cvd / classified_volume

        ctx = CalculatorContext(
            prepared=prepared,
            request=SignalComputationRequest(window_ns=window_ns),
        )
        cvd = CvdCalculator().compute(ctx)
        nss = NetSignedShareCalculator().compute(ctx)
        self.assertIsNotNone(cvd.signal)
        self.assertIsNotNone(nss.signal)
        self.assertAlmostEqual(cvd.signal.value, expected_cvd)
        self.assertAlmostEqual(nss.signal.value, expected_nss)
        self.assertAlmostEqual(nss.signal.raw_value, expected_cvd)
        self.assertEqual(len(nss.signal.source_event_refs), len(reference))

    def test_classification_parity_holds_with_duplicate_quotes_and_provider_sides(self):
        quotes = (
            quote_event("q-1", event_time_ns=T - 2 * ONE_SEC, bid=100.0, ask=100.1),
            quote_event("q-2", event_time_ns=T - ONE_SEC, bid=101.0, ask=101.1),
            quote_event("q-3", event_time_ns=T - ONE_SEC, bid=102.0, ask=102.1),
            quote_event("late", event_time_ns=T - ONE_SEC, available_time_ns=T + 1),
        )
        trades = (
            trade_event("t-market", event_time_ns=T - ONE_SEC, price=101.05, quantity=10),
            trade_event("t-provider", event_time_ns=T, price=101.05, quantity=3, aggressor_side="SELL"),
            trade_event("t-tick", event_time_ns=T, price=103.0, quantity=2),
        )
        prepared = _prepared(quotes, trades)
        self.assertEqual(
            classify_trades_in_window(prepared, window_ns=300 * ONE_SEC),
            _scan_classification(prepared, window_ns=300 * ONE_SEC),
        )

    def test_empty_and_future_only_classification_parity(self):
        for quotes in ((), (quote_event("future", event_time_ns=T, available_time_ns=T + 1),)):
            prepared = _prepared(quotes, (trade_event("t-1", event_time_ns=T, price=100, quantity=1),))
            self.assertEqual(
                classify_trades_in_window(prepared, window_ns=300 * ONE_SEC),
                _scan_classification(prepared, window_ns=300 * ONE_SEC),
            )


if __name__ == "__main__":
    unittest.main()
