"""Local LLM idle-shutdown override and the model pre-start ahead of the universe slice clock. All fakes."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from market_platform_foundation.intelligence.inference import local_provider as lp  # noqa: E402
from market_platform_foundation.ui_api.paper_automation import PaperAutomationService  # noqa: E402


class IdleShutdownEnvTests(unittest.TestCase):
    def read(self, value):
        return lp.idle_shutdown_from_env({} if value is None else {lp.IDLE_SHUTDOWN_ENV: value})

    def test_default_is_unchanged_when_unset_blank_or_invalid(self):
        for value in (None, "", "abc", "nan", "inf-ish"):
            self.assertEqual(self.read(value), 15 * 60)

    def test_value_is_clamped(self):
        self.assertEqual(self.read("3600"), 3600.0)
        self.assertEqual(self.read("1"), lp.IDLE_SHUTDOWN_MIN_S)
        self.assertEqual(self.read("-5"), lp.IDLE_SHUTDOWN_MIN_S)
        self.assertEqual(self.read("999999"), lp.IDLE_SHUTDOWN_MAX_S)
        self.assertEqual(self.read("inf"), lp.IDLE_SHUTDOWN_MAX_S)

    def test_managed_server_takes_the_override(self):
        # The single construction site passes the env value (a full manifest is not needed to prove the wiring).
        source = Path(lp.__file__).read_text(encoding="utf-8")
        self.assertIn("idle_shutdown_s=idle_shutdown_from_env()", source)


class WarmUpTests(unittest.TestCase):
    def test_warm_up_returns_the_server_reason_and_is_none_without_a_server(self):
        provider = lp.LocalChatInferenceProvider(base_url="http://127.0.0.1:1", model_id="m",
                                                 server=SimpleNamespace(ensure_running=lambda: "LOCAL_RUNTIME_EXITED"))
        self.assertEqual(provider.warm_up(), "LOCAL_RUNTIME_EXITED")
        self.assertIsNone(lp.LocalChatInferenceProvider(base_url="http://127.0.0.1:1", model_id="m").warm_up())


class SliceWarmTests(unittest.TestCase):
    def service(self, provider, now_after):
        clock = lambda: now_after
        reevaluation = SimpleNamespace(actions=SimpleNamespace(_provider=provider))
        return SimpleNamespace(clock=clock, reevaluation=reevaluation)

    def warm(self, svc, runtime, now=1000.0):
        return PaperAutomationService._warm_local_engine(svc, dict(runtime=runtime), now)

    def test_successful_start_moves_the_slice_clock_to_after_the_start(self):
        svc = self.service(lambda: SimpleNamespace(warm_up=lambda: None), 1090.0)
        self.assertEqual(self.warm(svc, "LOCAL_MODEL"), 1090.0)

    def test_failed_start_keeps_the_original_time_and_does_not_raise(self):
        svc = self.service(lambda: SimpleNamespace(warm_up=lambda: "LOCAL_RUNTIME_START_TIMEOUT"), 1090.0)
        self.assertEqual(self.warm(svc, "LOCAL_MODEL"), 1000.0)

        def boom():
            raise RuntimeError("x")
        self.assertEqual(self.warm(self.service(lambda: SimpleNamespace(warm_up=boom), 1090.0), "LOCAL_MODEL"), 1000.0)
        self.assertEqual(self.warm(self.service(lambda: None, 1090.0), "LOCAL_MODEL"), 1000.0)

    def test_paid_engine_is_never_warmed(self):
        called = []
        svc = self.service(lambda: called.append(1), 1090.0)
        self.assertEqual(self.warm(svc, "PAID_API"), 1000.0)
        self.assertEqual(called, [])

    def test_slice_deadline_counts_from_the_warm_time(self):
        svc = self.service(lambda: SimpleNamespace(warm_up=lambda: None), 1090.0)
        svc._last_evaluated = lambda epoch, turns=False: {}
        policy = dict(schedule=dict(universe_evaluation_interval_seconds=300))
        engine = dict(runtime="LOCAL_MODEL")
        plan = PaperAutomationService._slice_plan(svc, {}, policy, PaperAutomationService._warm_local_engine(svc, engine, 1000.0), engine)
        self.assertEqual(plan["deadline_epoch"], 1090.0 + 300 * 0.4)


if __name__ == "__main__":
    unittest.main()
