"""The authorized dollar ceiling is enforced on the paid path, before any model call is made.

Every test uses fixture providers: no network, no key, no spend. The ceiling is supplied the way an operator
supplies it — as an explicit authorization — and the ledger is kept beside the engine's own daily budget file,
so no shared runtime state is touched.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from market_platform_foundation.intelligence.inference.anthropic_synthesis import DailyBudget  # noqa: E402
from market_platform_foundation.intelligence.inference.spending_authorization import (  # noqa: E402
    SPENDING_DAILY_CEILING, SPENDING_PRICE_UNKNOWN, SPENDING_SCHEDULE_VERSION, DailySpendAuthorization,
)
from market_platform_foundation.ui_api.screener_ai import ScreenerAiService  # noqa: E402
from market_platform_foundation.ui_api.screener_ai_runs import AiScreenerRuns  # noqa: E402
from tests.support.coverage_universe import (  # noqa: E402
    NOW, SCOPE, News, PagingReader, RankingProvider, full_tournament, universe,
)

setUpModule, tearDownModule = full_tournament()

LEDGER_NAME = "ai_spend_authorization.json"


def schedule(**rates) -> dict:
    """A verified price schedule for the fixture engine, exactly as the operator would supply one."""

    return {"schema": SPENDING_SCHEDULE_VERSION, "currency": "USD", "source": "operator-verified-fixture",
            "verified_at": "2026-10-01T00:00:00Z", "valid_until": "2026-11-01T00:00:00Z",
            "models": {RankingProvider.model_id: {"input_per_million": 3.0, "output_per_million": 15.0, **rates}}}


def settled(runs: AiScreenerRuns, account: str, run_id: str) -> dict:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        run = runs.read(account, run_id)
        if run["state"] != "RUNNING":
            return run
        time.sleep(0.01)
    raise AssertionError("run did not finish")


class SpendCeilingEnforcementTests(unittest.TestCase):
    def setUp(self) -> None:
        from market_platform_foundation.local_state.ai_screener_coverage import CoverageLedger
        patcher = patch("market_platform_foundation.local_state.ai_screener_coverage._LEDGER", CoverageLedger())
        patcher.start()
        self.addCleanup(patcher.stop)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.state = Path(temporary.name)
        self.ticks = [100.0]
        # A generous request/token allowance, so only the dollar ceiling can refuse a run here.
        self.budget = DailyBudget(self.state / "daily-budget.json", max_requests=100, max_tokens=10 ** 9,
                                  clock=lambda: NOW)

    def engine(self, *, priced: bool) -> RankingProvider:
        provider = RankingProvider()
        provider.budget = self.budget
        if priced:
            provider.price_schedule = schedule()
        return provider

    def runs_for(self, provider) -> AiScreenerRuns:
        service = ScreenerAiService(reader=PagingReader(universe(120, strong={119: 90.0})), news=News(provider),
                                    clock=lambda: NOW)
        return AiScreenerRuns(service, clock=lambda: NOW, monotonic=lambda: self.ticks[0])

    def completed(self, provider, authorized: str | None) -> dict:
        runs = self.runs_for(provider)
        environment = {"IMP_AI_SPEND_CEILING_DOLLARS": "" if authorized is None else authorized}
        with patch.dict(os.environ, environment):
            return settled(runs, "PAPER-1", runs.start("PAPER-1", SCOPE)["run_id"])

    def ledger(self, ceiling: float) -> DailySpendAuthorization:
        return DailySpendAuthorization(self.state / LEDGER_NAME, max_dollars=ceiling)

    def test_an_engine_with_no_verified_price_is_refused_rather_than_assumed_free(self):
        provider = self.engine(priced=False)

        done = self.completed(provider, "1000")

        self.assertEqual(done["summary"]["state"], "INCOMPLETE")
        self.assertEqual(done["summary"]["reason"], "AI_COVERAGE_BUDGET_INSUFFICIENT")
        self.assertEqual(done["summary"]["coverage"]["budget"]["dollar_ceiling"]["reason"], SPENDING_PRICE_UNKNOWN)
        # Nothing was sent: an unpriceable plan is never authorized just because it could not be costed.
        self.assertEqual(provider.calls, 0)
        self.assertIsNone(done["summary"]["candidate_run_id"])
        self.assertEqual([item["stage"] for item in done["stages"]],
                         ["ENUMERATION", "ELIGIBILITY", "PLANNING", "TOKEN_PLANNING", "REUSE_ASSESSMENT"])

    def test_a_ceiling_the_plan_cannot_fit_refuses_the_whole_run_before_the_first_call(self):
        provider = self.engine(priced=True)

        done = self.completed(provider, "0.01")

        self.assertEqual(done["summary"]["reason"], "AI_COVERAGE_BUDGET_INSUFFICIENT")
        self.assertEqual(done["summary"]["coverage"]["budget"]["dollar_ceiling"]["reason"], SPENDING_DAILY_CEILING)
        self.assertEqual(provider.calls, 0)

    def test_an_affordable_plan_runs_and_charges_the_day_conservatively(self):
        provider = self.engine(priced=True)

        done = self.completed(provider, "10000")

        self.assertEqual(done["summary"]["state"], "CURRENT", done["summary"].get("reason"))
        self.assertEqual(done["state"], "COMPLETED")
        self.assertEqual(provider.calls, 4)
        authorized = done["summary"]["coverage"]["budget"]["dollar_ceiling"]
        self.assertTrue(authorized["allowed"])
        self.assertIsNone(authorized["reason"])
        self.assertGreater(authorized["reserved_dollars"], 0.0)
        self.assertTrue(any(item["stage"] == "BUDGET_HELD" for item in done["stages"]))
        # The day carries the charge, so a later run cannot spend the same authorization a second time.
        status = self.ledger(10_000.0).status()
        self.assertGreater(status["spent_dollars"], 0.0)
        self.assertLess(status["remaining_dollars"], 10_000.0)

    def test_an_unauthorized_run_is_not_gated_by_a_ceiling_and_claims_no_dollars(self):
        provider = self.engine(priced=True)

        done = self.completed(provider, None)

        self.assertEqual(done["summary"]["state"], "CURRENT", done["summary"].get("reason"))
        self.assertEqual(provider.calls, 4)
        self.assertNotIn("dollar_ceiling", done["summary"]["coverage"]["budget"] or {})
        self.assertFalse((self.state / LEDGER_NAME).exists())

    def test_a_ceiling_that_cannot_be_parsed_refuses_the_run_instead_of_vanishing(self):
        provider = self.engine(priced=True)

        done = self.completed(provider, "not a number")

        self.assertEqual(provider.calls, 0)
        self.assertIn("SPENDING_CEILING_INVALID", json.dumps(done))


if __name__ == "__main__":
    unittest.main()
