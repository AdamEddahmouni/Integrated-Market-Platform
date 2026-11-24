"""Hybrid AI routing (``HYBRID_ROUTED_LOCAL_PAID/1.0.0``): one engine per stage, paid only where it earns its cost.

The stages, in order, for one evaluation:

1. RANK: the local model ranks every candidate (``candidate_reduction``). It never spends a paid request.
2. BRIEF: up to ``ai.max_paid_finalists`` finalists that carry a setup label get a Haiku proposal; every other
   finalist gets a local proposal. Both use the existing action-decision prompt, so no prompt text changes.
3. DECISION: an ENTER, an EXIT on material change, or an overnight carry that the proposer produced and the server
   gate (``action_decision.gate_proposal``) passed is confirmed by the decision engine (Sonnet), when the owner listed
   that trigger. A server risk exit (stop breach) needs no model and is never escalated.
4. REVIEW: one daily post-session review by the review engine (Opus), once per UTC day.

The run's budget hold (``coverage_plan.paid_budget_requirement``) covers only the planned paid calls. Exit and carry
confirmations are made under ``paid_spend.paid_purpose(EXIT)``, so a lane ledger lets them use its exit reserve.

Fallback: when a paid stage is refused for budget or the API is unavailable, local decides under stricter rules
(``STRICT_RULES``): an ENTER needs at least two agreeing current order-flow lanes (ORDER_FLOW, CVD, LEVEL2) and is
sized at half, otherwise it stays CONSIDER_ENTRY; a fallback never carries a position overnight. The fallback is
recorded on the decision. Every model call leaves a record with its engine, model, prompt id and dollar cost.

No order, ledger or clock access beyond what is injected; the controller wiring is a separate step.
"""
from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from fractions import Fraction
from typing import Any

from .action_decision import PROMPT_ID as ACTION_PROMPT_ID, _current, gate_proposal, server_exit_condition
from .candidate_reduction import PROMPT_ID as RANK_PROMPT_ID
from .coverage_plan import paid_budget_requirement
from .paid_prices import cost_micro
from .paid_spend import DOLLAR_REFUSALS, ENTRY, EXIT, paid_purpose, usd
from .paper_automation import (
    BRIEF_MODEL, HYBRID_METHOD_ID, LOCAL_ENGINE, spending_gate, stage_engine,
)

METHOD_ID = HYBRID_METHOD_ID
STRICT_RULES = 'HYBRID_STRICT_LOCAL_FALLBACK/1.0.0'
REVIEW_PROMPT_ID = 'paper.daily_review.pending'  # the review prompt text is a separate, owner-reviewed change
ORDER_FLOW_LANES = ('ORDER_FLOW', 'CVD', 'LEVEL2')
# Signed facts per lane, first present wins. A lane that states ``direction`` itself is read as stated.
LANE_FACTS = dict(ORDER_FLOW=('net_signed_volume', 'signed_volume', 'delta'),
                  CVD=('cvd_change', 'cvd_delta', 'cvd_slope', 'delta'),
                  LEVEL2=('book_imbalance', 'imbalance', 'bid_ask_imbalance'))
FALLBACK_ENTRY_LANES = 2
FALLBACK_SIZE = Fraction(1, 2)
# Refusals that mean "no paid call can be made now": the stage falls back to local under the strict rules.
UNAVAILABLE = frozenset({'MODEL_UNAVAILABLE', 'AUTONOMOUS_SPENDING_LIMIT_REACHED', 'AUTONOMOUS_SPENDING_BUDGET_UNREADABLE',
                         'AUTONOMOUS_SPENDING_NOT_AUTHORIZED'})


def setup_labels(candidate: dict) -> list[str]:
    """The candidate's setup labels: ``setup_labels`` or ``situation.setups`` (strings or ``{'label': ...}``)."""
    raw = candidate.get('setup_labels')
    if raw is None:
        raw = (candidate.get('situation') or {}).get('setups') or []
    labels = [item.get('label') if isinstance(item, dict) else item for item in raw if item]
    return [label for label in dict.fromkeys(labels) if isinstance(label, str) and label.strip()]


def _lane_direction(evidence: dict) -> str | None:
    facts = evidence.get('facts') or {}
    stated = facts.get('direction')
    if stated in ('LONG', 'SHORT'):
        return stated
    for name in LANE_FACTS.get(evidence.get('capability'), ()):
        value = facts.get(name)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value:
            return 'LONG' if value > 0 else 'SHORT'
    return None


def order_flow_agreement(candidate: dict, direction: str | None, now: str) -> list[str]:
    """The order-flow lanes whose current evidence points in ``direction``. A lane that also disagrees is excluded."""
    if direction not in ('LONG', 'SHORT'):
        return []
    seen: dict[str, set[str]] = {}
    groups: dict[str, str] = {}
    for evidence in (*candidate.get('current_market_evidence', ()), *candidate.get('reference_evidence', ())):
        lane = evidence.get('capability')
        if lane in ORDER_FLOW_LANES and _current(evidence, now):
            found = _lane_direction(evidence)
            if found:
                seen.setdefault(lane, set()).add(found)
                group = str((evidence.get('facts') or {}).get('correlation_group') or lane)
                groups[lane] = group
    selected, independent = [], set()
    for lane in ORDER_FLOW_LANES:
        group = groups.get(lane, lane)
        if seen.get(lane) == {direction} and group not in independent:
            selected.append(lane)
            independent.add(group)
    return selected


def apply_fallback(gated: dict, candidate: dict, *, reason: str, now: str, stage: str) -> dict:
    """The gated decision under the strict local rules, with the fallback recorded on it. Never loosens a gate."""
    result = dict(gated, blocker_codes=list(gated['blocker_codes']), reason_codes=list(gated['reason_codes']))
    direction = None
    for condition in gated.get('conditions', ()):
        if condition['condition_id'] == 'DIRECTION_SUPPORTED':
            direction = condition.get('direction')
    record = dict(rules=STRICT_RULES, engine=LOCAL_ENGINE, stage=stage, reason=reason, size_fraction=None,
                  order_flow_lanes=[])
    if gated['action_state'] == 'ENTER':
        lanes = order_flow_agreement(candidate, direction, now)
        record['order_flow_lanes'] = lanes
        if len(lanes) < FALLBACK_ENTRY_LANES:
            code = 'FALLBACK_ORDER_FLOW_AGREEMENT_REQUIRED'
            result.update(action_state='CONSIDER_ENTRY', execution_readiness='BLOCKED')
            result['blocker_codes'].append(code)
            result['reason_codes'] = [c for c in result['reason_codes'] if c != 'BOUNDED_PROPOSAL_ACCEPTED'] + [code]
        else:
            record['size_fraction'] = str(FALLBACK_SIZE)
    if result.get('overnight_carry'):
        carry = dict(result['overnight_carry'])
        carry.update(qualified=False, reason_codes=[*carry.get('reason_codes', []), 'FALLBACK_NO_OVERNIGHT_CARRY'])
        result['overnight_carry'] = carry
    result['fallback'] = record
    return result


def fallback_quantity(quantity: int, decision: dict) -> int:
    """The entry quantity after a fallback's size fraction: halved, rounded down; unchanged without a fallback."""
    fraction = (decision.get('fallback') or {}).get('size_fraction')
    return int(quantity) if not fraction else int(Fraction(fraction) * int(quantity))


def call_record(stage: str, engine: str, prompt_id: str, response: Any, *, day) -> dict:
    """What one model call cost and who made it. A local call costs nothing; an unpriced paid call is ``None``."""
    model = getattr(response, 'model_id', None) or (None if engine == LOCAL_ENGINE else engine)
    tokens_in, tokens_out = getattr(response, 'tokens_input', None), getattr(response, 'tokens_output', None)
    cache = ((getattr(response, 'diagnostics', None) or {}).get('cache_usage') or {})
    cost = 0.0 if engine == LOCAL_ENGINE else None
    if engine != LOCAL_ENGINE and type(tokens_in) is int and type(tokens_out) is int:
        micro = cost_micro(model, tokens_in, tokens_out, day,
                           cache_write_tokens=cache.get('cache_creation_input_tokens', 0),
                           cache_read_tokens=cache.get('cache_read_input_tokens', 0))
        cost = None if micro is None else usd(micro)
    error = getattr(response, 'error_code', None)
    return dict(stage=stage, engine=engine, model=model, prompt_id=prompt_id, cost_usd=cost, tokens_input=tokens_in,
                tokens_output=tokens_out, cache_usage=cache or None,
                error=(getattr(response, 'error_message', None) or getattr(error, 'value', None)) if error else None)


def _trigger(gated: dict, context: dict) -> str | None:
    """The paid decision trigger a gated proposal raises, if any. A server risk exit raises none."""
    if server_exit_condition(gated.get('conditions', ())):
        return None
    state, position = gated['action_state'], context['position']['state']
    if state == 'ENTER' and position == 'FLAT' and gated['execution_readiness'] == 'PREVIEW_ALLOWED':
        return 'ENTER'
    if state == 'EXIT' and position != 'FLAT' and gated['execution_readiness'] == 'PREVIEW_ALLOWED':
        return 'EXIT_MATERIAL_CHANGE'
    if state == 'HOLD' and (gated.get('overnight_carry') or {}).get('qualified'):
        return 'OVERNIGHT_CARRY'
    return None


@dataclass
class Engine:
    """One routable engine. ``state`` returns the ``spending_gate`` engine dict; ``propose`` runs the action prompt."""
    name: str
    state: Callable[[], dict]
    propose: Callable[[dict, dict, str], tuple[dict | None, str | None, Any]]
    review: Callable[[dict], tuple[dict | None, str | None, Any]] | None = None
    # One call's reservation for the run's paid-only hold; at least ``BudgetedProvider.worst_case_tokens`` for the
    # call, or the hold runs out and the later calls fall back to local.
    worst_case_tokens: int = 0


@dataclass
class HybridRouter:
    policy: dict
    ranker: Any  # ``CandidateReducer`` on the local provider
    engines: dict[str, Engine]
    budget: Any = None  # ``anthropic_synthesis.DailyBudget`` holding the run's paid calls, when paid stages run
    clock: Callable[[], float] = time.time
    _reviewed: set = field(default_factory=set)

    def __post_init__(self):
        if self.policy['ai'].get('routing_method') != METHOD_ID:
            raise ValueError('HYBRID_ROUTING_NOT_CONFIGURED')

    def _day(self):
        return datetime.fromtimestamp(self.clock(), UTC).date()

    def _gate(self, stage, trigger=None):
        name = stage_engine(self.policy, stage)
        engine = self.engines.get(name)
        if engine is None:
            return name, None, dict(allowed=False, reason='MODEL_UNAVAILABLE')
        return name, engine, spending_gate(self.policy, engine.state(), stage, trigger)

    def _propose(self, stage, name, engine, candidate, context, now, calls):
        proposal, error, response = engine.propose(candidate, context, now)
        calls.append(call_record(stage, name, ACTION_PROMPT_ID, response, day=self._day()))
        return proposal, error

    def _local(self, stage, candidate, context, now, calls):
        engine = self.engines[LOCAL_ENGINE]
        gate = spending_gate(self.policy, engine.state())
        if not gate['allowed']:
            return None, gate['reason']
        return self._propose(stage, LOCAL_ENGINE, engine, candidate, context, now, calls)

    def _paid_plan(self, finalists):
        """(finalists the brief engine sees, worst-case tokens per planned paid call)."""
        ai, plan = self.policy['ai'], []
        briefed = []
        if stage_engine(self.policy, 'BRIEF') == BRIEF_MODEL and BRIEF_MODEL in self.engines:
            briefed = [f['instrument_id'] for f in finalists if setup_labels(f['candidate'])][:ai['max_paid_finalists']]
            plan += [self.engines[BRIEF_MODEL].worst_case_tokens] * len(briefed)
        decision = stage_engine(self.policy, 'DECISION')
        if decision != LOCAL_ENGINE and decision in self.engines and \
                set(ai['paid_triggers']) & {'ENTER', 'EXIT_MATERIAL_CHANGE', 'OVERNIGHT_CARRY'}:
            # At most one confirmation per finalist; unused calls return to the open budget on release.
            plan += [self.engines[decision].worst_case_tokens] * len(finalists)
        return briefed, plan

    def evaluate(self, scope: dict, candidates: list[dict], contexts: dict[str, dict], now: str) -> dict:
        """Rank, propose, gate and confirm one evaluation. ``contexts`` maps instrument id to the gate context."""
        run_id, calls = 'HY-' + uuid.uuid4().hex, []
        base = dict(method=METHOD_ID, run_id=run_id, as_of=now, calls=calls, decisions=[], hold=None)
        gate = spending_gate(self.policy, self.engines[LOCAL_ENGINE].state(), 'RANK')
        if not gate['allowed']:
            return dict(base, state='UNAVAILABLE', reason=gate['reason'])
        ranked = self.ranker.reduce(scope, candidates, now)
        calls.append(call_record('RANK', LOCAL_ENGINE, ranked.get('prompt_id') or RANK_PROMPT_ID, None,
                                 day=self._day()) | dict(tokens_input=ranked.get('tokens_input'),
                                                         tokens_output=ranked.get('tokens_output')))
        if ranked.get('state') != 'CURRENT':
            return dict(base, state=ranked.get('state'), reason=ranked.get('reason'))
        by_id = {c['instrument']['instrument_id']: c for c in candidates}
        finalists = [dict(instrument_id=pick['instrument_id'], rank=pick.get('rank'),
                          candidate=by_id[pick['instrument_id']])
                     for pick in ranked['candidates'] if pick['instrument_id'] in by_id
                     and pick['instrument_id'] in contexts]
        briefed, plan = self._paid_plan(finalists)
        held = False
        if plan and self.budget is not None:
            need = paid_budget_requirement(plan)
            base['hold'] = self.budget.hold(run_id, requests=need['requests'], tokens=need['tokens'])
            held = base['hold']['held']
        try:
            for finalist in finalists:
                base['decisions'].append(self._decide(finalist, contexts[finalist['instrument_id']], now,
                                                      finalist['instrument_id'] in briefed, run_id if held else None,
                                                      calls))
        finally:
            if held:
                base['hold']['released'] = self.budget.release(run_id)
        return dict(base, state='CURRENT', reason=None)

    def _hold(self, run_id):
        from .anthropic_synthesis import drawing_from_hold
        from contextlib import nullcontext

        return drawing_from_hold(run_id) if run_id else nullcontext()

    def _decide(self, finalist, context, now, briefed, run_id, calls):
        candidate, fallback, first_call = finalist['candidate'], None, len(calls)
        proposer = LOCAL_ENGINE
        proposal, error = None, None
        if briefed:
            name, engine, gate = self._gate('BRIEF')
            if gate['allowed']:
                with self._hold(run_id), paid_purpose(ENTRY):
                    proposal, error = self._propose('BRIEF', name, engine, candidate, context, now, calls)
                proposer = name
                if proposal is None:
                    fallback = dict(stage='BRIEF', reason=error or 'MISSING_PROPOSAL')
            else:
                fallback = dict(stage='BRIEF', reason=gate['reason'])
        if proposal is None:
            proposer = LOCAL_ENGINE
            proposal, error = self._local('BRIEF', candidate, context, now, calls)
        gated = gate_proposal(proposal, candidate, context, now=now)
        if error and proposal is None:
            gated['blocker_codes'] = list(dict.fromkeys([error, *gated['blocker_codes']]))
        decider = proposer
        trigger = _trigger(gated, context)
        if trigger:
            name, engine, gate = self._gate('DECISION', trigger)
            if name != LOCAL_ENGINE and gate['allowed']:
                with self._hold(run_id), paid_purpose(EXIT if trigger != 'ENTER' else ENTRY):
                    confirmed, confirm_error = self._propose('DECISION', name, engine, candidate, context, now, calls)
                if confirmed is not None:
                    gated, decider, fallback = gate_proposal(confirmed, candidate, context, now=now), name, None
                elif _budget_or_unavailable(confirm_error):
                    fallback = dict(stage='DECISION', reason=confirm_error)
                else:
                    # The confirming model answered but gave no valid proposal: no action, never the unconfirmed one.
                    gated = gate_proposal(None, candidate, context, now=now)
                    gated['blocker_codes'] = list(dict.fromkeys([confirm_error or 'MISSING_PROPOSAL',
                                                                 *gated['blocker_codes']]))
                    decider = name
            elif name != LOCAL_ENGINE and gate['reason'] in UNAVAILABLE:
                fallback = dict(stage='DECISION', reason=gate['reason'])
        if fallback is not None:
            gated = apply_fallback(gated, candidate, reason=fallback['reason'], now=now, stage=fallback['stage'])
        return dict(instrument_id=finalist['instrument_id'], rank=finalist['rank'], setup_labels=setup_labels(candidate),
                    proposer=proposer, decider=decider, trigger=trigger, method=METHOD_ID, decision=gated,
                    calls=calls[first_call:])

    def review(self, session: dict) -> dict:
        """The one daily post-session review. A second request on the same UTC day is refused without a call."""
        day = self._day()
        if day in self._reviewed:
            return dict(state='SKIPPED', reason='HYBRID_REVIEW_ALREADY_DONE_TODAY', day=day.isoformat())
        name, engine, gate = self._gate('REVIEW', 'DAILY_REVIEW')
        if not gate['allowed']:
            return dict(state='UNAVAILABLE', reason=gate['reason'], engine=name, day=day.isoformat())
        if engine.review is None:
            return dict(state='UNAVAILABLE', reason='HYBRID_REVIEW_PROMPT_NOT_AVAILABLE', engine=name,
                        day=day.isoformat())
        self._reviewed.add(day)
        with paid_purpose(ENTRY):
            result, error, response = engine.review(session)
        call = call_record('REVIEW', name, REVIEW_PROMPT_ID, response, day=day)
        return dict(state='CURRENT' if result is not None else 'UNAVAILABLE', reason=error, engine=name,
                    review=result, call=call, day=day.isoformat())


def _budget_or_unavailable(error: str | None) -> bool:
    """A paid call that was refused before sending, or that could not reach the model."""
    if not error:
        return False
    head = error.split(':', 1)[0]
    return (head in DOLLAR_REFUSALS or head.startswith(('SYNTHESIS_', 'PAID_AI_', 'PAID_MODEL_', 'ANTHROPIC_'))
            or head in ('PROVIDER_UNAVAILABLE', 'INFERENCE_UNAVAILABLE', 'PROVIDER_TIMEOUT', 'MODEL_UNAVAILABLE'))


__all__ = ['FALLBACK_ENTRY_LANES', 'FALLBACK_SIZE', 'LANE_FACTS', 'METHOD_ID', 'ORDER_FLOW_LANES', 'REVIEW_PROMPT_ID',
           'STRICT_RULES', 'Engine', 'HybridRouter', 'apply_fallback', 'call_record', 'fallback_quantity',
           'order_flow_agreement', 'setup_labels']
