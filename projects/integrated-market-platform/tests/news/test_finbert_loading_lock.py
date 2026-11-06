"""FinBERT background-load lock: callers must never wait for a slow import or model load.

No transformers, torch, model weights, network or GPU are used. Every loader is a fake; the
tests measure only the lock/state behavior that caused the 2026-11-06 Paper caller stall.
"""

from __future__ import annotations

import sys
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from market_platform_foundation.news.finbert_sentiment import (  # noqa: E402
    BASIS,
    FinbertSentiment,
    LoadedModel,
)

LABEL_WORDS = {"raises": "positive", "record": "positive", "fines": "negative", "plunge": "negative"}


def _classify(texts: list[str]) -> list[list[dict[str, float | str]]]:
    rows = []
    for text in texts:
        label = next((value for key, value in LABEL_WORDS.items() if key in text.lower()), "neutral")
        probabilities = {"positive": 0.05, "neutral": 0.05, "negative": 0.05}
        probabilities[label] = 0.9
        rows.append([{"label": key, "score": value} for key, value in probabilities.items()])
    return rows


def _loader(*, started: threading.Event | None = None, gate: threading.Event | None = None,
            error: BaseException | None = None):
    def load(path: Path) -> LoadedModel:
        if started is not None:
            started.set()
        if gate is not None:
            gate.wait(5)
        if error is not None:
            raise error
        return LoadedModel(_classify, "ProsusAI/finbert", "cfg123", str(path))
    return load


def _wait_for(predicate, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


class FinbertBackgroundLoadingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.path = str(ROOT / "tests")

    def test_concurrent_callers_do_not_wait_for_the_background_load(self) -> None:
        started, gate = threading.Event(), threading.Event()
        model = FinbertSentiment(model_path=self.path, loader=_loader(started=started, gate=gate),
                                 background_load=True)
        first = model.score(["Company raises guidance"])
        self.assertEqual((first[0]["state"], first[0]["reason"]), ("NOT_SCORED", "MODEL_LOADING"))
        self.assertTrue(started.wait(2), "the background loader did not start")

        outputs: list[list[dict[str, object]]] = []
        failures: list[BaseException] = []

        def call() -> None:
            try:
                outputs.append(model.score(["Company raises guidance"]))
            except BaseException as exc:  # noqa: BLE001 - the assertion reports the failure
                failures.append(exc)

        callers = [threading.Thread(target=call, daemon=True) for _ in range(8)]
        for caller in callers:
            caller.start()
        for caller in callers:
            caller.join(1.0)

        self.assertEqual(failures, [])
        self.assertFalse(any(caller.is_alive() for caller in callers), "a caller waited for the load lock")
        self.assertEqual(len(outputs), 8)
        self.assertTrue(all(item[0]["reason"] == "MODEL_LOADING" for item in outputs))
        self.assertEqual(model.load_count, 1, "concurrent callers started more than one load")

        gate.set()
        self.assertTrue(_wait_for(lambda: model.status()["loaded"]))
        self.assertEqual(model.score(["Company raises guidance"])[0]["label"], "POSITIVE")
        self.assertEqual(model.load_count, 1)

    def test_a_slow_loader_does_not_delay_the_second_caller(self) -> None:
        started, gate = threading.Event(), threading.Event()
        model = FinbertSentiment(model_path=self.path, loader=_loader(started=started, gate=gate),
                                 background_load=True)
        model.score(["Company raises guidance"])
        self.assertTrue(started.wait(2))

        result: list[list[dict[str, object]]] = []
        caller = threading.Thread(target=lambda: result.append(model.score(["Company raises guidance"])),
                                  daemon=True)
        started_at = time.perf_counter()
        caller.start()
        caller.join(0.25)
        elapsed = time.perf_counter() - started_at
        try:
            self.assertFalse(caller.is_alive(), f"second caller took {elapsed:.3f}s behind the load lock")
            self.assertLess(elapsed, 0.25)
            self.assertEqual(result[0][0]["reason"], "MODEL_LOADING")
        finally:
            gate.set()
            caller.join(2)
        self.assertTrue(_wait_for(lambda: model.status()["loaded"]))

    def test_a_failed_import_is_a_sticky_state_and_is_not_retried(self) -> None:
        started, gate = threading.Event(), threading.Event()
        model = FinbertSentiment(model_path=self.path,
                                 loader=_loader(started=started, gate=gate, error=ImportError("torch")),
                                 background_load=True)
        first = model.score(["Company raises guidance"])
        self.assertEqual(first[0]["reason"], "MODEL_LOADING")
        self.assertTrue(started.wait(2))
        gate.set()
        self.assertTrue(_wait_for(lambda: model.status()["state"] == "UNAVAILABLE"))
        self.assertEqual(model.status()["reason"], "TRANSFORMERS_NOT_INSTALLED")
        self.assertEqual(model.load_count, 1)

        again = model.score(["Company raises guidance"])
        self.assertEqual((again[0]["state"], again[0]["label"]), ("UNAVAILABLE", None))
        self.assertEqual(model.load_count, 1, "a failed load was retried implicitly")

    def test_an_initialization_error_is_reported_and_not_retried(self) -> None:
        started, gate = threading.Event(), threading.Event()
        model = FinbertSentiment(model_path=self.path,
                                 loader=_loader(started=started, gate=gate, error=RuntimeError("bad weights")),
                                 background_load=True)
        model.score(["Company raises guidance"])
        self.assertTrue(started.wait(2))
        gate.set()
        self.assertTrue(_wait_for(lambda: model.status()["state"] == "UNAVAILABLE"))
        self.assertEqual(model.status()["reason"], "MODEL_LOAD_FAILED")
        model.score(["Company raises guidance"])
        self.assertEqual(model.load_count, 1)

    def test_unsupported_labels_fail_closed_without_a_retry(self) -> None:
        started, gate = threading.Event(), threading.Event()
        model = FinbertSentiment(model_path=self.path,
                                 loader=_loader(started=started, gate=gate,
                                                error=ValueError("UNSUPPORTED_LABELS")),
                                 background_load=True)
        model.score(["Company raises guidance"])
        self.assertTrue(started.wait(2))
        gate.set()
        self.assertTrue(_wait_for(lambda: model.status()["state"] == "UNAVAILABLE"))
        self.assertEqual(model.status()["reason"], "UNSUPPORTED_LABELS")
        model.score(["Company raises guidance"])
        self.assertEqual(model.load_count, 1)

    def test_repeated_start_load_during_initialization_starts_one_thread(self) -> None:
        started, gate = threading.Event(), threading.Event()
        model = FinbertSentiment(model_path=self.path, loader=_loader(started=started, gate=gate),
                                 background_load=True)
        model.start_load()
        self.assertTrue(started.wait(2))
        for _ in range(10):
            model.start_load()
        self.assertEqual(model.load_count, 1)
        self.assertEqual(model.status()["reason"], "MODEL_LOADING")

        gate.set()
        self.assertTrue(_wait_for(lambda: model.status()["loaded"]))
        self.assertEqual(model.score(["Company raises guidance"])[0]["label"], "POSITIVE")
        self.assertEqual(model.load_count, 1)

    def test_a_load_that_outlives_the_callers_never_blocks_them(self) -> None:
        started, gate = threading.Event(), threading.Event()
        model = FinbertSentiment(model_path=self.path, loader=_loader(started=started, gate=gate),
                                 background_load=True)
        model.start_load()
        self.assertTrue(started.wait(2))
        # The loader is deliberately held beyond the join below: this is the "slow/blocked import" case.
        callers = [threading.Thread(target=lambda: model.score(["Company raises guidance"]), daemon=True)
                   for _ in range(5)]
        for caller in callers:
            caller.start()
        for caller in callers:
            caller.join(0.5)
        try:
            self.assertFalse(any(caller.is_alive() for caller in callers))
            self.assertEqual(model.status()["reason"], "MODEL_LOADING")
        finally:
            gate.set()
            for caller in callers:
                caller.join(2)
        self.assertTrue(_wait_for(lambda: model.status()["loaded"]))
        self.assertEqual(model.score(["Company raises guidance"])[0]["label"], "POSITIVE")

    def test_inference_semantics_are_unchanged(self) -> None:
        # Synchronous mode here: this test isolates label/probability/cache parity, not the load thread.
        model = FinbertSentiment(model_path=self.path, loader=_loader(), background_load=False)
        texts = ["Company raises guidance", "Regulator fines bank; shares plunge",
                 "Company will hold its annual meeting", "  "]
        scores = model.score(texts)
        self.assertEqual([item["label"] for item in scores], ["POSITIVE", "NEGATIVE", "NEUTRAL", None])
        self.assertEqual(scores[3]["state"], "NOT_SCORED")
        self.assertEqual({item.get("basis") for item in scores[:3]}, {BASIS})
        for item in scores[:3]:
            self.assertEqual(set(item["probabilities"]), {"positive", "neutral", "negative"})
            self.assertAlmostEqual(sum(item["probabilities"].values()), 1.0, places=6)

        # The cache is still used after a background load: no second inference for the same text.
        model.score(texts[:1])
        self.assertEqual(model.inference_calls, 1)


if __name__ == "__main__":
    unittest.main()
