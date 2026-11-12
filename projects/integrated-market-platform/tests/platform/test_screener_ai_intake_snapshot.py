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


if __name__ == "__main__":
    unittest.main()
