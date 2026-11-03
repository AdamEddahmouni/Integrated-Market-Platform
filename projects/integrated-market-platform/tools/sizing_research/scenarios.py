"""Conditional position-sizing scenarios over a captured Paper decision stream (founder Assignment B, 2026-11-03).

HYPOTHETICAL RESEARCH ONLY. Nothing here is an armed policy, a Paper order or a profitability claim. The tool reads a
captured evidence file; it never opens the serving store, never calls the API and never writes outside its own
output directory.

Method
1. Replay the captured ledger to the account state just before each automation entry (cash, realized P&L, positions
   marked at their last fill price, because historical marks are not persisted).
2. Re-run the real sizing chain at that state: ``size_entry`` (owner automation policy + Paper-account caps), then
   ``PreTradeRiskEngine.build_proposal``/``assess`` with ``build_execution_policy`` called exactly as
   ``ScreenerActionService.assess_entry_risk`` calls it, except ``trade_fraction_nav`` (the BUILD 22 1% NAV default).
   The baseline (0.01) must reproduce every recorded quantity; a mismatch is reported and fails the run.
3. Execution is never re-simulated: the bars that priced live fills are held in memory only. The baseline outcome
   bounds the capacity of the single post-intent bar the simulator used (the bar is chosen by intent time, not size):
   PARTIALLY_FILLED -> capacity == filled (exact); FILLED -> capacity >= approved (lower bound only);
   SIM_NO_ELIGIBLE_VOLUME -> capacity < approved; SIM_NO_POST_SIGNAL_BAR -> no bar at any size. A larger order is
   credited only what that bound supports. The rest is UNSUPPORTED and appears only in a separately labelled
   capacity-unverified upper bound, priced at the same fills with no market impact (which the model does not have).
   Orders simulated after the simulator began recording ``participation_evidence`` carry the bar's eligible capacity
   itself (kind RECORDED), so every size is evaluated exactly.
4. Decisions are the baseline's. A larger ceiling is never assumed to change what the model proposed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import ROUND_CEILING, Decimal
from pathlib import Path

from market_platform_foundation.intelligence.execution.engine import PreTradeRiskEngine
from market_platform_foundation.intelligence.execution.errors import OpportunityGateError
from market_platform_foundation.intelligence.execution.policy import build_execution_policy
from market_platform_foundation.intelligence.execution.snapshot import build_portfolio_snapshot
from market_platform_foundation.intelligence.execution.types import MarketQuoteV1, PaperPositionSnapshot
from market_platform_foundation.intelligence.inference.paper_automation import size_entry
from market_platform_foundation.market_data.execution_event_buffer import LIVE_L1_BAR_CONSTRUCTION
from market_platform_foundation.market_sessions import ET
from market_platform_foundation.numeric import decimal_to_minor_units
from market_platform_foundation.ui_api.paper_ai_direct import direct_opportunity
from market_platform_foundation.ui_api.paper_automation import reference_price_minor

SPEC_SCHEMA = 'imp.sizing-research-scenario/1'
EVALUATION_VERSION = 'sizing-research-eval/1.0.0'
LABEL = 'HYPOTHETICAL_RESEARCH_SCENARIO_NOT_AN_ARMED_POLICY'
BASELINE_FRACTION = Decimal('0.01')  # ExecutionPolicyV1.trade_fraction_nav default, used by assess_entry_risk
GRID = (('BASELINE-1PCT-NAV', '0.01'), ('ALT-A-2PCT-NAV', '0.02'), ('ALT-B-3PCT-NAV', '0.03'), ('ALT-C-5PCT-NAV', '0.05'))
SIZING_SOURCES = (
    'src/market_platform_foundation/ui_api/paper_automation.py',
    'src/market_platform_foundation/intelligence/inference/paper_automation.py',
    'src/market_platform_foundation/ui_api/screener_action.py',
    'src/market_platform_foundation/intelligence/execution/engine.py',
    'src/market_platform_foundation/intelligence/execution/sizing.py',
    'src/market_platform_foundation/intelligence/execution/policy.py',
    'src/market_platform_foundation/execution/simulator.py',
    'src/market_platform_foundation/market_data/execution_event_buffer.py',
    'src/market_platform_foundation/paper/execution.py',
    'src/market_platform_foundation/paper/ledger.py',
)
LEDGER_SCALE = 100
STRESS_GAP_BPS = 1000  # illustrative 10% gap; the owner's own sizing assumption is assumed_adverse_move_bps


class EvidenceError(ValueError):
    """Required evidence is missing or contradicts the replay. The run stops instead of guessing."""


def _ns(iso):
    return int(datetime.fromisoformat(str(iso).replace('Z', '+00:00')).timestamp() * 1_000_000) * 1000


def _iso(ns):
    return datetime.fromtimestamp(ns / 1e9, timezone.utc).isoformat().replace('+00:00', 'Z')


def _dec(value):
    return Decimal(str(value))


def _wire(value):
    return format(value, 'f') if isinstance(value, Decimal) else value


def notional_minor(quantity, price_minor, instrument):
    """Ledger-cent notional of ``quantity`` at a price in the instrument's own minor units."""
    scale = int((instrument or {}).get('price_scale', LEDGER_SCALE))
    return int((abs(_dec(quantity)) * int(price_minor) * LEDGER_SCALE / scale).to_integral_value(rounding=ROUND_CEILING))


# ---------------------------------------------------------------------------------------------------- ledger replay
def replay_ledger(events):
    """Ordered account states (after each financial event) plus the order book, from the captured ledger."""
    intents, orders, fills, states = {}, {}, {}, []
    by_order = defaultdict(list)
    cash = realized = None
    positions = {}
    for event in sorted(events, key=lambda e: int(e['sequence'])):
        kind, payload, at = event['event_type'], event['payload_json'], int(event['event_time'])
        if kind == 'PaperAccountCreated':
            cash, realized = int(payload['initial_cash_minor']), 0
            states.append(dict(t=at, cash=cash, realized=0, positions={}))
        elif kind == 'OrderIntentCreated':
            intents[payload['intent']['intent_id']] = payload['intent']
        elif kind == 'OrderSubmitted':
            orders[payload['order']['order_id']] = dict(payload['order'], states=[], intent=intents[payload['order']['intent_id']])
        elif kind == 'OrderStateChanged':
            orders[payload['order_id']]['states'].append(dict(t=at, state=payload['state'], reason_codes=payload.get('reason_codes') or []))
        elif kind == 'FillRecorded':
            fill = dict(payload['fill'], t=at)
            fills[fill['fill_id']] = fill
            by_order[fill['order_id']].append(fill)
        elif kind == 'PositionChanged':
            fill = fills[payload['fill_id']]
            instrument = orders[fill['order_id']]['intent']['instrument']
            positions = dict(positions)
            quantity = _dec(payload['position_shares'])
            if quantity:
                positions[payload['instrument_id']] = dict(quantity=quantity, mark_minor=int(fill['fill_price_minor']),
                                                          instrument=instrument)
            else:
                positions.pop(payload['instrument_id'], None)
            cash, realized = int(payload['cash_minor']), int(payload['realized_pnl_minor'])
            states.append(dict(t=at, cash=cash, realized=realized, positions=positions))
        elif kind == 'ShortBorrowFeeAccrued':
            cash -= int(payload['fee_minor'])
            realized -= int(payload['fee_minor'])
            states.append(dict(t=at, cash=cash, realized=realized, positions=positions))
    if not states:
        raise EvidenceError('LEDGER_ACCOUNT_CREATION_MISSING')
    for order_id, order in orders.items():
        order['fills'] = by_order.get(order_id, [])
    return dict(states=states, orders=orders, intents=intents)


def state_before(replay, t_ns):
    """The last account state strictly before ``t_ns`` (a fill at the same instant has not happened yet)."""
    prior = [s for s in replay['states'] if s['t'] < t_ns]
    if not prior:
        raise EvidenceError('NO_ACCOUNT_STATE_BEFORE_' + _iso(t_ns))
    return prior[-1]


def short_reserve_minor(positions, ledger_policy):
    """PaperExecutionLedger short margin reserve: short value x (1 + initial margin), per instrument kind."""
    reserve = Decimal(0)
    for row in positions.values():
        if row['quantity'] >= 0:
            continue
        crypto = row['instrument'].get('instrument_kind') == 'CRYPTO_PAIR'
        bps = ledger_policy['crypto_short_initial_margin_bps' if crypto else 'short_initial_margin_bps']
        reserve += Decimal(notional_minor(row['quantity'], row['mark_minor'], row['instrument'])) * (10_000 + bps) / 10_000
    return int(reserve.to_integral_value(rounding=ROUND_CEILING))


def equity_minor(state):
    """Cash plus signed position value at last fill prices (MARK_PROXY_LAST_FILL; live marks are not persisted)."""
    signed = sum((1 if row['quantity'] > 0 else -1) * notional_minor(row['quantity'], row['mark_minor'], row['instrument'])
                 for row in state['positions'].values())
    return state['cash'] + signed


# ---------------------------------------------------------------------------------------------------- sizing chain
def ledger_policy_from_experiment(experiment):
    limits = experiment['experiment']['risk_limits']
    caps = limits.get('crypto_notional_caps') or {}
    short, crypto = limits['short_terms'], limits.get('crypto_short_terms') or {}
    return dict(max_order_shares=int(limits['max_order_shares']), max_position_shares=int(limits['max_position_shares']),
                max_open_orders=int(limits['max_open_orders']), price_scale=LEDGER_SCALE, **caps,
                short_initial_margin_bps=int(short['short_initial_margin_bps']),
                crypto_short_initial_margin_bps=int(crypto.get('crypto_short_initial_margin_bps', 10_000)),
                short_borrow_fee_bps_per_year=int(short['short_borrow_fee_bps_per_year']),
                participation=experiment['experiment']['cost_policy'])


def build22_price_minor(decision, instrument):
    """The ledger-cent reference price exactly as ``assess_entry_risk`` derives it (screener_action.py)."""
    value = decision['reference_quote']['source_value']
    if (instrument or {}).get('instrument_kind') == 'CRYPTO_PAIR':
        native_scale = int(instrument['price_scale'])
        native = int((_dec(value) * native_scale).to_integral_value(rounding=ROUND_CEILING))
        return int((Decimal(native) * LEDGER_SCALE / native_scale).to_integral_value(rounding=ROUND_CEILING))
    return decimal_to_minor_units(str(value), scale=LEDGER_SCALE)


def build22_policy(fraction, *, price_minor, instrument, ledger_policy):
    """``assess_entry_risk``'s execution policy with only ``trade_fraction_nav`` varied."""
    max_trade = ledger_policy['max_order_shares'] * price_minor
    max_position = ledger_policy['max_position_shares'] * price_minor
    if (instrument or {}).get('instrument_kind') == 'CRYPTO_PAIR' and ledger_policy.get('crypto_caps_version'):
        max_trade = int(ledger_policy['crypto_max_order_notional_minor'])
        max_position = int(ledger_policy['crypto_max_position_notional_minor'])
    return build_execution_policy(trade_fraction_nav=float(fraction), allow_short=True,
                                  max_total_open_orders=ledger_policy['max_open_orders'],
                                  max_open_orders_per_symbol=ledger_policy['max_open_orders'],
                                  max_trade_notional_minor=max_trade, max_position_notional_minor=max_position,
                                  price_scale=LEDGER_SCALE, currency='USD', max_portfolio_snapshot_age_ns=30_000_000_000)


def size_intent(fraction, *, decision, instrument, state, at_ns, automation_policy, ledger_policy, equity_override=None):
    """Automation sizing, then BUILD 22, at one account state. Returns quantities and every binding reason."""
    scale = int((instrument or {}).get('price_scale', LEDGER_SCALE))
    price = reference_price_minor(decision['reference_quote']['source_value'], scale)
    positions = [dict(quantity=row['quantity'], mark_minor=row['mark_minor'], price_scale=row['instrument'].get('price_scale', LEDGER_SCALE),
                      contract_multiplier=row['instrument'].get('contract_multiplier', '1')) for row in state['positions'].values()]
    buying_power = max(0, state['cash'] - short_reserve_minor(state['positions'], ledger_policy))
    sizing = size_entry(automation_policy, price_minor=price, positions=positions, buying_power_minor=buying_power,
                        ledger_policy=ledger_policy, instrument=instrument if (instrument or {}).get('instrument_kind') == 'CRYPTO_PAIR' else None)
    allocation = _dec(sizing['quantity'])
    out = dict(price_minor=price, automation_quantity=allocation, automation_binding=sizing['binding'],
               automation_bounds={k: str(v) for k, v in sizing['bounds'].items()}, buying_power_minor=buying_power,
               equity_minor=equity_minor(state) if equity_override is None else int(equity_override))
    if allocation <= 0:
        return dict(out, approved_quantity=Decimal(0), risk_decision='NOT_REACHED', risk_reasons=[], capped_by=[])
    fractional = (instrument or {}).get('instrument_kind') == 'CRYPTO_PAIR'
    b22 = build22_price_minor(decision, instrument)
    policy = build22_policy(fraction, price_minor=b22, instrument=instrument, ledger_policy=ledger_policy)
    portfolio = build_portfolio_snapshot(
        captured_at_ns=at_ns, cash_minor=state['cash'], equity_minor=out['equity_minor'], reserved_cash_minor=0,
        currency='USD', price_scale=LEDGER_SCALE, realized_pnl_minor=state['realized'], unrealized_pnl_minor=0,
        positions=tuple(PaperPositionSnapshot(instrument_id=iid, symbol=iid, quantity=row['quantity'],
                                              market_value_minor=notional_minor(row['quantity'], row['mark_minor'], row['instrument']))
                        for iid, row in state['positions'].items()),
        open_orders=(), start_of_day_equity_minor=None, scenario_id=None, mode='LIVE_OBSERVATIONAL', metadata={})
    engine, opportunity = PreTradeRiskEngine(), direct_opportunity(decision)
    symbol = decision['instrument'].get('symbol') or decision['instrument_id']
    try:
        proposal = engine.build_proposal(
            opportunity=opportunity, policy=policy, portfolio=portfolio,
            quote=MarketQuoteV1(decision['instrument_id'], b22, b22, _ns(decision['reference_quote']['as_of'])),
            proposal_time_ns=at_ns, instrument_id=decision['instrument_id'], symbol=symbol,
            allocation_desired_quantity=sizing['quantity'], instrument=instrument if fractional else None)
        risk = engine.assess(proposal=proposal, opportunity=opportunity, policy=policy, portfolio=portfolio,
                             decision_time_ns=at_ns, symbol=symbol, submitted_opportunity_ids=frozenset())
    except OpportunityGateError as exc:
        return dict(out, approved_quantity=Decimal(0), risk_decision='GATE_REFUSED', risk_reasons=[str(exc)], capped_by=[])
    return dict(out, build22_price_minor=b22, approved_quantity=_dec(risk.approved_quantity), risk_decision=str(risk.decision.value),
                risk_reasons=[str(getattr(code, 'value', code)) for code in risk.reason_codes],
                capped_by=list(proposal.metadata.get('sizing_capped_by') or []),
                build22_target_notional_minor=int(int(out['equity_minor'] * float(fraction))))


CALIBRATION_RANGE_MINOR = 100_000  # $1,000: far beyond any unrealized move on the observed positions
SENSITIVITY_MINOR = 5_000  # +/- $50 of equity, the scale of intraday unrealized P&L on these positions


def calibrate_equity(recorded, **sizing):
    """The equity nearest the mark-proxy value at which the baseline reproduces ``recorded``, or None.

    Only used while positions were open, because then the replay's equity uses last-fill marks instead of the live
    marks the engine saw. BUILD 22's quantity is non-decreasing in equity, so the reproducing equities form one
    interval; the point nearest the proxy is the least assumption."""
    proxy = equity_minor(sizing['state'])

    def approved(equity):
        return size_intent(BASELINE_FRACTION, equity_override=equity, **sizing)['approved_quantity']

    lo, hi = proxy - CALIBRATION_RANGE_MINOR, proxy + CALIBRATION_RANGE_MINOR
    if not approved(lo) <= recorded <= approved(hi):
        return None

    def first(predicate, a, b):  # smallest equity in [a, b] where predicate holds (predicate monotone)
        while a < b:
            mid = (a + b) // 2
            a, b = (a, mid) if predicate(mid) else (mid + 1, b)
        return a

    low = first(lambda e: approved(e) >= recorded, lo, hi)
    high = first(lambda e: approved(e) > recorded, lo, hi + 1) - 1
    if low > high:
        return None
    return min(max(proxy, low), high)


# ---------------------------------------------------------------------------------------------------- execution bound
def capacity_bound(order):
    """What the baseline order proves about its fill bar's eligible capacity (see module docstring, step 3)."""
    if order is None:
        return dict(kind='NO_ORDER')
    equity = order['intent']['instrument'].get('instrument_kind') != 'CRYPTO_PAIR'
    if order['fills'] and equity and order['fills'][0].get('bar_construction') != LIVE_L1_BAR_CONSTRUCTION:
        # Pre-993c202a equity fills used a synthetic 100-share volume (1% cap -> always 1 share): not liquidity evidence.
        return dict(kind='INADMISSIBLE_PRE_FILL_TRUTH', filled=_dec(order['fills'][0]['fill_quantity']))
    evidence = order.get('participation_evidence')
    if evidence is not None:
        # Recorded by the simulator: this bar's eligible capacity, exactly, at any order size.
        capacity = max(_dec(evidence['eligible_quantity']) - _dec(evidence['previously_allocated']), Decimal(0))
        instrument = order['intent']['instrument']
        if not equity and capacity < _dec(instrument.get('minimum_quantity', 0)):
            capacity = Decimal(0)  # below the venue minimum no size can fill (residual trims may reduce it further)
        return dict(kind='RECORDED', capacity=capacity, volume_window_ns=evidence.get('volume_window_ns'),
                    bar_volume=evidence.get('bar_volume'))
    submitted = _dec(order['submitted_quantity'])
    filled = sum((_dec(f['fill_quantity']) for f in order['fills']), Decimal(0))
    reasons = order.get('reason_codes') or []
    if 'SIM_NO_POST_SIGNAL_BAR' in reasons:
        return dict(kind='NO_BAR', capacity=Decimal(0))
    if not filled:
        # Equity: floor(volume/100) == 0. Crypto: capacity < approved but its venue-minimum rules hide the exact value.
        return dict(kind='NONE_AT_BASELINE' if equity else 'BELOW_BASELINE_UNRESOLVED', capacity=Decimal(0), below=submitted)
    if filled < submitted:
        return dict(kind='EXACT', capacity=filled)
    return dict(kind='AT_LEAST', capacity=filled)


def credited_fill(bound, approved):
    """(evidence-supported quantity, capacity-unverified extra) for an order of ``approved``."""
    kind = bound['kind']
    if kind in ('NO_ORDER',):
        return Decimal(0), Decimal(0)
    if kind == 'INADMISSIBLE_PRE_FILL_TRUTH':
        return Decimal(0), approved
    if kind in ('NO_BAR', 'NONE_AT_BASELINE', 'EXACT', 'RECORDED'):
        return min(approved, bound['capacity']), Decimal(0)
    supported = min(approved, bound['capacity'])  # AT_LEAST, or BELOW_BASELINE_UNRESOLVED (capacity 0 credited)
    return supported, approved - supported


# ---------------------------------------------------------------------------------------------------- evaluation
def position_segments(replay):
    """Per instrument: the fills that opened a position from flat and the fills that closed it, in ledger order."""
    segments, open_ = [], {}
    fills = sorted(((f, o) for o in replay['orders'].values() for f in o['fills']), key=lambda pair: pair[0]['t'])
    for fill, order in fills:
        iid, qty = fill['instrument_id'], _dec(fill['fill_quantity'])
        signed = qty if order['direction'] == 'long' else -qty
        seg = open_.get(iid)
        if seg is None:
            seg = open_[iid] = dict(instrument_id=iid, instrument=order['intent']['instrument'], entry_order=order['order_id'],
                                    entries=[], exits=[], held=Decimal(0))
            segments.append(seg)
        (seg['entries'] if seg['held'] == 0 or (seg['held'] > 0) == (signed > 0) else seg['exits']).append(
            dict(t=fill['t'], quantity=qty, signed=signed, price_minor=int(fill['fill_price_minor']), order_id=order['order_id'],
                 client_order_id=order['intent'].get('client_order_id'), commission_minor=int(fill.get('commission_minor', 0)),
                 fees_minor=int(fill.get('fees_minor', 0))))
        seg['held'] += signed
        if seg['held'] == 0:
            open_.pop(iid)
    return segments


def _segment_economics(seg, marks):
    """Per-unit entry/exit economics for one baseline position (ledger cents per unit)."""
    instrument, entered = seg['instrument'], sum(e['quantity'] for e in seg['entries'])
    side = 1 if seg['entries'][0]['signed'] > 0 else -1
    entry_cost = sum(Decimal(notional_minor(e['quantity'], e['price_minor'], instrument)) for e in seg['entries'])
    exited = sum((x['quantity'] for x in seg['exits']), Decimal(0))
    exit_value = sum((Decimal(notional_minor(x['quantity'], x['price_minor'], instrument)) for x in seg['exits']), Decimal(0))
    per_unit_entry = entry_cost / entered
    realized_per_unit = ((exit_value / exited) - per_unit_entry) * side if exited else None
    mark = marks.get(seg['instrument_id'])
    unrealized_per_unit = ((Decimal(notional_minor(1, mark, instrument)) - per_unit_entry) * side) if (mark and seg['held']) else None
    return dict(side=side, entered=entered, exited=exited, per_unit_entry=per_unit_entry, realized_per_unit=realized_per_unit,
                unrealized_per_unit=unrealized_per_unit, open_at_capture=seg['held'] != 0,
                exit_t=seg['exits'][-1]['t'] if seg['exits'] and not seg['held'] else None)


def overnights(start_ns, end_ns):
    """Session-date transitions (Eastern) between two instants, the ledger's borrow accrual points."""
    a = datetime.fromtimestamp(start_ns / 1e9, ET).date()
    b = datetime.fromtimestamp(end_ns / 1e9, ET).date()
    return max(0, (b - a).days)


def evaluate(evidence, *, scenario_id, fraction, marks=None, capture_end_ns=None):
    """One scenario over the baseline decision stream. Every number states its evidence basis."""
    fraction = _dec(fraction)
    marks = marks or {}
    replay = replay_ledger(evidence['ledger'])
    ledger_policy = ledger_policy_from_experiment(evidence['experiment'])
    automation_policy = evidence['policies'][0]['payload']
    decisions = {r['id']: r['payload'] for r in evidence['decisions']}
    ledger_intents = {i['client_order_id']: i for i in replay['intents'].values()}
    orders_by_client = {o['intent']['client_order_id']: o for o in replay['orders'].values()}
    end = capture_end_ns or max(s['t'] for s in replay['states'])
    rows, mismatches = [], []
    for row in sorted(evidence['intents'], key=lambda r: r['payload']['created_at']):
        intent = row['payload']
        if intent.get('action') != 'ENTER':
            continue
        decision = decisions.get(intent['decision_id'])
        if decision is None:
            raise EvidenceError('DECISION_MISSING_' + intent['decision_id'])
        ledger_intent = ledger_intents.get(intent['intent_id'])
        order = orders_by_client.get(intent['intent_id'])
        base = dict(intent_id=intent['intent_id'], decision_id=intent['decision_id'], instrument_id=intent['instrument_id'],
                    asset_class='CRYPTO' if str(intent['instrument_id']).startswith('XA01:') else 'US_EQUITY',
                    side=intent.get('side'), direction=decision.get('direction'), created_at=intent['created_at'],
                    intent_state=row['state'], intent_reasons=intent.get('reason_codes') or [],
                    model_proposed_quantity=decision.get('model_proposal', {}).get('quantity'),
                    recorded_sizing=intent.get('sizing'), recorded_pretrade_approved=intent.get('pretrade_approved_quantity'))
        if not intent.get('sizing'):
            rows.append(dict(base, evaluation='NOT_SIZED_BEFORE_GATE', reason='Refused before the sizing step; size-independent'))
            continue
        instrument = (ledger_intent or {}).get('instrument')
        if instrument is None and base['asset_class'] == 'CRYPTO':
            rows.append(dict(base, evaluation='SIZING_INPUTS_UNAVAILABLE',
                             reason='No ledger intent: venue quantity rules for this pair were never persisted'))
            continue
        at = int(ledger_intent['created_time']) if ledger_intent else _ns(intent['created_at'])
        state = state_before(replay, at)
        inputs = dict(decision=decision, instrument=instrument, state=state, at_ns=at,
                      automation_policy=automation_policy, ledger_policy=ledger_policy)
        override, calibration = None, 'NOT_NEEDED'
        if ledger_intent is not None:
            recorded = _dec(ledger_intent['desired_quantity'])
            if size_intent(BASELINE_FRACTION, **inputs)['approved_quantity'] != recorded:
                override = calibrate_equity(recorded, **inputs) if state['positions'] else None
                calibration = 'CALIBRATED_TO_RECORDED_APPROVAL' if override is not None else 'IRREPRODUCIBLE'
                if override is None:
                    mismatches.append(dict(intent_id=intent['intent_id'], field='build22_approved', recorded=str(recorded),
                                           replayed=str(size_intent(BASELINE_FRACTION, **inputs)['approved_quantity']),
                                           open_positions=len(state['positions'])))
        sized = size_intent(fraction, equity_override=override, **inputs)
        equity = sized['equity_minor']
        nearby = {size_intent(fraction, equity_override=equity + delta, **inputs)['approved_quantity']
                  for delta in (-SENSITIVITY_MINOR, SENSITIVITY_MINOR)}
        recorded_qty = _dec(intent['sizing']['quantity'])
        if sized['automation_quantity'] != recorded_qty:
            mismatches.append(dict(intent_id=intent['intent_id'], field='automation_quantity', recorded=str(recorded_qty),
                                   replayed=str(sized['automation_quantity'])))
        bound = capacity_bound(order)
        submitted = sized['approved_quantity'] if order is not None else Decimal(0)
        supported, unverified = credited_fill(bound, submitted)
        rows.append(dict(
            base, evaluation='SIZED', at=_iso(at), equity_basis_minor=sized['equity_minor'], equity_proxy_minor=equity_minor(state),
            equity_calibration=calibration, open_positions_at_intent=len(state['positions']),
            # A fractional pair's quantity moves with any equity change; only a whole-share floor can flip.
            boundary_sensitive=(nearby != {sized['approved_quantity']}) if (instrument or {}).get('instrument_kind') != 'CRYPTO_PAIR' else None,
            automation_quantity=sized['automation_quantity'], automation_binding=sized['automation_binding'],
            automation_bounds=sized['automation_bounds'], approved_quantity=sized['approved_quantity'],
            build22_capped_by=sized['capped_by'], risk_decision=sized['risk_decision'], risk_reasons=sized['risk_reasons'],
            build22_price_minor=sized.get('build22_price_minor'), price_minor=sized['price_minor'],
            requested_notional_minor=notional_minor(sized['automation_quantity'], sized['price_minor'], instrument),
            approved_notional_minor=notional_minor(sized['approved_quantity'], sized['price_minor'], instrument),
            submitted_quantity=submitted, order_id=(order or {}).get('order_id'),
            baseline_order_state=(order or {}).get('state'), baseline_order_reasons=(order or {}).get('reason_codes') or [],
            baseline_submitted=(order or {}).get('submitted_quantity'),
            baseline_filled=str(sum((_dec(f['fill_quantity']) for f in (order or {}).get('fills', [])), Decimal(0))) if order else None,
            capacity_bound={k: _wire(v) for k, v in bound.items()}, supported_fill=supported, unverified_fill=unverified,
            instrument=instrument or {}))
    return _aggregate(evidence, replay, rows, mismatches, scenario_id=scenario_id, fraction=fraction, marks=marks,
                      end=end, ledger_policy=ledger_policy, automation_policy=automation_policy)


def _aggregate(evidence, replay, rows, mismatches, *, scenario_id, fraction, marks, end, ledger_policy, automation_policy):
    segments = {s['entry_order']: s for s in position_segments(replay)}
    adverse_bps = int(automation_policy['risk']['assumed_adverse_move_bps'])
    start = replay['states'][0]['t']
    timeline = defaultdict(list)  # basis -> [(t, signed notional delta)]
    pnl = dict(supported=Decimal(0), upper=Decimal(0))
    unrealized = dict(supported=Decimal(0), upper=Decimal(0))
    realized_curve = dict(supported=[], upper=[])
    borrow = dict(supported=Decimal(0), upper=Decimal(0))
    costs = dict(supported=Decimal(0), upper=Decimal(0))
    terms = ledger_policy['participation']
    stress = dict(supported=[], upper=[])
    coverage = Counter()
    sums = Counter()
    for row in rows:
        coverage[row.get('capacity_bound', {}).get('kind') or row['evaluation']] += 1
        if row['evaluation'] != 'SIZED':
            continue
        sums['requested'] += row['requested_notional_minor']
        sums['approved'] += row['approved_notional_minor']
        if row['order_id'] is None:
            continue
        instrument = row['instrument']
        sums['submitted'] += notional_minor(row['submitted_quantity'], row['price_minor'], instrument)
        seg = segments.get(row['order_id'])
        econ = _segment_economics(seg, marks) if seg else None
        admissible = row['capacity_bound']['kind'] != 'INADMISSIBLE_PRE_FILL_TRUTH'
        if admissible:
            sums['submitted_admissible'] += notional_minor(row['submitted_quantity'], row['price_minor'], instrument)
        for basis, qty in (('supported', row['supported_fill']), ('upper', row['supported_fill'] + row['unverified_fill'])):
            if not admissible or not qty or econ is None:
                continue
            entry_t = seg['entries'][0]['t']
            value = (Decimal(econ['per_unit_entry']) * qty).to_integral_value(rounding=ROUND_CEILING)
            sums[basis + '_filled'] += int(value)
            exit_t = econ['exit_t'] or end
            timeline[basis].append((entry_t, econ['side'] * value, row['instrument_id']))
            timeline[basis].append((exit_t, -econ['side'] * value, row['instrument_id']))
            stress[basis].append((entry_t, exit_t, value))
            fills = 1 + (1 if econ['exit_t'] else 0)  # one entry and one closing order per position in this stream
            costs[basis] += qty * terms['commission_minor_per_share'] * fills + terms['fee_minor_per_order'] * fills
            if econ['realized_per_unit'] is not None and not econ['open_at_capture']:
                gain = econ['realized_per_unit'] * qty
                pnl[basis] += gain
                realized_curve[basis].append((econ['exit_t'], gain))
            elif econ['unrealized_per_unit'] is not None:
                unrealized[basis] += econ['unrealized_per_unit'] * qty
            if econ['side'] < 0:
                nights = overnights(entry_t, exit_t)
                borrow[basis] += value * ledger_policy['short_borrow_fee_bps_per_year'] / 10_000 / 365 * nights
    nav = int(automation_policy['initial_capital_minor'])
    exposure = {basis: _exposure_stats(timeline[basis], start, end, nav, ledger_policy) for basis in ('supported', 'upper')}
    for basis in ('supported', 'upper'):
        exposure[basis]['loss_at_assumed_adverse_move_peak_minor'] = _peak_concurrent(stress[basis], adverse_bps)
        exposure[basis]['loss_at_10pct_gap_peak_minor'] = _peak_concurrent(stress[basis], STRESS_GAP_BPS)
    drawdown = {basis: _realized_drawdown(realized_curve[basis], nav) for basis in ('supported', 'upper')}
    submitted = sums['submitted_admissible']  # pre-fill-truth equity fills carry no liquidity evidence
    return dict(
        scenario_id=scenario_id, label=LABEL, trade_fraction_nav=str(fraction),
        reproduction=dict(mismatches=mismatches, reproduced=not mismatches),
        totals=dict(
            requested_notional_minor=sums['requested'], approved_notional_minor=sums['approved'],
            submitted_notional_minor=sums['submitted'], submitted_notional_admissible_minor=submitted,
            filled_notional_supported_minor=sums['supported_filled'], filled_notional_upper_unverified_minor=sums['upper_filled'],
            fill_rate_supported=(str((Decimal(sums['supported_filled']) / submitted).quantize(Decimal('0.0001'))) if submitted else None),
            realized_pnl_supported_minor=str(pnl['supported'].quantize(Decimal('0.01'))),
            realized_pnl_upper_unverified_minor=str(pnl['upper'].quantize(Decimal('0.01'))),
            unrealized_pnl_supported_minor=str(unrealized['supported'].quantize(Decimal('0.01'))),
            unrealized_pnl_upper_unverified_minor=str(unrealized['upper'].quantize(Decimal('0.01'))),
            commission_and_fees_supported_minor=int(costs['supported']), commission_and_fees_upper_unverified_minor=int(costs['upper']),
            borrow_estimate_supported_minor=str(borrow['supported'].quantize(Decimal('0.01'))),
            borrow_estimate_upper_unverified_minor=str(borrow['upper'].quantize(Decimal('0.01')))),
        exposure=exposure, realized_drawdown=drawdown, evidence_coverage=dict(coverage),
        rows=[{k: _wire(v) for k, v in r.items() if k != 'instrument'} for r in rows])


def _exposure_stats(events, start, end, nav, ledger_policy):
    """Cost-basis exposure path (historic marks are not persisted). Time-weighted over [start, end]."""
    positions, last_t = {}, start
    weighted_gross = Decimal(0)
    flat = Decimal(0)
    peaks = Counter()
    for t, delta, iid in sorted(events, key=lambda e: (e[0], e[1] > 0)):
        gross = sum(abs(v) for v in positions.values())
        weighted_gross += Decimal(gross) * (t - last_t)
        flat += (t - last_t) if not gross else 0
        last_t = t
        positions[iid] = positions.get(iid, Decimal(0)) + delta
        if not positions[iid]:
            positions.pop(iid)
        longs = sum(v for v in positions.values() if v > 0)
        shorts = -sum(v for v in positions.values() if v < 0)
        peaks['gross'] = max(peaks['gross'], longs + shorts)
        peaks['net'] = max(peaks['net'], abs(longs - shorts))
        peaks['long'] = max(peaks['long'], longs)
        peaks['short'] = max(peaks['short'], shorts)
        peaks['positions'] = max(peaks['positions'], len(positions))
    gross = sum(abs(v) for v in positions.values())
    weighted_gross += Decimal(gross) * (end - last_t)
    flat += (end - last_t) if not gross else 0
    span = Decimal(end - start)
    margin_bps = ledger_policy['short_initial_margin_bps']
    return dict(peak_gross_minor=int(peaks['gross']), peak_net_minor=int(peaks['net']), peak_long_minor=int(peaks['long']),
                peak_short_minor=int(peaks['short']), peak_concurrent_positions=int(peaks['positions']),
                peak_short_initial_margin_minor=int(Decimal(peaks['short']) * margin_bps / 10_000),
                peak_short_buying_power_reserve_minor=int(Decimal(peaks['short']) * (10_000 + margin_bps) / 10_000),
                time_weighted_gross_minor=int(weighted_gross / span) if span else 0,
                time_weighted_gross_pct_nav=str((weighted_gross / span / nav * 100).quantize(Decimal('0.0001'))) if span else None,
                peak_gross_pct_nav=str((Decimal(peaks['gross']) / nav * 100).quantize(Decimal('0.01'))),
                flat_time_fraction=str((flat / span).quantize(Decimal('0.0001'))) if span else None,
                window=dict(start=_iso(start), end=_iso(end)))


def _peak_concurrent(intervals, bps):
    points = sorted([(a, v) for a, b, v in intervals] + [(b, -v) for a, b, v in intervals], key=lambda p: (p[0], p[1] > 0))
    running = peak = Decimal(0)
    for _, v in points:
        running += v
        peak = max(peak, running)
    return int((peak * bps / 10_000).to_integral_value(rounding=ROUND_CEILING))


def _realized_drawdown(curve, nav):
    equity = peak = Decimal(nav)
    worst = Decimal(0)
    for _, gain in sorted(curve):
        equity += gain
        peak = max(peak, equity)
        worst = max(worst, peak - equity)
    return dict(max_realized_drawdown_minor=str(worst.quantize(Decimal('0.01'))), basis='REALIZED_ONLY_EXIT_TIMES',
                note='Intraday marks are not persisted; mark-to-market drawdown is unmeasured.')


# ---------------------------------------------------------------------------------------------------- specs/manifest
def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def scenario_spec(scenario_id, fraction, *, automation_policy, ledger_policy, source_revision, source_hashes, evidence_manifest):
    """The reproducible contract for one research scenario. Its hash names the exact inputs."""
    spec = dict(
        schema=SPEC_SCHEMA, scenario_id=scenario_id, label=LABEL, evaluation_version=EVALUATION_VERSION,
        baseline_policy_ref=dict(automation_policy_id=automation_policy['policy_id'],
                                 ledger_risk_policy_id=automation_policy['ledger_risk_policy_id'],
                                 build22_trade_fraction_nav=str(BASELINE_FRACTION)),
        allocation_rule=dict(parameter='ExecutionPolicyV1.trade_fraction_nav', value=str(fraction),
                             meaning='BUILD 22 target notional per entry = floor(equity x fraction), then every BUILD 22 cap'),
        nav_definition='PaperPortfolioSnapshotV1.equity_minor = cash + signed position value; replay marks = last fill price',
        position_sizing_formula='min(size_entry(owner policy, Paper-account caps), size_fixed_fraction_nav_with_caps) then '
                                'PreTradeRiskEngine.assess (gross, net, cash, short rules)',
        quantity_rounding='equity: whole shares, floor; crypto: venue quantity_step, floor; venue minimum enforced',
        unchanged_risk_constraints=dict(automation=automation_policy['risk'],
                                        paper_account={k: ledger_policy[k] for k in ('max_order_shares', 'max_position_shares', 'max_open_orders')},
                                        build22=dict(max_symbol_concentration_fraction=0.25, max_gross_exposure_fraction=1.0,
                                                     max_net_exposure_fraction=1.0)),
        portfolio_exposure_constraints=dict(max_aggregate_exposure_minor=automation_policy['risk']['max_aggregate_exposure_minor'],
                                            max_open_positions=automation_policy['risk']['max_open_positions'],
                                            max_overnight_exposure_minor=automation_policy['risk']['max_overnight_exposure_minor']),
        instrument_treatment=dict(US_EQUITY='whole shares; 100/order, 500/position', CRYPTO='USD caps $5,000 order/position; '
                                  'BUILD 22 price rounded up to ledger cents (assess_entry_risk)'),
        execution_assumptions=dict(model='simulation.bar_conservative@phase7.bar-conservative/1.1.0',
                                   participation=f"{ledger_policy['participation']['participation_cap_numerator']}/"
                                                 f"{ledger_policy['participation']['participation_cap_denominator']}",
                                   counterfactual='baseline outcome bounds single-bar capacity; no re-simulation; no impact'),
        data_requirements='captured ledger, automation intents, ENTER decisions, experiment terms; event-time order; '
                          'account state strictly before each intent',
        fee_assumptions=dict(commission_minor_per_share=ledger_policy['participation']['commission_minor_per_share'],
                             fee_minor_per_order=ledger_policy['participation']['fee_minor_per_order'],
                             short_borrow_fee_bps_per_year=ledger_policy['short_borrow_fee_bps_per_year']),
        slippage_assumptions='NOT_SEPARATELY_MODELED: fills at bar high (buy) / low (sell); size-independent price',
        source_revision=source_revision, sizing_source_sha256=source_hashes, evidence_manifest=evidence_manifest)
    spec['spec_sha256'] = hashlib.sha256(json.dumps(spec, sort_keys=True, default=str).encode()).hexdigest()
    return spec


def load_evidence(capture_path, experiment_path):
    capture = json.loads(Path(capture_path).read_text(encoding='utf-8'))
    experiment = json.loads(Path(experiment_path).read_text(encoding='utf-8'))
    for key in ('ledger', 'intents', 'decisions', 'policies'):
        if not capture.get(key):
            raise EvidenceError('CAPTURE_SECTION_MISSING_' + key.upper())
    marks = {m['instrument_id']: int(m['mark_minor']) for m in experiment.get('valuation', {}).get('marks', [])}
    end = int(experiment.get('valuation', {}).get('valuation_cutoff_ns') or 0) or None
    return dict(capture, experiment=experiment), marks, end


def main(argv=None):
    parser = argparse.ArgumentParser(description='Hypothetical sizing scenarios over a captured Paper decision stream.')
    parser.add_argument('--capture', required=True)
    parser.add_argument('--experiment', required=True)
    parser.add_argument('--out', required=True)
    parser.add_argument('--source-root', required=True, help='tree whose sizing sources are hashed (the serving copy)')
    parser.add_argument('--source-revision', required=True)
    args = parser.parse_args(argv)
    out = Path(args.out)
    if 'state-normal' in out.resolve().parts or (out.exists() and any(out.iterdir())):
        raise SystemExit('OUTPUT_MUST_BE_A_NEW_DIRECTORY_OUTSIDE_THE_SERVING_STATE')
    evidence, marks, end = load_evidence(args.capture, args.experiment)
    manifest = {Path(p).name: sha256_file(p) for p in (args.capture, args.experiment)}
    hashes = {rel: sha256_file(Path(args.source_root) / rel) for rel in SIZING_SOURCES}
    ledger_policy = ledger_policy_from_experiment(evidence['experiment'])
    automation_policy = evidence['policies'][0]['payload']
    out.mkdir(parents=True)
    results = []
    for scenario_id, fraction in GRID:
        spec = scenario_spec(scenario_id, fraction, automation_policy=automation_policy, ledger_policy=ledger_policy,
                             source_revision=args.source_revision, source_hashes=hashes, evidence_manifest=manifest)
        result = evaluate(evidence, scenario_id=scenario_id, fraction=fraction, marks=marks, capture_end_ns=end)
        result['spec_sha256'] = spec['spec_sha256']
        (out / f'{scenario_id}.spec.json').write_text(json.dumps(spec, indent=1, sort_keys=True, default=str), encoding='utf-8')
        (out / f'{scenario_id}.result.json').write_text(json.dumps(result, indent=1, sort_keys=True, default=str), encoding='utf-8')
        results.append(result)
    failed = [r['scenario_id'] for r in results if not r['reproduction']['reproduced']]
    summary = dict(label=LABEL, evaluation_version=EVALUATION_VERSION, scenarios=[r['scenario_id'] for r in results],
                   baseline_reproduced=not results[0]['reproduction']['mismatches'], reproduction_failures=failed,
                   files={p.name: sha256_file(p) for p in sorted(out.iterdir())})
    (out / 'MANIFEST.json').write_text(json.dumps(summary, indent=1, sort_keys=True), encoding='utf-8')
    print(json.dumps(summary, indent=1))
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
