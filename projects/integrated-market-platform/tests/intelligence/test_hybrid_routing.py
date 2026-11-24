"""Hybrid AI routing: policy keys, stage gate, cache pricing and settlement, lane budgets, and the routed run.

Every model is a fixture and every HTTP call a fake transport: no network, no key, no spend."""

from __future__ import annotations

import json
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from market_platform_foundation.intelligence.inference.action_decision import (  # noqa: E402
    build_conditions, output_schema as action_schema, parse_proposal,
)
from market_platform_foundation.intelligence.inference.anthropic_models import build_request  # noqa: E402
from market_platform_foundation.intelligence.inference.anthropic_synthesis import (  # noqa: E402
    TOOL_NAME, AnthropicSynthesisProvider, BudgetedProvider, DailyBudget, usage_counts,
)
from market_platform_foundation.intelligence.inference.candidate_reduction import (  # noqa: E402
    CandidateReducer, ScreenerEvidencePacket, build_candidate,
)
from market_platform_foundation.intelligence.inference.config import IntelligenceInferenceConfig  # noqa: E402
from market_platform_foundation.intelligence.inference.contracts import IntelligenceTaskType  # noqa: E402
from market_platform_foundation.intelligence.inference.coverage_plan import paid_budget_requirement  # noqa: E402
from market_platform_foundation.intelligence.inference.hybrid_routing import (  # noqa: E402
    METHOD_ID, Engine, HybridRouter, fallback_quantity, order_flow_agreement, setup_labels,
)
from market_platform_foundation.intelligence.inference.paid_prices import cost_micro  # noqa: E402
from market_platform_foundation.intelligence.inference.paid_spend import (  # noqa: E402
    EXIT, EXIT_RESERVE_HELD, DollarLedger, LaneLedger, caps_micro, paid_purpose,
)
from market_platform_foundation.intelligence.inference.paper_automation import (  # noqa: E402
    optional_fields, spending_gate, stage_engine,
)
from market_platform_foundation.intelligence.inference.prompts import PromptRegistry  # noqa: E402
from market_platform_foundation.intelligence.inference.provider import ProviderInferenceResponse  # noqa: E402
from tests.intelligence.test_ai_screener import NOW, observation, output  # noqa: E402
from tests.intelligence.test_anthropic_synthesis_budget import Clock  # noqa: E402
from tests.intelligence.test_paper_automation_policy import body, policy  # noqa: E402

DAY = date(2026, 10, 2)
EPOCH = 1_790_953_200.0  # 2026-10-02T15:00:00Z, the screener fixtures' NOW
END = '2026-10-02T15:01:00Z'
ROUTING = dict(ranking_engine='local', decision_engine='claude-sonnet-5-5', review_engine='claude-opus-5-5',
               max_paid_finalists=5, paid_triggers=['SETUP_LABEL', 'ENTER', 'EXIT_MATERIAL_CHANGE', 'OVERNIGHT_CARRY',
                                                    'DAILY_REVIEW'])
PAID_AI = dict(allow_paid_inference=True, max_paid_requests_per_day=50, max_paid_tokens_per_day=500_000)
CAPS = {"IMP_PAID_AI_DAILY_USD": "2", "IMP_PAID_AI_MONTHLY_USD": "40"}


def routed(**ai):
    return policy(ai={**PAID_AI, **ROUTING, **ai})


def candidate(*, flow=(('ORDER_FLOW', 'net_signed_volume', 500),), labels=('BREAKOUT_RETEST',), symbol='A'):
    lanes = [(lane, observation(), {fact: value}, []) for lane, fact, value in flow]
    c = build_candidate({'instrument_id': f'EQ:{symbol}', 'symbol': symbol}, [
        ('QUOTE', observation(), {'price': 123}, []),
        ('TECHNICALS', observation('bars'), {'completed_count': 10, 'change_pct': 1.5}, []), *lanes], now=NOW)
    if labels:
        c['setup_labels'] = list(labels)
    return c


def context(position='FLAT'):
    return dict(position=dict(state=position, quantity=0 if position == 'FLAT' else 10, snapshot_at=NOW, pending=False),
                candidate_valid_until=END, opportunity=None, ai_direct=True, authority=True, allow_short=False)


def proposal(c, state='ENTER', direction='LONG'):
    refs = [e['evidence_id'] for e in c['current_market_evidence']]
    return dict(schema_version='action-proposal/1.0.0', proposal_state=state, direction=direction,
                rationale='Observed positive signed flow supports this assessment.', supporting_refs=refs,
                conflicting_refs=[], weak_refs=[], missing_capabilities=[e['capability'] for e in c['missing']],
                uncertainties=[], entry_conditions=['CURRENT_QUOTE', 'DIRECTION_SUPPORTED'],
                hold_conditions=['THESIS_CONTINUES'], exit_conditions=['THESIS_REVERSED', 'DECISION_EXPIRED'])


class LocalRanker:
    """The local ranking model: ranks every candidate it is given, in order."""
    provider_id, model_id, runtime = 'inference.local.fixture', 'local.fixture.v1', 'FIXTURE'

    def __init__(self):
        self.calls = 0

    def infer(self, packet, *, rendered_prompt, config):
        self.calls += 1
        picks = [dict(output(c)['candidates'][0], rank=i + 1) for i, c in enumerate(packet.candidates)]
        return ProviderInferenceResponse(json.dumps(dict(output(packet.candidates[0]), candidates=picks)),
                                         self.provider_id, self.model_id, tokens_input=100, tokens_output=50,
                                         latency_ms=1, simulated=True)


class FakeMessages:
    """Messages API stand-in answering with a scripted action proposal and a scripted usage block."""

    def __init__(self, answer, usage=None):
        self.answer, self.usage, self.requests = answer, usage or {"input_tokens": 900, "output_tokens": 300}, []

    def __call__(self, url, body, headers, timeout):
        request = json.loads(body.decode("utf-8"))
        self.requests.append(request)
        return 200, json.dumps({"id": "msg_1", "stop_reason": "tool_use",
                                "content": [{"type": "tool_use", "id": "t1", "name": TOOL_NAME, "input": self.answer}],
                                "usage": self.usage}).encode()


def model_engine(name, transport, ledger, budget, *, state='AVAILABLE'):
    """A paid engine running the action prompt through the real budgeted provider and the real proposal parser."""
    provider = BudgetedProvider(AnthropicSynthesisProvider(api_key="test-key", model=name, poster=transport),
                                budget, ledger)
    config = IntelligenceInferenceConfig(prompt_id='screener.action_decision.v6', max_tokens=2000,
                                         default_task_type=IntelligenceTaskType.SCREENER_ACTION_DECISION)

    def propose(c, ctx, now):
        conditions = build_conditions(c, ctx, now)
        schema = action_schema(c, conditions)
        packet = ScreenerEvidencePacket(IntelligenceTaskType.SCREENER_ACTION_DECISION, 'AD-test', 'digest', now, ctx,
                                        [c], schema)
        # Rendered as the action service renders it: the registered template, placeholders filled.
        rendered = PromptRegistry().get_by_id(config.prompt_id).template.replace(
            '{{evidence_json}}', json.dumps(dict(candidate=c, context=ctx), sort_keys=True)).replace(
            '{{output_schema}}', json.dumps(schema, separators=(',', ':')))
        response = provider.infer(packet, rendered_prompt=rendered, config=config)
        if response.error_code:
            return None, response.error_message or response.error_code.value, response
        parsed, error = parse_proposal(response.raw_text, c, conditions)
        return parsed, error, response

    def engine_state():
        return dict(state=state, runtime='PAID_API', model=name, reason=None,
                    budget=dict(budget.status(), requests=0, tokens=0))

    return Engine(name, engine_state, propose, worst_case_tokens=30_000)


def local_engine(answer_state='ENTER'):
    calls = []

    def propose(c, ctx, now):
        calls.append(c['instrument']['instrument_id'])
        return proposal(c, answer_state), None, None

    engine = Engine('local', lambda: dict(state='AVAILABLE', runtime='LOCAL_MODEL', budget=None), propose)
    engine.calls = calls
    return engine


class PolicyRoutingTests(unittest.TestCase):
    def test_routing_keys_are_optional_supplied_together_and_stamp_the_method(self):
        plain = policy(ai=PAID_AI)
        self.assertNotIn('routing_method', plain['ai'])
        self.assertEqual(policy(ai=PAID_AI)['policy_id'], plain['policy_id'])  # absent keys change no identity
        hybrid = routed()
        self.assertEqual(hybrid['ai']['routing_method'], METHOD_ID)
        self.assertNotEqual(hybrid['policy_id'], plain['policy_id'])
        self.assertIn('ai.paid_triggers', optional_fields())
        with self.assertRaisesRegex(ValueError, 'AUTOMATION_POLICY_INCOMPLETE:ai.review_engine'):
            policy(ai=dict(PAID_AI, **{k: v for k, v in ROUTING.items() if k != 'review_engine'}))

    def test_routing_values_are_validated(self):
        for field, value in (('ranking_engine', 'claude-haiku-5-5'), ('decision_engine', 'claude-opus-5-5'),
                             ('review_engine', 'claude-sonnet-5-5'), ('paid_triggers', ['ENTER', 'ENTER']),
                             ('paid_triggers', ['YOLO']), ('max_paid_finalists', True)):
            with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, f'ai.{field}'):
                routed(**{field: value})
        with self.assertRaisesRegex(ValueError, 'OUT_OF_RANGE:ai.max_paid_finalists'):
            routed(max_paid_finalists=6)
        with self.assertRaisesRegex(ValueError, 'AUTOMATION_PAID_SPENDING_NOT_AUTHORIZED'):
            policy(ai=dict(ROUTING))  # paid engines, paid inference not allowed
        with self.assertRaisesRegex(ValueError, 'AUTOMATION_ROUTING_LOCAL_INFERENCE_REQUIRED'):
            routed(allow_local_inference=False)
        local_only = policy(ai=dict(ROUTING, decision_engine='local', review_engine='local', max_paid_finalists=0,
                                    paid_triggers=[]))
        self.assertEqual(stage_engine(local_only, 'DECISION'), 'local')
        self.assertEqual(stage_engine(local_only, 'BRIEF'), 'local')

    def test_staged_experimental_method_stays_refused(self):
        with self.assertRaisesRegex(ValueError, 'EXPERIMENTAL_METHOD_UNAPPROVED'):
            policy(scope=dict(universe='US_EQUITIES', method='STAGED_LOCAL_FIRST_EXPERIMENTAL'), ai=dict(PAID_AI, **ROUTING))

    def test_stage_gate_checks_engine_and_trigger(self):
        hybrid = routed(paid_triggers=['SETUP_LABEL', 'ENTER'])
        local = dict(state='AVAILABLE', runtime='LOCAL_MODEL', budget=None)
        sonnet = dict(state='AVAILABLE', runtime='PAID_API', model='claude-sonnet-5-5',
                      budget=dict(requests=0, tokens=0, max_requests=30, max_tokens=200_000))
        self.assertTrue(spending_gate(hybrid, local, 'RANK')['allowed'])
        self.assertEqual(spending_gate(hybrid, sonnet, 'RANK')['reason'], 'HYBRID_STAGE_ENGINE_MISMATCH')
        self.assertEqual(spending_gate(hybrid, local, 'DECISION', 'ENTER')['reason'], 'HYBRID_STAGE_ENGINE_MISMATCH')
        self.assertTrue(spending_gate(hybrid, sonnet, 'DECISION', 'ENTER')['allowed'])
        self.assertEqual(spending_gate(hybrid, sonnet, 'DECISION', 'EXIT_MATERIAL_CHANGE')['reason'],
                         'HYBRID_PAID_TRIGGER_NOT_AUTHORIZED')
        self.assertEqual(spending_gate(hybrid, dict(sonnet, model='claude-opus-5-5'), 'DECISION', 'ENTER')['reason'],
                         'HYBRID_STAGE_ENGINE_MISMATCH')
        self.assertEqual(spending_gate(policy(), local, 'RANK')['reason'], 'HYBRID_ROUTING_NOT_CONFIGURED')
        self.assertTrue(spending_gate(policy(), local)['allowed'])  # no stage: unchanged behaviour


class CachePricingTests(unittest.TestCase):
    def test_cached_tokens_are_priced_at_their_own_rates(self):
        # Sonnet: 200 uncached x $2 + 800 read x $0.10 + 100 out x $10, per million -> micro-dollars.
        self.assertEqual(cost_micro("claude-sonnet-5-5", 1_000, 100, DAY, cache_read_tokens=800), 400 + 80 + 1_000)
        self.assertEqual(cost_micro("claude-sonnet-5-5", 1_000, 0, DAY, cache_write_tokens=1_000), 2_500)
        self.assertEqual(cost_micro("claude-opus-5-5", 1_000, 0, DAY, cache_write_tokens=500, cache_read_tokens=500),
                         2_500 + 100)
        self.assertEqual(cost_micro("claude-haiku-5-5", 1_000, 100, DAY), 150)  # unchanged without cache tokens
        self.assertEqual(cost_micro("claude-haiku-5-5", 1_000, 0, DAY, cache_write_tokens=1_000), 125)
        # The long tier is chosen on the whole prompt, cached tokens included.
        self.assertEqual(cost_micro("claude-haiku-5-5", 150_000, 0, DAY, cache_read_tokens=100_000), 25_000 + 5_000)
        self.assertIsNone(cost_micro("claude-haiku-4-5-20251001", 1_000, 0, DAY, cache_read_tokens=1))  # unpriced cache
        self.assertIsNone(cost_micro("claude-sonnet-5-5", 100, 0, DAY, cache_read_tokens=101))

    def test_usage_counts_add_the_cached_parts(self):
        whole, out, cache = usage_counts({"input_tokens": 50, "output_tokens": 7, "cache_creation_input_tokens": 30,
                                          "cache_read_input_tokens": 900})
        self.assertEqual((whole, out, cache["cache_read_input_tokens"]), (980, 7, 900))
        self.assertEqual(usage_counts({"input_tokens": 50, "output_tokens": 7})[0], 50)
        self.assertIsNone(usage_counts({"input_tokens": 50, "output_tokens": 7, "cache_read_input_tokens": "x"})[0])

    def test_ledger_reserves_at_the_write_rate_and_settles_at_cached_prices(self):
        ledger = DollarLedger(None, daily_micro=1_000_000, monthly_micro=5_000_000, clock=Clock(EPOCH))
        plain, _ = ledger.reserve("claude-sonnet-5-5", 1_000, 100)
        written, _ = ledger.reserve("claude-sonnet-5-5", 1_000, 100, cache_write=True)
        self.assertEqual((plain, written), (3_000, 3_500))
        ledger.release(plain)
        ledger.settle(written, "claude-sonnet-5-5", 1_000, 100, cache_read_tokens=800)
        self.assertEqual(ledger.status()["spent_today_usd"], 0.00148)
        self.assertEqual(ledger.status()["reserved_usd"], 0)

    def test_request_caches_only_a_prefix_sent_before_and_settles_the_split(self):
        c = candidate()
        transport = FakeMessages(proposal(c), usage={"input_tokens": 100, "output_tokens": 300,
                                                     "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0})
        clock = Clock(EPOCH)
        ledger = DollarLedger(None, daily_micro=2_000_000, monthly_micro=40_000_000, clock=clock)
        engine = model_engine('claude-sonnet-5-5', transport, ledger, DailyBudget(None, clock=clock))
        engine.propose(c, context(), NOW)
        self.assertIsInstance(transport.requests[0]["system"], str)  # first sight: no write premium
        transport.usage = {"input_tokens": 100, "output_tokens": 300, "cache_creation_input_tokens": 2_000,
                           "cache_read_input_tokens": 0}
        _, _, response = engine.propose(c, context(), NOW)
        second = transport.requests[1]
        self.assertEqual(second["system"][0]["cache_control"], {"type": "ephemeral"})
        self.assertEqual(second["messages"][0]["content"][0]["cache_control"], {"type": "ephemeral"})
        self.assertEqual("".join(b["text"] for b in second["messages"][0]["content"]),
                         transport.requests[0]["messages"][0]["content"])  # the prompt text is unchanged
        self.assertEqual(response.tokens_input, 2_100)
        self.assertEqual(response.diagnostics["cache_usage"]["cache_creation_input_tokens"], 2_000)
        # 100 x $2 + 2000 x $2.50 + 300 x $10 (second) and 100 x $2 + 300 x $10 (first), in micro-dollars.
        self.assertEqual(ledger.status()["spent_today_usd"], round((200 + 5_000 + 3_000 + 200 + 3_000) / 1e6, 6))

    def test_build_request_without_a_prefix_is_unchanged(self):
        args = dict(task_type=IntelligenceTaskType.SCREENER_ACTION_DECISION, input_schema={"type": "object"},
                    rendered_prompt="Fixed part. {{x}}", max_tokens=100)
        self.assertIsInstance(build_request("claude-sonnet-5-5", **args)["system"], str)
        cached = build_request("claude-sonnet-5-5", cache_prefix="Fixed part. ", **args)
        self.assertEqual([b["text"] for b in cached["messages"][0]["content"]], ["Fixed part. ", "{{x}}"])


class LaneBudgetTests(unittest.TestCase):
    def lanes(self):
        daily, monthly = caps_micro(CAPS.get)
        shared = DollarLedger(None, daily_micro=daily, monthly_micro=monthly, clock=Clock(EPOCH))
        return shared, LaneLedger(shared, 'REALISTIC', None), LaneLedger(shared, 'CONTINUOUS', None)

    def test_two_dollars_split_and_exit_reserve(self):
        shared, a, b = self.lanes()
        self.assertEqual((a.daily_micro, b.daily_micro), (1_400_000, 600_000))
        self.assertEqual((a.status()["lane"]["exit_reserve_usd"], b.status()["lane"]["exit_reserve_usd"]), (0.28, 0.12))
        # Sonnet output at $10/M: 100,000 tokens is $1.00, inside A's $1.12 entry room; another $0.20 is not.
        first, reason = a.reserve("claude-sonnet-5-5", 0, 100_000)
        self.assertIsNone(reason)
        self.assertEqual(a.reserve("claude-sonnet-5-5", 0, 20_000)[1], EXIT_RESERVE_HELD)
        with paid_purpose(EXIT):
            exit_hold, reason = a.reserve("claude-sonnet-5-5", 0, 20_000)
        self.assertIsNone(reason)
        self.assertEqual(shared.status()["reserved_usd"], 1.2)
        a.release(first)
        a.release(exit_hold)
        self.assertEqual(shared.status()["reserved_usd"], 0)

    def test_lane_refusal_releases_nothing_twice_and_shared_cap_binds(self):
        shared, a, b = self.lanes()
        with paid_purpose(EXIT):
            self.assertIsNone(a.reserve("claude-sonnet-5-5", 0, 140_000)[1])  # A's whole $1.40
            self.assertIsNone(b.reserve("claude-sonnet-5-5", 0, 60_000)[1])   # B's whole $0.60
            self.assertIsNotNone(b.reserve("claude-sonnet-5-5", 0, 1)[1])
        self.assertEqual(shared.status()["reserved_usd"], 2.0)

    def test_paid_hold_covers_paid_calls_only(self):
        need = paid_budget_requirement([12_000, 12_000, 30_000])
        self.assertEqual((need['requests'], need['tokens'], need['reduction_calls']), (3, 54_000, 0))


class RoutedRunTests(unittest.TestCase):
    def router(self, transports, *, caps=(2_000_000, 40_000_000), **ai):
        clock = Clock(EPOCH)
        ledger = DollarLedger(None, daily_micro=caps[0], monthly_micro=caps[1], clock=clock)
        budget = DailyBudget(None, clock=clock)
        engines = {'local': local_engine()}
        for name, transport in transports.items():
            engines[name] = model_engine(name, transport, ledger, budget)
        router = HybridRouter(routed(**ai), CandidateReducer(provider=LocalRanker(), clock=lambda: EPOCH), engines,
                              budget=budget, clock=lambda: EPOCH)
        return router, engines, ledger, budget

    def test_local_rank_then_paid_brief_then_paid_decision_end_to_end(self):
        labelled, plain = candidate(symbol='A'), candidate(symbol='B', labels=())
        haiku, sonnet = FakeMessages(proposal(labelled)), FakeMessages(proposal(labelled))
        router, engines, ledger, budget = self.router({'claude-haiku-5-5': haiku, 'claude-sonnet-5-5': sonnet})
        sonnet.answer = proposal(labelled)
        result = router.evaluate({}, [labelled, plain], {'EQ:A': context(), 'EQ:B': context()}, NOW)
        self.assertEqual(result['state'], 'CURRENT')
        self.assertEqual(result['calls'][0]['stage'], 'RANK')
        self.assertEqual((result['calls'][0]['engine'], result['calls'][0]['cost_usd']), ('local', 0.0))
        first, second = result['decisions']
        # The labelled finalist: Haiku proposed, the server gate passed, Sonnet confirmed.
        self.assertEqual((first['instrument_id'], first['proposer'], first['decider'], first['trigger']),
                         ('EQ:A', 'claude-haiku-5-5', 'claude-sonnet-5-5', 'ENTER'))
        self.assertEqual(first['decision']['action_state'], 'ENTER')
        self.assertNotIn('fallback', first['decision'])
        self.assertEqual([c['model'] for c in first['calls']], ['claude-haiku-5-5', 'claude-sonnet-5-5'])
        self.assertTrue(all(c['prompt_id'] == 'screener.action_decision.v6' and c['cost_usd'] > 0
                            for c in first['calls']))
        # The unlabelled finalist got no brief: local proposed, Sonnet confirmed the ENTER.
        self.assertEqual((second['proposer'], second['decider']), ('local', 'claude-sonnet-5-5'))
        self.assertEqual(engines['local'].calls, ['EQ:B'])
        self.assertEqual((len(haiku.requests), len(sonnet.requests)), (1, 2))
        # The run hold covered the paid calls only (1 brief + 2 confirmations) and was released.
        self.assertEqual(result['hold']['required_requests'], 3)
        self.assertEqual(result["hold"]["required_tokens"], 90_000)
        self.assertIsNone(budget.held(result['run_id']))
        spent = sum(c['cost_usd'] for d in result['decisions'] for c in d['calls'])
        self.assertAlmostEqual(ledger.status()["spent_today_usd"], spent, places=6)

    def test_over_budget_falls_back_to_strict_local(self):
        one_lane = candidate(symbol='A')
        two_lanes = candidate(symbol='B', flow=(('ORDER_FLOW', 'net_signed_volume', 500), ('CVD', 'cvd_change', 40)))
        haiku, sonnet = FakeMessages(proposal(one_lane)), FakeMessages(proposal(one_lane))
        router, engines, ledger, _ = self.router({'claude-haiku-5-5': haiku, 'claude-sonnet-5-5': sonnet},
                                                 caps=(1, 1))  # a one-micro-dollar cap: no paid call fits
        result = router.evaluate({}, [one_lane, two_lanes], {'EQ:A': context(), 'EQ:B': context()}, NOW)
        self.assertEqual((len(haiku.requests), len(sonnet.requests)), (0, 0))  # refused before sending
        by_id = {d['instrument_id']: d for d in result['decisions']}
        self.assertEqual(by_id['EQ:A']['decision']['action_state'], 'CONSIDER_ENTRY')
        self.assertIn('FALLBACK_ORDER_FLOW_AGREEMENT_REQUIRED', by_id['EQ:A']['decision']['blocker_codes'])
        strict = by_id['EQ:B']['decision']
        self.assertEqual(strict['action_state'], 'ENTER')
        self.assertEqual((strict['fallback']['size_fraction'], strict['fallback']['order_flow_lanes']),
                         ('1/2', ['ORDER_FLOW', 'CVD']))
        self.assertTrue(strict['fallback']['reason'].startswith('PAID_AI_'))
        self.assertEqual(fallback_quantity(9, strict), 4)
        self.assertEqual(ledger.status()["spent_today_usd"], 0)

    def test_correlated_trade_tape_lanes_count_once(self):
        c = candidate(flow=(('ORDER_FLOW', 'net_signed_volume', 500), ('CVD', 'cvd_change', 40),
                           ('LEVEL2', 'book_imbalance', 0.3)))
        for evidence in c['current_market_evidence']:
            if evidence['capability'] in {'ORDER_FLOW', 'CVD'}:
                evidence['facts']['correlation_group'] = 'TRADE_TAPE'
            elif evidence['capability'] == 'LEVEL2':
                evidence['facts']['correlation_group'] = 'DEPTH'
        self.assertEqual(order_flow_agreement(c, 'LONG', NOW), ['ORDER_FLOW', 'LEVEL2'])
        for evidence in c['current_market_evidence']:
            if evidence['capability'] == 'LEVEL2':
                evidence['facts']['book_imbalance'] = -0.3
        self.assertEqual(order_flow_agreement(c, 'LONG', NOW), ['ORDER_FLOW'])

    def test_fallback_requires_two_independent_flow_groups(self):
        c = candidate(flow=(('ORDER_FLOW', 'net_signed_volume', 500), ('CVD', 'cvd_change', 40)))
        for evidence in c['current_market_evidence']:
            if evidence['capability'] in {'ORDER_FLOW', 'CVD'}:
                evidence['facts']['correlation_group'] = 'TRADE_TAPE'
        down = FakeMessages(proposal(c))
        router, engines, _, _ = self.router({'claude-sonnet-5-5': down})
        engines['claude-sonnet-5-5'].state = lambda: dict(state='UNAVAILABLE', runtime='PAID_API', reason='MODEL_UNAVAILABLE',
                                                           budget=dict(requests=0, tokens=0, max_requests=30, max_tokens=200_000))
        decision = router.evaluate({}, [c], {'EQ:A': context()}, NOW)['decisions'][0]['decision']
        self.assertEqual(decision['action_state'], 'CONSIDER_ENTRY')
        self.assertEqual(decision['fallback']['order_flow_lanes'], ['ORDER_FLOW'])
        self.assertIn('FALLBACK_ORDER_FLOW_AGREEMENT_REQUIRED', decision['blocker_codes'])

    def test_api_unavailable_falls_back_and_disagreeing_lane_does_not_count(self):
        c = candidate(flow=(('ORDER_FLOW', 'net_signed_volume', 500), ('CVD', 'cvd_change', -40)))
        self.assertEqual(order_flow_agreement(c, 'LONG', NOW), ['ORDER_FLOW'])
        down = FakeMessages(proposal(c))
        router, engines, _, _ = self.router({'claude-haiku-5-5': down, 'claude-sonnet-5-5': down})
        for name in ('claude-haiku-5-5', 'claude-sonnet-5-5'):
            engines[name].state = lambda: dict(state='UNAVAILABLE', runtime='PAID_API', reason='MODEL_UNAVAILABLE',
                                               budget=dict(requests=0, tokens=0, max_requests=30, max_tokens=200_000))
        decision = router.evaluate({}, [c], {'EQ:A': context()}, NOW)['decisions'][0]
        self.assertEqual(decision['decision']['action_state'], 'CONSIDER_ENTRY')
        self.assertEqual(decision['decision']['fallback']['reason'], 'MODEL_UNAVAILABLE')
        self.assertEqual(down.requests, [])

    def test_untriggered_or_local_decision_spends_nothing(self):
        c = candidate()
        sonnet = FakeMessages(proposal(c))
        router, engines, _, _ = self.router({'claude-sonnet-5-5': sonnet}, max_paid_finalists=0,
                                            paid_triggers=['EXIT_MATERIAL_CHANGE'])
        decision = router.evaluate({}, [c], {'EQ:A': context()}, NOW)['decisions'][0]
        self.assertEqual((decision['proposer'], decision['decider']), ('local', 'local'))
        self.assertNotIn('fallback', decision['decision'])
        self.assertEqual(sonnet.requests, [])
        self.assertEqual(setup_labels(dict(situation=dict(setups=[{'label': 'X'}, 'Y', 'X']))), ['X', 'Y'])

    def test_daily_review_runs_once_per_day(self):
        router, engines, _, _ = self.router({})
        reviews = []
        engines['claude-opus-5-5'] = Engine('claude-opus-5-5', lambda: dict(
            state='AVAILABLE', runtime='PAID_API', model='claude-opus-5-5', reason=None,
            budget=dict(requests=0, tokens=0, max_requests=30, max_tokens=200_000)), propose=None,
            review=lambda session: reviews.append(session) or (dict(summary='ok'), None, None))
        self.assertEqual(router.review({'day': 1})['state'], 'CURRENT')
        self.assertEqual(router.review({'day': 1})['reason'], 'HYBRID_REVIEW_ALREADY_DONE_TODAY')
        self.assertEqual(len(reviews), 1)


if __name__ == "__main__":
    unittest.main()
