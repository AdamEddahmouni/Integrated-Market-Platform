"""Price-aware dollar authorization: unknown prices fail closed, ceilings hold, spend cannot double-book.

No network and no provider call is made anywhere in this module: every schedule is a local fixture.
"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from market_platform_foundation.intelligence.inference.spending_authorization import (  # noqa: E402
    SPENDING_DAILY_CEILING, SPENDING_PRICE_UNKNOWN, SPENDING_SCHEDULE_VERSION, SPENDING_STATE_UNREADABLE,
    DailySpendAuthorization, max_call_cost,
)

NOW = "2026-10-12T12:00:00Z"
DAY = 1_792_000_000.0  # 2026-10-12 UTC


class Clock:
    def __init__(self, now=DAY):
        self.now = now

    def __call__(self):
        return self.now


def schedule(**models):
    return {"schema": SPENDING_SCHEDULE_VERSION, "currency": "USD", "source": "claude-pricing-verified-2026-10-12",
            "verified_at": "2026-10-12T00:00:00Z", "valid_until": "2027-01-01T00:00:00Z", "models": models}


HAIKU55 = {"input_per_million": 1.0, "output_per_million": 5.0, "long_context_threshold_tokens": 200_000,
           "long_input_per_million": 2.0, "long_output_per_million": 10.0}


class PriceQuoteTests(unittest.TestCase):
    """An unestablishable price must never become a zero or optimistic estimate."""

    def quote(self, sched, **over):
        return max_call_cost(sched, model_id=over.pop("model_id", "claude-haiku-5-5"),
                             input_tokens=over.pop("input_tokens", 1_000_000),
                             output_tokens=over.pop("output_tokens", 1_000_000), now=over.pop("now", NOW))

    def test_verified_schedule_prices_standard_tier(self):
        got = self.quote(schedule(**{"claude-haiku-5-5": HAIKU55}), input_tokens=100_000, output_tokens=1_000_000)
        self.assertEqual(got["tier"], "STANDARD_TIER")
        self.assertEqual(got["estimated_dollars"], 5.1)  # 100K in at $1 + 1M out at $5
        self.assertTrue(got["is_ceiling"])
        self.assertIsNone(got["actual_charges"])
        self.assertEqual(got["price_source"], "claude-pricing-verified-2026-10-12")

    def test_late_input_selects_long_context_tier(self):
        got = self.quote(schedule(**{"claude-haiku-5-5": HAIKU55}), input_tokens=300_000, output_tokens=0)
        self.assertEqual(got["tier"], "LONG_CONTEXT_TIER")
        self.assertEqual(got["estimated_dollars"], 0.6)  # 300K in at $2

    def test_threshold_boundary_is_not_long_context(self):
        got = self.quote(schedule(**{"claude-haiku-5-5": HAIKU55}), input_tokens=200_000, output_tokens=0)
        self.assertEqual(got["tier"], "STANDARD_TIER")

    def test_declared_long_tier_without_rates_is_unpriceable(self):
        entry = {"input_per_million": 1.0, "output_per_million": 5.0, "long_context_threshold_tokens": 100}
        self.assertIsNone(self.quote(schedule(**{"claude-haiku-5-5": entry}), input_tokens=200))

    def test_invalid_long_threshold_is_unpriceable(self):
        entry = {**HAIKU55, "long_context_threshold_tokens": 0}
        self.assertIsNone(self.quote(schedule(**{"claude-haiku-5-5": entry})))

    def test_unknown_model_is_unpriceable(self):
        self.assertIsNone(self.quote(schedule(**{"claude-haiku-5-5": HAIKU55}), model_id="claude-opus-9-9"))

    def test_missing_or_wrong_schema_is_unpriceable(self):
        self.assertIsNone(self.quote({"currency": "USD", "source": "x", "verified_at": "2026-10-12T00:00:00Z",
                                      "valid_until": "2027-01-01T00:00:00Z", "models": {"claude-haiku-5-5": HAIKU55}}))
        self.assertIsNone(self.quote({"schema": "ai-price-schedule/0.0.1", "currency": "USD", "source": "x",
                                      "verified_at": "2026-10-12T00:00:00Z", "valid_until": "2027-01-01T00:00:00Z",
                                      "models": {"claude-haiku-5-5": HAIKU55}}))

    def test_expired_schedule_is_unpriceable(self):
        stale = schedule(**{"claude-haiku-5-5": HAIKU55})
        stale["valid_until"] = "2026-10-11T00:00:00Z"
        self.assertIsNone(self.quote(stale))

    def test_unverified_future_schedule_is_unpriceable(self):
        ahead = schedule(**{"claude-haiku-5-5": HAIKU55})
        ahead["verified_at"] = "2026-10-13T00:00:00Z"
        self.assertIsNone(self.quote(ahead))

    def test_unanchored_verification_is_unpriceable(self):
        for field in ("verified_at", "valid_until"):
            broken = schedule(**{"claude-haiku-5-5": HAIKU55})
            broken[field] = "yesterday"
            self.assertIsNone(self.quote(broken), field)
            naive = schedule(**{"claude-haiku-5-5": HAIKU55})
            naive[field] = "2026-10-12T00:00:00"
            self.assertIsNone(self.quote(naive), field)

    def test_unattributed_or_foreign_currency_schedule_is_unpriceable(self):
        self.assertIsNone(self.quote({"schema": SPENDING_SCHEDULE_VERSION, "currency": "USD", "verified_at": NOW,
                                      "valid_until": "2027-01-01T00:00:00Z",
                                      "models": {"claude-haiku-5-5": HAIKU55}}))
        foreign = schedule(**{"claude-haiku-5-5": HAIKU55})
        foreign["currency"] = "EUR"
        self.assertIsNone(self.quote(foreign))

    def test_non_finite_or_negative_rates_are_unpriceable(self):
        for input_rate, output_rate in ((-1.0, 5.0), (1.0, float("nan")), (float("inf"), 1.0), ("1.0", 5.0), (True, 5.0)):
            entry = {**HAIKU55, "input_per_million": input_rate, "output_per_million": output_rate}
            # A short prompt selects the standard tier, which is the tier whose rates are broken here.
            self.assertIsNone(self.quote(schedule(**{"claude-haiku-5-5": entry}), input_tokens=1_000),
                              (input_rate, output_rate))

    def test_missing_schedule_or_negative_token_count_is_unpriceable(self):
        self.assertIsNone(self.quote(None))
        self.assertIsNone(self.quote([]))
        self.assertIsNone(self.quote(schedule(**{"claude-haiku-5-5": HAIKU55}), input_tokens=-1))
        self.assertIsNone(self.quote(schedule(**{"claude-haiku-5-5": HAIKU55}), output_tokens=-1))

    def test_legacy_single_model_price_dict_still_applies_to_its_own_model_only(self):
        legacy = {"model_id": "claude-haiku-4-5", "currency": "USD", "source": "operator-supplied",
                  "verified_at": "2026-10-12T00:00:00Z", "valid_until": "2027-01-01T00:00:00Z",
                  "input_per_million": 0.8, "output_per_million": 4.0}
        got = self.quote(legacy, model_id="claude-haiku-4-5", input_tokens=1_000_000, output_tokens=1_000_000)
        self.assertEqual(got["estimated_dollars"], 4.8)
        self.assertIsNone(self.quote(legacy, model_id="claude-haiku-5-5"))

    def test_model_price_inherits_schedule_verification_identity(self):
        got = self.quote(schedule(**{"claude-haiku-5-5": {"input_per_million": 1.0, "output_per_million": 5.0}}),
                         input_tokens=0, output_tokens=1_000_000)
        self.assertEqual(got["price_source"], "claude-pricing-verified-2026-10-12")
        self.assertEqual(got["valid_until"], "2027-01-01T00:00:00Z")


class InactiveLedgerTests(unittest.TestCase):
    """Without an authorized ceiling the gate is inert: request/token caps stay the only limit."""

    def test_unconfigured_ledger_blocks_nothing_and_charges_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = DailySpendAuthorization(Path(tmp) / "spend.json")
            self.assertFalse(ledger.active)
            verdict = ledger.authorize("run-1", None)
            self.assertEqual(verdict, {"active": False, "allowed": True, "reason": None, "reserved_dollars": 0.0,
                                       "ceiling_dollars": None, "committed_dollars": None, "remaining_dollars": None})
            self.assertEqual(ledger.settle("run-1", actual_dollars=99.0)["active"], False)
            self.assertEqual(ledger.release("run-1")["active"], False)
            status = ledger.status()
            self.assertEqual((status["active"], status["max_dollars"], status["spent_dollars"]), (False, None, 0.0))

    def test_invalid_ceiling_is_rejected_rather_than_coerced(self):
        for bad in (-1, float("nan"), float("inf"), "10", True):
            with self.assertRaises(ValueError):
                DailySpendAuthorization(None, max_dollars=bad)


class CeilingTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "spend.json"
        self.clock = Clock()
        self.ledger = DailySpendAuthorization(self.path, max_dollars=10.0, clock=self.clock)

    def tearDown(self):
        self._tmp.cleanup()

    def quote(self, dollars):
        return {"estimated_dollars": dollars, "is_ceiling": True}

    def test_unknown_price_refuses_the_request(self):
        verdict = self.ledger.authorize("run-1", None)
        self.assertFalse(verdict["allowed"])
        self.assertEqual(verdict["reason"], SPENDING_PRICE_UNKNOWN)
        self.assertEqual(verdict["reserved_dollars"], 0.0)

    def test_reservation_is_held_and_counts_toward_the_ceiling(self):
        first = self.ledger.authorize("run-1", self.quote(4.0))
        self.assertTrue(first["allowed"])
        self.assertEqual((first["reserved_dollars"], first["remaining_dollars"]), (4.0, 6.0))
        second = self.ledger.authorize("run-2", self.quote(6.0))
        self.assertTrue(second["allowed"])
        self.assertEqual(second["remaining_dollars"], 0.0)

    def test_reservations_cannot_double_book_the_last_dollar(self):
        self.assertTrue(self.ledger.authorize("run-1", self.quote(4.0))["allowed"])
        refused = self.ledger.authorize("run-2", self.quote(6.0000005))
        self.assertFalse(refused["allowed"])
        self.assertEqual(refused["reason"], SPENDING_DAILY_CEILING)
        # The refusal changed nothing: the first run keeps its reservation and the ceiling is not spent.
        self.assertEqual(self.ledger.status()["held_dollars"], 4.0)

    def test_settled_actual_cost_releases_the_difference(self):
        self.ledger.authorize("run-1", self.quote(4.0))
        settled = self.ledger.settle("run-1", actual_dollars=1.25)
        self.assertEqual((settled["settled_dollars"], settled["charged_dollars"]), (1.25, 1.25))
        self.assertEqual(self.ledger.status()["remaining_dollars"], 8.75)

    def test_unreported_usage_keeps_the_worst_case_charged(self):
        self.ledger.authorize("run-1", self.quote(4.0))
        settled = self.ledger.settle("run-1", actual_dollars=None)
        self.assertEqual(settled["settled_dollars"], 4.0)
        self.assertFalse(settled["overrun"])

    def test_unusable_reported_cost_keeps_the_worst_case_charged(self):
        for bad in (-1.0, float("nan"), "1.0", True):
            ledger = DailySpendAuthorization(Path(self._tmp.name) / f"{bad}.json", max_dollars=10.0, clock=self.clock)
            ledger.authorize("run-1", self.quote(4.0))
            self.assertEqual(ledger.settle("run-1", actual_dollars=bad)["settled_dollars"], 4.0, bad)

    def test_cost_above_the_reservation_is_recorded_and_blocks_further_spend(self):
        self.ledger.authorize("run-1", self.quote(4.0))
        settled = self.ledger.settle("run-1", actual_dollars=7.5)
        self.assertTrue(settled["overrun"])
        after = self.ledger.authorize("run-2", self.quote(0.0))
        self.assertFalse(after["allowed"])
        self.assertEqual(after["reason"], "SPENDING_USAGE_EXCEEDED_RESERVATION")

    def test_release_returns_an_unused_hold(self):
        self.ledger.authorize("run-1", self.quote(4.0))
        self.assertEqual(self.ledger.release("run-1")["released_dollars"], 4.0)
        self.assertEqual(self.ledger.status()["remaining_dollars"], 10.0)
        self.assertEqual(self.ledger.release("never-held")["released_dollars"], 0.0)

    def test_last_hold_of_a_run_is_the_only_reservation_that_run_holds(self):
        self.ledger.authorize("run-1", self.quote(4.0))
        self.ledger.authorize("run-1", self.quote(6.0))
        self.assertEqual(self.ledger.status()["held_dollars"], 6.0)
        self.assertEqual(self.ledger.settle("run-1", actual_dollars=None)["charged_dollars"], 6.0)
        self.assertEqual(self.ledger.status()["held_dollars"], 0.0)

    def test_reported_spend_after_the_hold_is_gone_is_still_charged(self):
        # A cost the provider reported is real spend. It is charged and flagged, never dropped for want of a hold.
        settled = self.ledger.settle("never-held", actual_dollars=2.0)
        self.assertEqual(settled["settled_dollars"], 2.0)
        self.assertTrue(settled["overrun"])
        self.assertEqual(self.ledger.status()["spent_dollars"], 2.0)

    def test_new_utc_day_starts_with_a_fresh_ceiling(self):
        self.ledger.authorize("run-1", self.quote(9.0))
        self.ledger.settle("run-1", actual_dollars=9.0)
        self.clock.now = DAY + 86_400.0
        self.assertEqual(self.ledger.status()["remaining_dollars"], 10.0)
        self.assertTrue(self.ledger.authorize("run-2", self.quote(10.0))["allowed"])

    def test_state_survives_a_restart(self):
        self.ledger.authorize("run-1", self.quote(4.0))
        self.ledger.settle("run-1", actual_dollars=3.0)
        reopened = DailySpendAuthorization(self.path, max_dollars=10.0, clock=self.clock)
        self.assertEqual(reopened.status()["remaining_dollars"], 7.0)

    def test_concurrent_reservations_from_threads_never_exceed_the_ceiling(self):
        verdicts, lock = [], threading.Lock()

        def attempt(index):
            got = DailySpendAuthorization(self.path, max_dollars=10.0, clock=self.clock).authorize(
                f"run-{index}", self.quote(2.0))
            with lock:
                verdicts.append(got["allowed"])

        threads = [threading.Thread(target=attempt, args=(index,)) for index in range(12)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        # Six $2 reservations fit under $10; the rest must be refused rather than overbooked.
        self.assertEqual(sum(1 for allowed in verdicts if allowed), 5)
        self.assertEqual(self.ledger.status()["held_dollars"], 10.0)

    def test_unknown_persisted_spend_fails_closed(self):
        self.ledger.authorize("run-1", self.quote(4.0))
        for broken in ('{"day": "2026-10-12", "charged_micro": "lots", "holds": {}}', "not json",
                       '{"day": "12/10/2026", "charged_micro": 0, "holds": {}}',
                       '{"day": "2026-10-12", "charged_micro": -5, "holds": {}}',
                       '{"day": "2026-10-12", "charged_micro": 0, "holds": {"r": {"micro": 1, "touched": "soon"}}}',
                       '{"day": "2026-10-12", "charged_micro": 0, "holds": {}, "overrun": 1}'):
            self.path.write_text(broken, encoding="utf-8")
            for operation in (lambda led: led.status(), lambda led: led.authorize("run-2", self.quote(0.0))):
                with self.assertRaises(ValueError) as caught:
                    operation(DailySpendAuthorization(self.path, max_dollars=10.0, clock=self.clock))
                self.assertEqual(str(caught.exception), SPENDING_STATE_UNREADABLE)

    def test_persisted_spend_under_another_ceiling_is_not_reinterpreted(self):
        self.ledger.authorize("run-1", self.quote(4.0))
        self.ledger.settle("run-1", actual_dollars=4.0)
        with self.assertRaises(ValueError) as caught:
            DailySpendAuthorization(self.path, max_dollars=100.0, clock=self.clock)
        self.assertEqual(str(caught.exception), SPENDING_STATE_UNREADABLE)

    def test_idle_hold_from_a_dead_run_expires(self):
        self.ledger.authorize("run-1", self.quote(4.0))
        self.clock.now = DAY + 7200.0
        self.assertEqual(self.ledger.status()["held_dollars"], 0.0)
        self.assertEqual(self.ledger.status()["remaining_dollars"], 10.0)

    def test_ledger_is_serializable_evidence(self):
        self.ledger.authorize("run-1", self.quote(1.0))
        document = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(document["max_micro"], 10_000_000)
        self.assertEqual(document["charged_micro"], 0)
        self.assertEqual(list(document["holds"]), ["run-1"])


class QuoteToLedgerTests(unittest.TestCase):
    """The two halves meet: a real quote from a real schedule is what the ceiling reserves."""

    def test_priced_quote_reserves_and_an_unpriceable_one_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = DailySpendAuthorization(Path(tmp) / "spend.json", max_dollars=5.0, clock=Clock())
            priced = max_call_cost(schedule(**{"claude-haiku-5-5": HAIKU55}), model_id="claude-haiku-5-5",
                                   input_tokens=100_000, output_tokens=0, now=NOW)
            self.assertEqual(priced["estimated_dollars"], 0.1)
            self.assertTrue(ledger.authorize("run-1", priced)["allowed"])
            self.assertTrue(ledger.authorize("run-2", priced)["allowed"])  # a second $0.10 also fits under $5
            unpriceable = max_call_cost(None, model_id="claude-haiku-5-5", input_tokens=1, output_tokens=1, now=NOW)
            verdict = ledger.authorize("run-3", unpriceable)
            self.assertFalse(verdict["allowed"])
            self.assertEqual(verdict["reason"], SPENDING_PRICE_UNKNOWN)


if __name__ == "__main__":
    unittest.main()
