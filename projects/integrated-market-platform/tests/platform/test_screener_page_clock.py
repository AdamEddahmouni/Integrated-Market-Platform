"""Finviz technicals carry the Screener page's clock, and only that clock.

2026-11-12: every equity Action decision refused its technicals as NO_OBSERVATION_TIME, because the
Finviz export has no per-field timestamp and the projection discarded the page clock the values were
read from. The model then saw a quote and news only. The page clock now clocks those fields, still
under the snapshot policy, and a page price remains timeless so it can never stand in for a live quote.
"""

import unittest

from market_platform_foundation.ui_api.screener_freshness import project_screener_response

PAGE_CLOCK = "2026-11-12T15:00:00Z"
QUOTE_CLOCK = "2026-11-12T15:00:20Z"


def _page_field(value, source="FINVIZ_ELITE"):
    return {"value": value, "state": "SNAPSHOT", "source": source, "as_of": PAGE_CLOCK}


def _quote_field(value):
    return {"value": value, "state": "LIVE", "source": "MOOMOO_OPEND", "provider_as_of": QUOTE_CLOCK}


def payload(*, price_from_page=False):
    fields = {"change_pct": _page_field(3.3), "rsi_14": _page_field(55.1)}
    if price_from_page:
        fields.update(price=_page_field(2.315), volume=_page_field(12000))
    else:
        fields.update(price=_quote_field(2.315), volume=_quote_field(12000))
    return {"market_session": "REGULAR", "screener_as_of": PAGE_CLOCK,
            "rows": [{"instrument": {"instrument_id": "IPWR", "universe": "US_EQUITIES"},
                      "company": "Ideal Power Inc", "fields": fields}]}


def inputs(now, **kwargs):
    return project_screener_response("/screener", payload(**kwargs), now=now)["rows"][0]["decision_inputs"]


def group(items, name):
    return next(item for item in items if name in (item.get("covered_fields") or []))


class PageClockTests(unittest.TestCase):
    def test_technicals_are_clocked_by_the_page_and_current_while_it_is(self):
        technicals = group(inputs("2026-11-12T15:00:30Z"), "change_pct")
        self.assertEqual(technicals["as_of"], PAGE_CLOCK)
        self.assertEqual(technicals["basis"], "SCREENER_PAGE_AS_OF")
        self.assertEqual(technicals["freshness_status"], "CURRENT")
        self.assertIn("WITHIN_POLICY", technicals["reason_codes"])

    def test_a_page_older_than_the_snapshot_policy_is_still_stale(self):
        technicals = group(inputs("2026-11-12T15:01:05Z"), "change_pct")
        self.assertEqual(technicals["freshness_status"], "STALE")
        self.assertIn("AGE_EXCEEDS_POLICY", technicals["reason_codes"])

    def test_a_page_price_never_becomes_current_market_evidence(self):
        price = group(inputs("2026-11-12T15:00:30Z", price_from_page=True), "price")
        self.assertIsNone(price["as_of"])
        self.assertIn("NO_OBSERVATION_TIME", price["reason_codes"])
        self.assertNotEqual(price["freshness_status"], "CURRENT")


if __name__ == "__main__":
    unittest.main()
