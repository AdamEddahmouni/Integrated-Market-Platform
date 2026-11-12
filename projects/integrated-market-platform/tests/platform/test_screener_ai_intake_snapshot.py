"""The AI intake must own a vendor snapshot even when it is handed a Screener reader.

2026-11-12: `ScreenerAiService` built its snapshot source only when no reader was passed, and the
production service always passes one. `_market()` therefore returned None for every request, so an
equity candidate's quote came only from the Screener's visible-row quote window: selected names with
no window quote (EGHT, DRIO) had no current evidence at all and every finalist aged out as
EVIDENCE_STALE_AT_COMPARISON_CUTOFF.
"""

import unittest
from unittest.mock import patch

from market_platform_foundation.ui_api import screener_ai


class _Snapshot:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.built = []

    def current(self, rows, *, catalog_as_of, force=False):
        self.built.append((rows, catalog_as_of, force))
        return None, "NO_TRANSPORT"


class _Reader:
    def read(self, **kwargs):
        return {"rows": [], "result_count": 0}


class IntakeSnapshotTests(unittest.TestCase):
    def test_a_service_with_a_reader_still_owns_a_snapshot_source(self):
        with patch("market_platform_foundation.market_data.live_runtime.get_live_runtime", return_value=object()), \
                patch("market_platform_foundation.ui_api.screener_snapshot.EtfSnapshotSource", _Snapshot):
            service = screener_ai.ScreenerAiService(reader=_Reader())
        self.assertIsInstance(service._market_snapshots, _Snapshot)
        self.assertEqual(service._market_snapshots.kwargs.get("prefix"), "ai-intake")

    def test_without_a_live_runtime_the_intake_keeps_the_rows_own_evidence(self):
        with patch("market_platform_foundation.market_data.live_runtime.get_live_runtime", return_value=None):
            service = screener_ai.ScreenerAiService(reader=_Reader())
        self.assertIsNone(service._market_snapshots)
        self.assertEqual(service._market("US_EQUITIES", [], acquire=True), (None, None))


PAGE = "2026-11-12T17:00:00Z"


def page_row():
    field = lambda value: {"value": value, "state": "SNAPSHOT", "source": "FINVIZ_ELITE", "as_of": PAGE}
    return {"instrument": {"instrument_id": "EGHT", "universe": "US_EQUITIES"}, "company": "8X8 Inc",
            "fields": {"price": field(2.31), "change_pct": field(0.22), "rsi_14": field(59.3)}}


def candidates(market_reason):
    service = screener_ai.ScreenerAiService(reader=_Reader(), market_snapshots=_Snapshot())
    page = {"screener_as_of": PAGE, "market_session": "REGULAR", "rows": [page_row()]}
    return service._candidates("US_EQUITIES", page, [page_row()], market=None, now="2026-11-12T17:00:30Z",
                               include_flow=False, market_reason=market_reason)[0][0]


def _page_quote_of(candidate):
    return next((e for e in candidate["current_market_evidence"]
                 if e["capability"] == "QUOTE" and e.get("basis") == "SCREENER_PAGE_AS_OF"), None)


class FinvizFallbackTests(unittest.TestCase):
    def test_a_dead_quote_source_falls_back_to_the_page_quote(self):
        candidate = candidates("OPEND_UNAVAILABLE")
        quote = _page_quote_of(candidate)
        self.assertIsNotNone(quote, candidate["current_market_evidence"])
        self.assertEqual(quote["facts"]["price"], 2.31)
        self.assertEqual(quote["source"], "FINVIZ_ELITE")
        self.assertEqual(quote["freshness_status"], "CURRENT")
        self.assertEqual(quote["policy"], "SNAPSHOT_REFRESH_V1")
        self.assertTrue(candidate["sufficient"])

    def test_without_a_provider_failure_there_is_no_page_quote(self):
        candidate = candidates(None)
        self.assertIsNone(_page_quote_of(candidate))
        self.assertFalse(candidate["sufficient"])

    def test_a_page_older_than_the_policy_is_not_a_fallback_quote(self):
        service = screener_ai.ScreenerAiService(reader=_Reader(), market_snapshots=_Snapshot())
        row = page_row()
        page = {"screener_as_of": PAGE, "market_session": "REGULAR", "rows": [row]}
        late = "2026-11-12T17:01:30Z"
        candidate = service._candidates("US_EQUITIES", page, [row], market=None, now=late,
                                        include_flow=False, market_reason="OPEND_UNAVAILABLE")[0][0]
        self.assertIsNone(_page_quote_of(candidate))
        self.assertFalse(candidate["sufficient"])


if __name__ == "__main__":
    unittest.main()
