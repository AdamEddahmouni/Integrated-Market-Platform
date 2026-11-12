"""The evidence an equity decision is gated on at its own cutoff.

2026-11-12: LKFN and SVV were adopted and then decided as REVALIDATION_REQUIRED with MISSING_PROPOSAL,
because every item in the stored snapshot was STALE or AGE_EXCEEDS_POLICY by the time the decision ran.
The candidate run is adopted on a snapshot; the decision needs a quote of its own.
"""
import unittest

from market_platform_foundation.ui_api.screener_action import current_quote, decision_evidence, targeted_evidence

NOW = '2026-11-12T18:59:10Z'


def quote(price=100.0, *, as_of='2026-11-12T18:56:00Z', valid_until='2026-11-12T18:57:00Z'):
    return dict(capability='QUOTE', role='CURRENT_MARKET', source='FINVIZ_ELITE', as_of=as_of,
                valid_until=valid_until, decision_admissibility='ADMISSIBLE', weak_reasons=[], facts={'price': price})


def candidate(quote_item, *, symbol='LKFN', identifier='LKFN'):
    return dict(instrument=dict(instrument_id=identifier, symbol=symbol, universe='US_EQUITIES'),
                current_market_evidence=[quote_item], reference_evidence=[],
                blocked=[], weak=[], missing=[])


class Target:
    def __init__(self, rows):
        self.rows, self.requests = rows, []

    def _packet(self, body, *, refresh_news=True, include_flow=False):
        self.requests.append((body, refresh_news, include_flow))
        return body, self.rows, NOW, {}


class CurrentQuoteTests(unittest.TestCase):
    def test_a_quote_past_its_valid_until_is_not_current(self):
        self.assertFalse(current_quote(candidate(quote()), NOW))

    def test_a_quote_still_inside_its_window_is_current(self):
        self.assertTrue(current_quote(candidate(quote(valid_until='2026-11-12T19:05:00Z')), NOW))

    def test_a_blocked_quote_is_never_current(self):
        item = quote(valid_until='2026-11-12T19:05:00Z')
        item['decision_admissibility'] = 'BLOCKED'
        self.assertFalse(current_quote(candidate(item), NOW))


class TargetedEvidenceTests(unittest.TestCase):
    def test_the_read_names_one_symbol_and_never_the_universe(self):
        target = Target([candidate(quote(valid_until='2026-11-12T19:05:00Z'))])
        row = targeted_evidence(target, {'universe': 'US_EQUITIES', 'filters': [['market_cap', '>', 1]]}, candidate(quote()))
        self.assertIs(row, target.rows[0])
        body, refresh_news, include_flow = target.requests[0]
        self.assertEqual(body['search'], 'LKFN')
        self.assertEqual(body['filters'], [])
        self.assertIsNone(body['result_set'])
        self.assertEqual((refresh_news, include_flow), (False, True))

    def test_a_read_that_raises_or_returns_nothing_yields_nothing(self):
        class Broken:
            def _packet(self, *args, **kwargs):
                raise RuntimeError('feed down')
        self.assertIsNone(targeted_evidence(Broken(), {}, candidate(quote())))
        self.assertIsNone(targeted_evidence(Target([]), {}, candidate(quote())))
        self.assertIsNone(targeted_evidence(None, {}, candidate(quote())))


class DecisionEvidenceTests(unittest.TestCase):
    def test_a_stale_snapshot_gets_a_fresh_read_and_that_read_decides(self):
        fresh = candidate(quote(price=271.4, as_of=NOW, valid_until='2026-11-12T19:00:10Z'))
        target = Target([fresh])
        scored = decision_evidence(candidate(quote()), ai=target, scope={'universe': 'US_EQUITIES'},
                                   now=NOW, clock=lambda: 1794509950.0)
        self.assertEqual(scored['current_market_evidence'][0]['facts']['price'], 271.4)
        self.assertEqual(len(target.requests), 1)

    def test_a_current_snapshot_costs_no_read(self):
        target = Target([])
        stored = candidate(quote(valid_until='2026-11-12T19:05:00Z'))
        scored = decision_evidence(stored, ai=target, scope={}, now=NOW, clock=lambda: 1794509950.0)
        self.assertEqual(scored['current_market_evidence'][0]['facts']['price'], 100.0)
        self.assertEqual(target.requests, [])

    def test_a_failed_read_leaves_the_stored_snapshot_deciding(self):
        scored = decision_evidence(candidate(quote()), ai=None, scope={}, now=NOW, clock=lambda: 1794509950.0)
        self.assertEqual(scored['current_market_evidence'][0]['facts']['price'], 100.0)


if __name__ == '__main__':
    unittest.main()
