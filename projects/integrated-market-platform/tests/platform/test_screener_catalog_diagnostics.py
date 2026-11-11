"""The catalog failure keeps the vendor's words, bounded and redacted.

`MOOMOO_PROTOCOL_ERROR` alone cannot distinguish a refused request, an unsupported security
type, or a broken gateway. The vendor message is carried beside the reason code, but only
after redaction and bounding, and never in place of the normalized classification.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from market_platform_foundation.platform.security import leak_audit  # noqa: E402
from market_platform_foundation.ui_api.screener_multi import (  # noqa: E402
    DIAGNOSTIC_DETAIL_LIMIT,
    MultiUniverseScreener,
    _provider_detail,
)
from market_platform_foundation.ui_api.screener_universes import FUTURES  # noqa: E402


class ProviderDetailTests(unittest.TestCase):
    def test_a_plain_vendor_message_is_kept(self) -> None:
        self.assertEqual(_provider_detail("The ETF list is not supported"), "The ETF list is not supported")

    def test_multiline_and_oversized_messages_are_collapsed_and_bounded(self) -> None:
        detail = _provider_detail("line one\nline two\t " + "x" * 5000)
        assert detail is not None
        self.assertNotIn("\n", detail)
        self.assertNotIn("\t", detail)
        self.assertLessEqual(len(detail), DIAGNOSTIC_DETAIL_LIMIT)
        self.assertTrue(detail.startswith("line one line two"))

    def test_credential_shaped_fragments_are_redacted(self) -> None:
        for message, blocked in (
            ("login failed for token=abc123def456", "abc123def456"),
            ("Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig", "eyJhbGciOiJIUzI1NiJ9"),
            ("api_key=sk-live-0123456789abcdef", "sk-live-0123456789abcdef"),
            ("session 0123456789abcdef0123456789abcdef", "0123456789abcdef0123456789abcdef"),
        ):
            with self.subTest(message=message):
                detail = _provider_detail(message)
                assert detail is not None
                self.assertNotIn(blocked, detail)
                self.assertIn("[redacted]", detail)

    def test_non_string_and_empty_values_are_ignored(self) -> None:
        for value in (None, 0, 12.5, [("a", 1)], {"reason": "x"}, object(), "", "   \n "):
            with self.subTest(value=value):
                self.assertIsNone(_provider_detail(value))

    def test_the_redacted_detail_passes_the_response_guard(self) -> None:
        detail = _provider_detail("openD says: token=sk-live-0123456789abcdef, quota exhausted")
        leak_audit.assert_no_secrets_in_payload({"provider_health": [{
            "provider": "MOOMOO_OPEND_ETF_CATALOG", "role": "IDENTITY_SOURCE",
            "state": "UNAVAILABLE", "reason": "MOOMOO_PROTOCOL_ERROR", "detail": detail}]})


class CatalogDetailCaptureTests(unittest.TestCase):
    def screener(self, result):
        class Transport:
            def fetch_future_contracts(self, _roots):
                return dict(result)

            def fetch_etf_catalog(self):
                return dict(result)

        return MultiUniverseScreener(transport_getter=lambda: Transport(), clock=lambda: 0.0)

    def test_a_vendor_refusal_is_kept_beside_the_reason_code(self) -> None:
        screener = self.screener({"reason_code": "MOOMOO_PROTOCOL_ERROR", "rows": None,
                                  "vendor_ret_msg": "Unsupported security type FUTURE"})
        rows, _as_of, error = screener._catalog(FUTURES)
        self.assertEqual((rows, error), ([], "MOOMOO_PROTOCOL_ERROR"))
        self.assertEqual(screener._catalog_details[FUTURES], "Unsupported security type FUTURE")

    def test_a_connection_failure_has_no_vendor_detail(self) -> None:
        screener = self.screener({"reason_code": "OPEND_UNAVAILABLE", "rows": None})
        screener._catalog(FUTURES)
        self.assertIsNone(screener._catalog_details[FUTURES])

    def test_a_good_catalog_clears_a_stale_detail(self) -> None:
        screener = self.screener({"reason_code": "MOOMOO_PROTOCOL_ERROR", "rows": None, "vendor_ret_msg": "boom"})
        screener._catalog(FUTURES)
        self.assertEqual(screener._catalog_details[FUTURES], "boom")
        healthy = self.screener({"reason_code": None, "rows": []})
        healthy._catalog(FUTURES)
        self.assertIsNone(healthy._catalog_details[FUTURES])


if __name__ == "__main__":
    unittest.main()
