"""OpenD catalog translation: the vendor result becomes a reason code plus its own words.

These tests drive the real transport methods with a stubbed vendor context. They do not
dial a gateway and they never present a fake catalog as market data.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from tools.moomoo.opend_quote_transport import OpendCurrentKlineSession  # noqa: E402


class FakeFt:
    RET_OK = 0

    class Market:
        US = "US"

    class SecurityType:
        ETF = "ETF"
        FUTURE = "FUTURE"


class FakeCtx:
    def __init__(self, result=None, error=None):
        self.result, self.error = result, error

    def get_stock_basicinfo(self, _market, _security_type, _codes=None):
        if self.error is not None:
            raise self.error
        return self.result


def transport(ctx):
    session = OpendCurrentKlineSession(host="127.0.0.1", port=1, sdk=FakeFt(), reachable=lambda: True)
    session._context = lambda: (ctx, FakeFt())
    return session


ETF_ROW = {"code": "US.SPY", "name": "SPDR S&P 500", "stock_type": "ETF", "delisting": False,
           "exchange_type": "US_NYSE"}
FUTURE_ROW = {"code": "US.ESmain", "name": "E-mini S&P 500", "stock_type": "FUTURE", "last_trade_time": "2026-12-18"}


class EtfCatalogTests(unittest.TestCase):
    def test_a_valid_catalog_is_admitted(self):
        result = transport(FakeCtx(result=(FakeFt.RET_OK, [ETF_ROW]))).fetch_etf_catalog()
        self.assertIsNone(result["reason_code"])
        self.assertEqual(result["rows"], [ETF_ROW])

    def test_an_empty_catalog_is_valid_and_not_an_error(self):
        result = transport(FakeCtx(result=(FakeFt.RET_OK, []))).fetch_etf_catalog()
        self.assertIsNone(result["reason_code"])
        self.assertEqual(result["rows"], [])

    def test_an_entitlement_refusal_keeps_its_own_reason_and_message(self):
        result = transport(FakeCtx(result=(1, "No permission to access this quote"))).fetch_etf_catalog()
        self.assertEqual(result["reason_code"], "MOOMOO_QUOTE_NOT_ENTITLED")
        self.assertIn("permission", str(result["vendor_ret_msg"]))

    def test_an_unsupported_request_stays_a_protocol_error_with_its_message(self):
        result = transport(FakeCtx(result=(2, "unsupported security type"))).fetch_etf_catalog()
        self.assertEqual(result["reason_code"], "MOOMOO_PROTOCOL_ERROR")
        self.assertEqual(result["vendor_ret_msg"], "unsupported security type")

    def test_a_vendor_exception_is_classified_and_named(self):
        result = transport(FakeCtx(error=RuntimeError("socket closed"))).fetch_etf_catalog()
        self.assertEqual(result["reason_code"], "MOOMOO_PROTOCOL_ERROR")
        self.assertIn("RuntimeError", str(result["vendor_ret_msg"]))

    def test_a_non_string_payload_yields_no_message(self):
        result = transport(FakeCtx(result=(2, [("code", "US.SPY")]))).fetch_etf_catalog()
        self.assertEqual(result["reason_code"], "MOOMOO_PROTOCOL_ERROR")
        self.assertIsNone(result["vendor_ret_msg"])

    def test_a_gateway_problem_keeps_its_connection_reason(self):
        session = OpendCurrentKlineSession(host="127.0.0.1", port=1, sdk=FakeFt(), reachable=lambda: True)
        session._context = lambda: "OPEND_UNAVAILABLE"
        result = session.fetch_etf_catalog()
        self.assertEqual(result["reason_code"], "OPEND_UNAVAILABLE")
        self.assertIsNone(result.get("vendor_ret_msg"))


class FuturesCatalogTests(unittest.TestCase):
    def test_a_valid_contract_catalog_is_admitted(self):
        result = transport(FakeCtx(result=(FakeFt.RET_OK, [FUTURE_ROW]))).fetch_future_contracts([])
        self.assertIsNone(result["reason_code"])
        self.assertEqual(result["rows"], [FUTURE_ROW])

    def test_an_empty_contract_list_is_valid(self):
        result = transport(FakeCtx(result=(FakeFt.RET_OK, []))).fetch_future_contracts([])
        self.assertIsNone(result["reason_code"])
        self.assertEqual(result["rows"], [])

    def test_a_protocol_refusal_keeps_the_vendor_words(self):
        result = transport(FakeCtx(result=(3, "future list not ready"))).fetch_future_contracts([])
        self.assertEqual(result["reason_code"], "MOOMOO_PROTOCOL_ERROR")
        self.assertEqual(result["vendor_ret_msg"], "future list not ready")

    def test_the_codes_argument_is_forwarded_unchanged(self):
        seen = []

        class Recording(FakeCtx):
            def get_stock_basicinfo(self, market, security_type, codes=None):
                seen.append((market, security_type, codes))
                return FakeFt.RET_OK, []

        transport(Recording()).fetch_future_contracts(["US.ESmain"])
        self.assertEqual(seen, [("US", "FUTURE", ["US.ESmain"])])


if __name__ == "__main__":
    unittest.main()
