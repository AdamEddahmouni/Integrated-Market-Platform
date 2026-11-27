"""Live workspace lanes fail closed; they must not substitute fixture data.

Ported from cursor/quality-fail-closed-2-d1ba (eeb922ef). The live-mark rule from
that branch is not ported: whether a labelled STALE mark may move Paper equity is
an open policy question.
"""

from __future__ import annotations

import sys
import unittest
from types import SimpleNamespace
from unittest import mock

ROOT = __import__("pathlib").Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SRC))

from market_platform_foundation.market_data.provider_lifecycle import ProviderConnectionState
from market_platform_foundation.ui_api import live_projections, workspace_evidence

_BOOK_FIXTURE = "market_platform_foundation.providers.projections.build_workspace_order_book_payload"
_FLOW_FIXTURE = "market_platform_foundation.providers.projections.build_workspace_order_flow_payload"


def _fresh_book(**overrides: object) -> dict:
    book = {
        "asks": [{"price": 190.2, "size": 2}],
        "available_time_ns": 1_000,
        "bids": [{"price": 190.1, "size": 1}],
        "book_state_valid": True,
        "book_status": "VALID",
        "event_time_ns": 900,
        "freshness_status": "FRESH",
        "quality": "PASS",
    }
    book.update(overrides)
    return book


def _trade() -> dict:
    return {"aggressor_side": "BUY", "quantity": 1, "event_time_ns": 1, "price": 190.1}


def _runtime(
    *,
    book: dict | None = None,
    trades: list | None = None,
    freshness_ms: int | None = 100,
    connection: ProviderConnectionState = ProviderConnectionState.CONNECTED,
) -> SimpleNamespace:
    depth = SimpleNamespace(account_entitled=True)
    return SimpleNamespace(
        capability_registry=SimpleNamespace(get=lambda _cap: depth),
        lifecycle=SimpleNamespace(connection_state=connection),
        state=SimpleNamespace(
            book_for=lambda _symbol: book,
            freshness_ms=lambda _symbol: freshness_ms,
            metrics_report=lambda: {},
            trades_for=lambda _symbol: list(trades or []),
        ),
    )


def _live(runtime: SimpleNamespace | None):
    return mock.patch.object(live_projections, "_runtime_or_none", return_value=runtime)


class LiveOrderBookFailClosedTests(unittest.TestCase):
    def test_stale_book_is_unavailable_without_snapshots(self) -> None:
        with _live(_runtime(book=_fresh_book(quality="STALE", freshness_status="STALE"))):
            payload = live_projections.build_live_order_book_payload("aapl")
        assert payload is not None
        self.assertFalse(payload["available"])
        self.assertEqual(payload["reason"], "STALE_BOOK")
        self.assertEqual(payload["state"], "STALE")
        self.assertEqual(payload["source"], "LIVE_OBSERVATIONAL")
        self.assertEqual(payload["symbol"], "AAPL")
        self.assertNotIn("snapshots", payload)

    def test_book_status_stale_alone_blocks(self) -> None:
        with _live(_runtime(book=_fresh_book(book_status="STALE"))):
            payload = live_projections.build_live_order_book_payload("AAPL")
        assert payload is not None
        self.assertEqual(payload["reason"], "STALE_BOOK")

    def test_invalid_book_blocks(self) -> None:
        with _live(_runtime(book=_fresh_book(book_state_valid=False))):
            payload = live_projections.build_live_order_book_payload("AAPL")
        assert payload is not None
        self.assertFalse(payload["available"])
        self.assertEqual(payload["reason"], "INVALID_BOOK")

    def test_unhealthy_feed_blocks_fresh_book(self) -> None:
        for state in (
            ProviderConnectionState.DISCONNECTED,
            ProviderConnectionState.RECONNECTING,
            ProviderConnectionState.ERROR,
            ProviderConnectionState.DISABLED,
        ):
            with self.subTest(state=state), _live(_runtime(book=_fresh_book(), connection=state)):
                payload = live_projections.build_live_order_book_payload("AAPL")
                assert payload is not None
                self.assertEqual(payload["reason"], "LIVE_FEED_UNHEALTHY")

    def test_missing_live_book_does_not_return_none(self) -> None:
        with _live(_runtime(book=None)):
            payload = live_projections.build_live_order_book_payload("AAPL")
        assert payload is not None
        self.assertFalse(payload["available"])
        self.assertEqual(payload["reason"], "NO_LIVE_BOOK")

    def test_stale_live_book_does_not_fall_back_to_fixture(self) -> None:
        fixture = mock.Mock(return_value={"available": True, "source": "FIXTURE"})
        with _live(_runtime(book=_fresh_book(quality="STALE"))), mock.patch(_BOOK_FIXTURE, fixture):
            payload = live_projections.resolve_workspace_order_book_payload(
                "AAPL", as_of_context={}, prediction_cutoff=0
            )
        fixture.assert_not_called()
        self.assertFalse(payload["available"])
        self.assertEqual(payload["reason"], "STALE_BOOK")

    def test_live_off_still_uses_fixture_workspace_book(self) -> None:
        fixture = mock.Mock(return_value={"available": True, "source": "FIXTURE"})
        with _live(None), mock.patch(_BOOK_FIXTURE, fixture):
            payload = live_projections.resolve_workspace_order_book_payload(
                "AAPL", as_of_context={"as_of_time": "t"}, prediction_cutoff=1
            )
        fixture.assert_called_once()
        self.assertEqual(payload["source"], "FIXTURE")

    def test_controlled_book_is_labelled_synthetic_not_observational(self) -> None:
        with _live(_runtime(book=_fresh_book(provider="CONTROLLED_FIXTURE"))):
            payload = live_projections.build_live_order_book_payload("AAPL")
        self.assertEqual(payload["provider_id"], "CONTROLLED_FIXTURE")
        self.assertEqual(payload["source"], "CONTROLLED_FIXTURE")
        self.assertEqual(payload["snapshots"][0]["epistemic_class"], "CONTROLLED_SYNTHETIC")

    def test_fresh_book_remains_available(self) -> None:
        with _live(_runtime(book=_fresh_book())):
            payload = live_projections.build_live_order_book_payload("AAPL")
        assert payload is not None
        self.assertTrue(payload["available"])
        self.assertEqual(payload["source"], "LIVE_OBSERVATIONAL")
        self.assertEqual(payload["snapshots"][0]["best_bid"], 190.1)


class LiveOrderFlowFailClosedTests(unittest.TestCase):
    def test_unavailable_live_flow_does_not_fall_back_to_fixture(self) -> None:
        fixture = mock.Mock(return_value={"available": True, "source": "FIXTURE"})
        with _live(_runtime(trades=[], book=None)), mock.patch(_FLOW_FIXTURE, fixture):
            payload = live_projections.resolve_workspace_order_flow_payload(
                "AAPL", as_of_context={}, prediction_cutoff=0
            )
        fixture.assert_not_called()
        self.assertFalse(payload["available"])
        self.assertEqual(payload["reason"], "NO_LIVE_TRADES")
        self.assertNotIn("cvd", payload)

    def test_live_off_still_uses_fixture_workspace_flow(self) -> None:
        fixture = mock.Mock(return_value={"available": True, "source": "FIXTURE"})
        with _live(None), mock.patch(_FLOW_FIXTURE, fixture):
            payload = live_projections.resolve_workspace_order_flow_payload(
                "AAPL", as_of_context={}, prediction_cutoff=0
            )
        fixture.assert_called_once()
        self.assertEqual(payload["source"], "FIXTURE")

    def test_disconnected_feed_blocks_cvd(self) -> None:
        runtime = _runtime(trades=[_trade()], connection=ProviderConnectionState.DISCONNECTED)
        with _live(runtime):
            payload = live_projections.build_live_order_flow_payload("AAPL")
        assert payload is not None
        self.assertFalse(payload["available"])
        self.assertEqual(payload["reason"], "LIVE_FEED_UNHEALTHY")
        self.assertNotIn("cvd", payload)

    def test_stale_feed_blocks_cvd(self) -> None:
        with _live(_runtime(trades=[_trade()], freshness_ms=5001)):
            payload = live_projections.build_live_order_flow_payload("AAPL")
        assert payload is not None
        self.assertFalse(payload["available"])
        self.assertEqual(payload["reason"], "STALE_TRADES")
        self.assertEqual(payload["state"], "STALE")

    def test_controlled_flow_keeps_its_fixture_source(self) -> None:
        trade = {**_trade(), "provider": "CONTROLLED_FIXTURE"}
        with _live(_runtime(trades=[trade], freshness_ms=100)):
            payload = live_projections.build_live_order_flow_payload("AAPL")
        self.assertEqual(payload["provider_id"], "CONTROLLED_FIXTURE")
        self.assertEqual(payload["source"], "CONTROLLED_FIXTURE")
        self.assertIn("CONTROLLED FIXTURE", payload["disclaimer"])

    def test_fresh_feed_keeps_cvd(self) -> None:
        with _live(_runtime(trades=[_trade()], freshness_ms=5000)):
            payload = live_projections.build_live_order_flow_payload("AAPL")
        assert payload is not None
        self.assertTrue(payload["available"])
        self.assertIn("cvd", payload)


class WorkspaceOrderFlowLaneFailClosedTests(unittest.TestCase):
    def test_blocked_live_flow_lane_does_not_use_fixture(self) -> None:
        fixture = mock.Mock(return_value={"available": True, "source": "FIXTURE", "cvd_summary": {}})
        with _live(_runtime(trades=[_trade()], freshness_ms=9000)), mock.patch(_FLOW_FIXTURE, fixture):
            lane = workspace_evidence.adapt_order_flow_lane(
                mock.Mock(), "AAPL", as_of_context={}, prediction_cutoff=0
            )
        fixture.assert_not_called()
        self.assertEqual(lane["evidence_type"], "LIVE_CVD")
        self.assertEqual(lane["quality"], "STALE")
        self.assertEqual(lane["reason_codes"], ["STALE_TRADES"])

    def test_controlled_flow_lane_names_the_fixture(self) -> None:
        trade = {**_trade(), "provider": "CONTROLLED_FIXTURE"}
        with _live(_runtime(trades=[trade], freshness_ms=100)):
            lane = workspace_evidence.adapt_order_flow_lane(
                mock.Mock(), "AAPL", as_of_context={"as_of_time": "2026-11-26T20:00:00Z"}, prediction_cutoff=0
            )
        self.assertEqual(lane["evidence_type"], "CONTROLLED_CVD")
        self.assertEqual(lane["sources"], ["CONTROLLED_FIXTURE"])
        self.assertEqual(lane["reason_codes"], ["CONTROLLED_FIXTURE_TRADES"])

    def test_live_off_lane_still_uses_fixture(self) -> None:
        fixture = mock.Mock(return_value={"available": False, "reason": "WHALE_NO_ENTITLED_SOURCE"})
        with _live(None), mock.patch(_FLOW_FIXTURE, fixture):
            lane = workspace_evidence.adapt_order_flow_lane(
                mock.Mock(), "AAPL", as_of_context={}, prediction_cutoff=0
            )
        fixture.assert_called_once()
        self.assertEqual(lane["evidence_type"], "FIXTURE_CVD")


if __name__ == "__main__":
    unittest.main()
