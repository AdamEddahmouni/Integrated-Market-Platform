"""Option A Sprint 02: durable decision evidence and lifecycle semantics.

Build provenance on decisions, automation intents and controller runs (DUR-5); the generation settings each
decision was produced under (DUR-2); execution side kept apart from position effect on fills (P8). Everything runs
on the controlled harness over a temporary state directory. Nothing here is market truth.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from market_platform_foundation import build_identity
from market_platform_foundation.build_identity import (NOT_RECORDED, RECORD_PROVENANCE_SCHEMA, record_provenance,
                                                       recorded_provenance)
from market_platform_foundation.intelligence.inference.action_input import inference_configuration
from market_platform_foundation.intelligence.inference.anthropic_models import build_request
from market_platform_foundation.intelligence.inference.anthropic_synthesis import AnthropicSynthesisProvider
from market_platform_foundation.intelligence.inference.config import IntelligenceInferenceConfig
from market_platform_foundation.intelligence.inference.contracts import IntelligenceTaskType
from market_platform_foundation.intelligence.inference.local_provider import LocalChatInferenceProvider, LocalModelManifest
from market_platform_foundation.intelligence.inference.provider import ProviderInferenceResponse
from market_platform_foundation.portfolio.ledger import fill_lifecycle
from market_platform_foundation.ui_api.paper_projections import build_paper_fills_payload
from tests.intelligence.test_local_screener_capacity import Transport, packet, provider as local_provider
from tests.intelligence.test_reevaluation import FixtureProvider
from tests.trading_correctness.test_paper_automation import AutoBase
from tests.trading_correctness.test_paper_short_selling import _ledger, _Orders

REVISION = '1234567890abcdef1234567890abcdef12345678'
LOCAL_SETTINGS = {'sent': {'temperature': 0, 'max_tokens': 1900}, 'supported': ['top_p', 'top_k', 'min_p', 'seed'],
                  'unsupported': [], 'controls': {'structured_output': 'json_schema', 'enable_thinking': False},
                  'runtime': {'model_revision': 'fixture-rev', 'runtime_version': 'b11269', 'context_window': 8192,
                              'execution_profile': 'cpu-8192/1', 'server': 'STARTED_BY_THIS_PROCESS',
                              'server_flags': ['--jinja', '--reasoning', 'off', '-np', '1']}}


class PinnedProvenance:
    """Pin a known identity for the test, and give the process back its own afterwards."""

    def setUp(self):
        super().setUp()
        saved = build_identity._PINNED
        self.addCleanup(setattr, build_identity, '_PINNED', saved)
        build_identity._PINNED = None
        self.build = record_provenance(environ={'IMP_BUILD_REVISION': REVISION})


class RecordProvenanceTests(PinnedProvenance, unittest.TestCase):
    def test_the_canonical_fields_are_pinned_for_the_process(self):
        self.assertEqual(self.build, dict(schema=RECORD_PROVENANCE_SCHEMA, git_sha=REVISION, build_id='UNAVAILABLE',
                                          revision_source='ENV'))
        # A later change of the installed identity cannot relabel what this process writes.
        self.assertEqual(record_provenance(environ={'IMP_BUILD_REVISION': 'f' * 40}), self.build)

    def test_an_unknown_identity_is_explicit_and_never_invented(self):
        build_identity._PINNED = None
        with tempfile.TemporaryDirectory() as empty:
            value = record_provenance(environ={}, root=Path(empty), git_start=Path(empty))
        self.assertEqual((value['git_sha'], value['build_id'], value['revision_source']), ('UNAVAILABLE', 'UNAVAILABLE', 'UNAVAILABLE'))

    def test_a_record_from_before_the_schema_reads_not_recorded(self):
        self.assertEqual(recorded_provenance({'decision_id': 'AD-old'}), {'schema': None, 'status': NOT_RECORDED})
        self.assertEqual(recorded_provenance({'build_provenance': {'git_sha': REVISION}})['status'], NOT_RECORDED)
        self.assertEqual(recorded_provenance({'build_provenance': self.build}), self.build)


class InferenceConfigurationTests(unittest.TestCase):
    def test_local_request_records_what_was_sent_and_leaves_the_body_unchanged(self):
        transport = Transport(count=5500)
        response = local_provider(transport).infer(packet(IntelligenceTaskType.SCREENER_ACTION_DECISION), rendered_prompt='FULL',
                                                   config=IntelligenceInferenceConfig(max_tokens=2000))
        body = transport.requests[-1][1]
        self.assertEqual(set(body), {'model', 'temperature', 'max_tokens', 'response_format', 'chat_template_kwargs', 'messages'})
        value = inference_configuration(response, configured_max_tokens=2000)
        p = value['parameters']
        self.assertEqual((value['schema'], value['source'], value['provider_applied']),
                         ('imp.inference-config/1', 'PROVIDER_REQUEST', 'NOT_REPORTED'))
        self.assertEqual(p['temperature'], dict(status='SENT', value=0))
        # The configured ceiling and the allowance actually sent (what the context window left) are both kept.
        self.assertEqual(p['max_tokens'], dict(status='SENT', value=body['max_tokens'], configured=2000))
        for name in ('top_p', 'top_k', 'min_p', 'seed'):
            self.assertEqual(p[name], dict(status='PROVIDER_DEFAULT_UNKNOWN'))
        self.assertEqual(value['controls'], dict(structured_output='json_schema', enable_thinking=False))
        self.assertIsNone(value['runtime'])  # the fixture server has no model manifest

    def test_local_runtime_identity_comes_from_the_model_manifest(self):
        manifest = LocalModelManifest.from_dict(dict(runtime_path='C:/x/llama-server.exe', model_path='C:/x/m.gguf', model_id='m',
                                                     revision='abc123', runtime_version='b11269', context=8192))
        server = SimpleNamespace(manifest=manifest, running=lambda: True, ensure_running=lambda: None, touch=lambda: None,
                                 stop=lambda: None)
        local = LocalChatInferenceProvider(base_url='http://127.0.0.1:19999', model_id='m', server=server, poster=Transport())
        response = local.infer(packet(IntelligenceTaskType.SCREENER_ACTION_DECISION), rendered_prompt='FULL',
                               config=IntelligenceInferenceConfig(max_tokens=2000))
        runtime = inference_configuration(response)['runtime']
        # A server this process did not start is adopted: its launch flags are not claimed.
        self.assertEqual(runtime, dict(model_revision='abc123', runtime_version='b11269', context_window=8192,
                                       execution_profile='cpu-8192/1', server='ADOPTED_OR_EXTERNAL', server_flags=None))
        self.assertNotIn('C:/x', json.dumps(inference_configuration(response)))

    def test_a_request_refused_before_generation_records_nothing_as_sent(self):
        response = local_provider(Transport(count=8192)).infer(packet(IntelligenceTaskType.SCREENER_ACTION_DECISION),
                                                               rendered_prompt='FULL', config=IntelligenceInferenceConfig(max_tokens=2000))
        self.assertFalse(response.inference_dispatched)
        value = inference_configuration(response, configured_max_tokens=2000)
        self.assertEqual(value['source'], 'NOT_DISPATCHED')
        self.assertEqual(value['parameters']['temperature'], dict(status='UNAVAILABLE'))
        self.assertEqual(value['parameters']['max_tokens'], dict(status='UNAVAILABLE', configured=2000))

    def test_a_provider_that_reports_nothing_is_unavailable_not_assumed(self):
        response = ProviderInferenceResponse(raw_text='{}', provider_id='fixture', model_id='controlled')
        value = inference_configuration(response)
        self.assertEqual(value['source'], 'NOT_REPORTED_BY_PROVIDER')
        self.assertEqual({v['status'] for v in value['parameters'].values()}, {'UNAVAILABLE'})

    def test_paid_models_distinguish_sent_default_and_unsupported(self):
        reply = json.dumps({'id': 'msg_1', 'stop_reason': 'tool_use', 'usage': {'input_tokens': 10, 'output_tokens': 5},
                            'content': [{'type': 'tool_use', 'name': 'record_synthesis', 'input': {}}]}).encode()
        expected = {'claude-haiku-4-5-20251001': ('SENT', 'PROVIDER_DEFAULT_UNKNOWN', 'TOOL', 'NONE'),
                    'claude-haiku-5-5': ('UNSUPPORTED', 'UNSUPPORTED', 'TOOL', 'MODEL_DEFAULT')}
        for model, (temperature, top_p, structured, reasoning) in expected.items():
            provider = AnthropicSynthesisProvider(api_key='controlled-key', model=model, poster=lambda *a: (200, reply))
            provider.request_body = lambda packet, rendered_prompt, config, model=model: build_request(
                model, task_type=IntelligenceTaskType.SCREENER_ACTION_DECISION, input_schema={'type': 'object'},
                rendered_prompt=rendered_prompt, max_tokens=config.max_tokens)
            response = provider.infer(packet(IntelligenceTaskType.SCREENER_ACTION_DECISION), rendered_prompt='FULL',
                                      config=IntelligenceInferenceConfig(max_tokens=2000))
            value = inference_configuration(response, configured_max_tokens=2000)
            p = value['parameters']
            self.assertEqual((p['temperature']['status'], p['top_p']['status'], p['seed']['status']), (temperature, top_p, 'UNSUPPORTED'))
            self.assertEqual(p['max_tokens']['status'], 'SENT')
            self.assertEqual((value['controls']['structured_output'], value['controls']['reasoning']), (structured, reasoning))
            self.assertNotIn('controlled-key', json.dumps(value))

    def test_a_failed_request_is_attempted_not_sent(self):
        provider = AnthropicSynthesisProvider(api_key='controlled-key', model='claude-haiku-4-5-20251001',
                                              poster=lambda *a: (429, b'{"error":{"type":"rate_limit_error"}}'))
        provider.request_body = lambda packet, rendered_prompt, config: build_request(
            'claude-haiku-4-5-20251001', task_type=IntelligenceTaskType.SCREENER_ACTION_DECISION, input_schema={'type': 'object'},
            rendered_prompt=rendered_prompt, max_tokens=config.max_tokens)
        response = provider.infer(packet(IntelligenceTaskType.SCREENER_ACTION_DECISION), rendered_prompt='FULL',
                                  config=IntelligenceInferenceConfig(max_tokens=2000))
        value = inference_configuration(response)
        self.assertIsNotNone(response.error_code)
        self.assertEqual(value['outcome'], response.error_code.value)
        self.assertEqual(value['parameters']['temperature'], dict(status='ATTEMPTED', value=0))

    def test_unsafe_or_unknown_values_are_dropped(self):
        response = ProviderInferenceResponse(raw_text='', provider_id='x', model_id='y', diagnostics={'request_settings': {
            'sent': {'temperature': float('nan'), 'max_tokens': 'all', 'prompt': 'SECRET'},
            'controls': {'structured_output': 'C:/Users/x', 'api_key': 'k'},
            'runtime': {'model_revision': '/home/x/model.gguf', 'runtime_version': 'b1', 'token': 't'}}})
        value = inference_configuration(response)
        self.assertEqual(value['parameters']['temperature'], dict(status='UNAVAILABLE'))
        self.assertEqual((value['controls'], value['runtime']), ({}, dict(runtime_version='b1')))
        self.assertNotIn('SECRET', json.dumps(value))


class ReportingProvider(FixtureProvider):
    """The decision fixture, reporting generation settings the way the local provider does."""

    def infer(self, packet, *, rendered_prompt, config):
        return replace(super().infer(packet, rendered_prompt=rendered_prompt, config=config),
                       diagnostics={'request_settings': LOCAL_SETTINGS}, inference_dispatched=True)


class DecisionAndIntentEvidenceTests(PinnedProvenance, AutoBase):
    def setUp(self):
        super().setUp()
        self.auto.provider = self.auto.ai.provider = ReportingProvider()

    def _records(self, auto):
        account = self.store.paper_ledger.paper_account_id
        intents = auto.service.repository.intents(account, limit=10)
        decisions = {i['decision_id']: auto.actions.repository.get('decision', i['decision_id']) for i in intents}
        return intents, decisions

    def test_new_decision_and_intent_carry_their_build_and_survive_restart(self):
        self.enter()
        a = self.auto
        intents, decisions = self._records(a)
        (intent,) = intents
        decision = decisions[intent['decision_id']]
        self.assertEqual(decision['build_provenance'], self.build)
        self.assertEqual((intent['created_build_provenance'], intent['build_provenance']), (self.build, self.build))
        self.assertEqual(a.service._controller()['run']['build_provenance'], self.build)
        # The decision-to-intent-to-order chain is the existing one: the deterministic intent id is the order key.
        self.assertEqual(intent['state'], 'SUBMITTED')
        order = a.store.paper_ledger.lookup_order(intent['order_id'])
        self.assertEqual(order['client_order_id'], intent['intent_id'])
        config = decision['inference_config']
        self.assertEqual(config['parameters']['temperature'], dict(status='SENT', value=0))
        self.assertEqual(config['parameters']['max_tokens'], dict(status='SENT', value=1900, configured=2000))
        self.assertEqual(config['runtime']['model_revision'], 'fixture-rev')
        # The evidence snapshot, its id and the decision trace do not carry the new fields.
        self.assertNotIn('inference_config', decision['evidence_snapshot']['model'])
        self.assertNotIn('build_provenance', decision['evidence_snapshot'])

        # A new process over the same state reads back exactly what was committed, under a different pinned build.
        build_identity._PINNED = None
        record_provenance(environ={'IMP_BUILD_REVISION': 'e' * 40})
        b = self.restart()
        after_intents, after_decisions = self._records(b)
        self.assertEqual(after_intents, intents)
        self.assertEqual(after_decisions, decisions)

    def test_committed_evidence_cannot_be_silently_changed(self):
        self.enter()
        a = self.auto
        (intent,), decisions = self._records(a)
        decision = decisions[intent['decision_id']]
        with self.assertRaisesRegex(ValueError, 'IMMUTABLE_ACTION_RECORD_COLLISION'):
            a.actions.repository.put('decision', decision['decision_id'], dict(decision, build_provenance=dict(self.build, git_sha='f' * 40)))
        with self.assertRaisesRegex(ValueError, 'AUTOMATION_INTENT_PROVENANCE_CONFLICT'):
            a.service.repository.put_intent(dict(intent, created_build_provenance=dict(self.build, git_sha='f' * 40)), now=self.clock())

    def test_a_historical_intent_keeps_no_creating_build_and_is_still_walked(self):
        a = self.auto
        account = self.store.paper_ledger.paper_account_id
        old = dict(intent_id='PAI-historical', account_id=account, decision_id='AD-historical', created_at='2026-11-02T14:00:00Z',
                   attempts=1, state='BLOCKED', reason_codes=['X'], updated_epoch=1)
        a.service.repository.put_intent(old, now=1)
        # A later build advancing it adds only its own walk's identity; the unknown creator stays unknown.
        a.service.repository.put_intent(dict(old, state='DEFERRED', build_provenance=self.build), now=2)
        stored = a.service.repository.get_intent('PAI-historical')
        self.assertNotIn('created_build_provenance', stored)
        self.assertEqual(recorded_provenance({}), {'schema': None, 'status': NOT_RECORDED})
        with self.assertRaisesRegex(ValueError, 'AUTOMATION_INTENT_PROVENANCE_CONFLICT'):
            a.service.repository.put_intent(dict(stored, created_build_provenance=self.build), now=3)

    def test_an_automatic_round_trip_reads_open_long_then_close_long(self):
        self.enter()
        a = self.auto
        a.quote('AAPL', 153, -2)  # the thesis reverses; the gate turns that into EXIT
        a.cycle(400)
        self.assertIsNone(a.position('AAPL'))
        trades = self.store.paper_ledger.project_trades()
        self.assertEqual([(t['side'], t['position_lifecycle']['lifecycle']) for t in trades],
                         [('BUY', 'BUY_TO_OPEN_LONG'), ('SELL', 'SELL_TO_CLOSE_LONG')])
        fills = build_paper_fills_payload(self.store)['fills']
        # The recorded execution side stays as it was; the label now says what the SELL did.
        self.assertEqual([(f['direction'], f['position_lifecycle']['lifecycle']) for f in fills],
                         [('long', 'BUY_TO_OPEN_LONG'), ('short', 'SELL_TO_CLOSE_LONG')])
        # A replay failure of any kind costs only the labels, never the fills.
        from unittest import mock
        with mock.patch.object(type(self.store.paper_ledger), 'project_fill_lifecycles', side_effect=KeyError('x')):
            unlabelled = build_paper_fills_payload(self.store)['fills']
        self.assertEqual([f['fill_id'] for f in unlabelled], [f['fill_id'] for f in fills])
        self.assertEqual({f['position_lifecycle']['ambiguity'] for f in unlabelled}, {'TRADE_REPLAY_UNAVAILABLE'})


class PositionLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.ledger = _ledger()
        self.orders = _Orders(self.ledger)

    def lifecycles(self):
        return [(t['position_lifecycle']['lifecycle'], t['position_lifecycle']['closed_quantity'],
                 t['position_lifecycle']['opened_quantity']) for t in self.ledger.project_trades()]

    def test_long_open_add_reduce_close(self):
        for side, quantity in (('BUY', 60), ('BUY', 40), ('SELL', 30), ('SELL', 70)):
            self.orders.submit('AAA', side, quantity, '50.00')
        self.assertEqual(self.lifecycles(), [('BUY_TO_OPEN_LONG', 0, 60), ('BUY_TO_ADD_LONG', 0, 40),
                                             ('SELL_TO_REDUCE_LONG', 30, 0), ('SELL_TO_CLOSE_LONG', 70, 0)])
        # The raw direction a closing SELL carries is unchanged: it is the execution side, not the exposure.
        self.assertEqual([f['direction'] for f in self.ledger.project_fills()], ['long', 'long', 'short', 'short'])

    def test_short_open_reduce_close(self):
        for side, quantity in (('SELL', 100), ('BUY', 30), ('BUY', 70)):
            self.orders.submit('AAA', side, quantity, '50.00')
        self.assertEqual(self.lifecycles(), [('SELL_TO_OPEN_SHORT', 0, 100), ('BUY_TO_REDUCE_SHORT', 30, 0),
                                             ('BUY_TO_CLOSE_SHORT', 70, 0)])
        trades = self.ledger.project_trades()
        self.assertEqual([(t['position_lifecycle']['exposure_before'], t['position_lifecycle']['exposure_after']) for t in trades],
                         [('FLAT', 'SHORT'), ('SHORT', 'SHORT'), ('SHORT', 'FLAT')])

    def test_partial_fills_are_classified_one_fill_at_a_time(self):
        self.orders.submit('AAA', 'BUY', 100, '50.00')
        before = [t['fill_id'] for t in self.ledger.project_trades()]
        # A closing order that fills in pieces: each piece reduces until the last one closes.
        lifecycle = [fill_lifecycle(direction='short', position_before=b, position_after=a)
                     for b, a in ((100, 70), (70, 25), (25, 0))]
        self.assertEqual([(x['lifecycle'], x['closed_quantity']) for x in lifecycle],
                         [('SELL_TO_REDUCE_LONG', 30), ('SELL_TO_REDUCE_LONG', 45), ('SELL_TO_CLOSE_LONG', 25)])
        self.assertEqual(len(before), 1)

    def test_a_reversal_is_split_into_what_it_closed_and_opened(self):
        value = fill_lifecycle(direction='short', position_before=Decimal('0.5'), position_after=Decimal('-0.25'))
        self.assertEqual((value['lifecycle'], value['closed_quantity'], value['opened_quantity'], value['ambiguity']),
                         ('SELL_TO_CLOSE_LONG_AND_OPEN_SHORT', Decimal('0.5'), Decimal('0.25'), None))

    def test_missing_or_contradictory_sides_are_unresolved_not_guessed(self):
        missing = fill_lifecycle(direction=None, position_before=10, position_after=0)
        self.assertEqual((missing['lifecycle'], missing['execution_side'], missing['ambiguity'], missing['position_effect']),
                         ('UNRESOLVED', 'UNKNOWN', 'EXECUTION_SIDE_NOT_RECORDED', 'CLOSE'))
        wrong = fill_lifecycle(direction='long', position_before=10, position_after=0)
        self.assertEqual((wrong['lifecycle'], wrong['ambiguity']), ('UNRESOLVED', 'SIDE_DISAGREES_WITH_POSITION_CHANGE'))

    def test_the_economics_are_the_replay_they_were(self):
        for side, quantity, price in (('BUY', 100, '50.00'), ('SELL', 40, '51.00'), ('SELL', 60, '49.00'),
                                      ('SELL', 100, '50.00'), ('BUY', 100, '48.00')):
            self.orders.submit('AAA', side, quantity, price)
        trades = self.ledger.project_trades()
        realized = sum(t['realized_pnl_delta_minor'] for t in trades)
        valuation = self.ledger.project_valuation()
        self.assertEqual(valuation['realized_pnl_minor'], realized)
        self.assertEqual(valuation['realized_pnl_minor'], 40 * 100 - 60 * 100 + 100 * 200)
        for trade in trades:
            lifecycle = trade['position_lifecycle']
            self.assertEqual(lifecycle['position_effect'], trade['position_effect'])
            self.assertEqual(lifecycle['execution_side'], trade['side'])
            # Realized P&L is reported exactly where the lifecycle says a position was reduced or closed.
            self.assertEqual(trade['realized_pnl_minor'] is not None, lifecycle['closed_quantity'] > 0)


if __name__ == '__main__':
    unittest.main()
