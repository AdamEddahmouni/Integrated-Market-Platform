"""One unquoted code must not discard the whole universe snapshot.

2026-11-12 (09:30 ET): the equity AI coverage run ended EVIDENCE_PROVIDER_UNAVAILABLE with
eligible=0 because the vendor refused a 400-code batch over a single OTC listing. The build
returned no snapshot at all, so no stock could be evaluated. A refused code now costs only its
own row: the batch is retried once, then narrowed, and the rest of the snapshot stays usable.
"""

import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from market_platform_foundation.ui_api.screener_snapshot import (
    QUOTE_REFUSAL_TTL_SECONDS, SNAPSHOT_MIN_REFRESH_SECONDS, EtfSnapshotSource,
)

CODES = ["US.AAA", "US.BBB", "US.CCC"]


def vendor_row(code):
    now = datetime.now(ZoneInfo("America/New_York"))
    return {"code": code, "last_price": 10.5, "prev_close_price": 10.0, "volume": 1_000,
            "turnover": 10_450, "bid_price": 10.49, "ask_price": 10.51, "update_time": now.strftime("%Y-%m-%d %H:%M:%S")}


class Transport:
    """Vendor double: an unquoted code refuses the whole batch without naming it."""

    def __init__(self, *, bad=(), transient=0, named=()):
        self.bad, self.transient, self.named = set(bad), transient, set(named)
        self.calls = 0

    def fetch_market_snapshot(self, codes):
        self.calls += 1
        if self.transient:
            self.transient -= 1
            return {"reason_code": "MOOMOO_PROTOCOL_ERROR", "rows": None}
        if any(code in self.bad for code in codes):
            return {"reason_code": "MOOMOO_PROTOCOL_ERROR", "rows": None}
        if any(code in self.named for code in codes):
            return {"reason_code": "MOOMOO_QUOTE_NOT_ENTITLED", "rows": None,
                    "refused_codes": [code for code in codes if code in self.named]}
        return {"reason_code": None, "rows": [vendor_row(code) for code in codes]}


def rows(codes=CODES):
    return [{"instrument": {"instrument_id": code.split(".")[1]}, "provider_symbol": code} for code in codes]


def build(transport, *, require_complete=False):
    source = EtfSnapshotSource(transport_getter=lambda: transport, prefix="test", require_complete=require_complete)
    return source.current(rows(), catalog_as_of="test", force=True)


class SnapshotIsolationTests(unittest.TestCase):
    def test_one_unquoted_code_keeps_every_other_row_priced(self):
        transport = Transport(bad={"US.BBB"})
        snapshot, reason = build(transport)
        self.assertIsNone(reason)
        self.assertIsNotNone(snapshot)
        self.assertEqual(snapshot.priced, 2)
        self.assertEqual(set(snapshot.values), {"AAA", "CCC"})
        self.assertNotIn("BBB", snapshot.values)
        self.assertEqual(snapshot.refused, frozenset())

    def test_a_transient_refusal_is_retried_once(self):
        transport = Transport(transient=1)
        snapshot, reason = build(transport)
        self.assertIsNone(reason)
        self.assertEqual(snapshot.priced, 3)
        self.assertEqual(transport.calls, 2)

    def test_a_named_refusal_is_recorded_then_rechecked_after_the_refusal_window(self):
        transport = Transport(named={"US.CCC"})
        tick = [0]
        source = EtfSnapshotSource(transport_getter=lambda: transport, clock=lambda: tick[0], require_complete=False)
        snapshot, _ = source.current(rows(), catalog_as_of="test", force=True)
        self.assertEqual(snapshot.refused, frozenset({"CCC"}))
        self.assertEqual(set(snapshot.values), {"AAA", "BBB"})
        self.assertEqual(snapshot.values["AAA"]["turnover"], 10_450)
        transport.named.clear()
        tick[0] = QUOTE_REFUSAL_TTL_SECONDS - 1
        snapshot, _ = source.current(rows(), catalog_as_of="test", force=True)
        self.assertEqual(snapshot.refused, frozenset({"CCC"}))
        tick[0] = QUOTE_REFUSAL_TTL_SECONDS + SNAPSHOT_MIN_REFRESH_SECONDS
        snapshot, _ = source.current(rows(), catalog_as_of="test", force=True)
        self.assertEqual(snapshot.refused, frozenset())
        self.assertEqual(set(snapshot.values), {"AAA", "BBB", "CCC"})

    def test_every_named_refusal_remains_attributable_to_the_instrument(self):
        snapshot, reason = build(Transport(named=set(CODES)))
        self.assertIsNone(reason)
        self.assertEqual(snapshot.refused, frozenset({"AAA", "BBB", "CCC"}))

    def test_a_complete_snapshot_is_still_all_or_nothing(self):
        # The ETF contract is unchanged: a refused batch yields no snapshot at all, never a partial one.
        snapshot, reason = build(Transport(bad={"US.BBB"}), require_complete=True)
        self.assertIsNone(snapshot)
        self.assertEqual(reason, "MOOMOO_PROTOCOL_ERROR")

    def test_a_provider_outage_is_reported_instead_of_the_call_budget(self):
        # Narrowing a batch cannot help when the provider itself is unavailable: the outage is the answer,
        # and one call proves it rather than fifty spent bisecting.
        transport = Transport()
        transport.fetch_market_snapshot = lambda codes: {"reason_code": "OPEND_UNAVAILABLE", "rows": None}
        snapshot, reason = build(transport)
        self.assertIsNone(snapshot)
        self.assertEqual(reason, "OPEND_UNAVAILABLE")

    def test_a_total_provider_failure_still_produces_no_snapshot(self):
        transport = Transport(bad=set(CODES))
        snapshot, reason = build(transport)
        self.assertIsNone(snapshot)
        self.assertEqual(reason, "MOOMOO_PROTOCOL_ERROR")
        self.assertLessEqual(transport.calls, 50)


if __name__ == "__main__":
    unittest.main()
