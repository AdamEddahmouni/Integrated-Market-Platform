"""Research-only order persistence: the one-chance baseline versus bounded multi-event execution.

Founder decision 2 (2026-11-03). HYPOTHETICAL RESEARCH ONLY. No production path imports this module; it never
changes a Paper order, fill, ledger, policy or the active execution model, and a simulated fill is not evidence of
real market execution.

Models
- ``BASELINE``: the production ``BarConservativeSimulator`` itself (``phase7.bar-conservative/1.1.0``), one shared
  instance as the Paper ledger holds it, followed by the automation's immediate cancel of any remainder
  (``UNFILLED_REMAINDER``). One fill opportunity: the first event strictly after the order.
- ``PERSISTENT`` (``PERSISTENT_MODEL_VERSION``): the same pricing and participation rules, but the unfilled remainder
  stays working through later admissible events until it is filled, its time in force expires, the session closes,
  or an evidence condition cancels it. With time in force ``IOC`` it is the baseline (proven by test).

Liquidity accounting (no traded share is ever credited twice)
- An event's volume is the venue's cumulative day count. Each instrument's book credits, at each event, only the
  shares traded since the last event it credited. A fresh book (no credited event inside the trailing window) credits
  the production 60 s window volume instead, so a lone order's first event is the baseline's fill bar exactly.
- Capacity is floor(participation cap x credited volume), accumulated per instrument. An event offers only the
  increase of that floor, shared first-come by every working order on the instrument; what no order uses at that
  event is not banked for later.
- The baseline's per-bar windows overlap, so the production simulator can credit the same shares to two different
  bars (two orders a few seconds apart). That is a property of the baseline, reported here, not corrected.

Order terms are explicit (``order_terms``): submission time, side, quantity, MARKET only, time in force IOC / DAY /
GTD, an expiry, the regular-session close, an event-staleness bound and the provider generation at submission.

Unsupported, refused rather than invented: LIMIT and STOP orders (no queue-position model), any other time in force,
intrabar timing, market impact, borrow availability and real venue routing.
"""
from __future__ import annotations

import argparse
import copy
import json
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from pathlib import Path

from market_platform_foundation.canonical import canonical_bytes, sha256_bytes
from market_platform_foundation.execution.simulator import SIMULATOR_VERSION, BarConservativeSimulator
from market_platform_foundation.market_data.execution_event_buffer import (
    TRADED_VOLUME_WINDOW_NS,
    _cumulative_volume,
    _snapshot_price,
)

LABEL = 'HYPOTHETICAL_RESEARCH_FILL_MODEL_NOT_THE_ACTIVE_EXECUTION_MODEL'
PERSISTENT_MODEL_VERSION = 'research.persistent-l1-incremental-volume/1.0.0'
BASELINE_MODEL_VERSION = SIMULATOR_VERSION + '+unfilled-remainder-cancel'
STATE_SCHEMA = 'imp.fill-model-research-state/1'
SUPPORTED_ORDER_TYPES = ('MARKET',)
SUPPORTED_TIME_IN_FORCE = ('IOC', 'DAY', 'GTD')
TERMINAL = ('FILLED', 'CANCELLED', 'EXPIRED', 'REJECTED', 'UNRESOLVED')
LEDGER_SCALE = 100

# The scenarios compared in the report. Each is a research scenario, not a policy; every bound is written down here.
SCENARIOS = {
    'BASELINE': dict(model='BASELINE', time_in_force='IOC',
                     description='Production simulator: first post-intent event, then the remainder is cancelled.'),
    'ALT-A-PERSIST-DAY': dict(model='PERSISTENT', time_in_force='DAY', max_event_gap_ns=15_000_000_000,
                              description='Remainder works through later admissible events until the regular-session '
                                          'close (or the EOD flatten guard when given); cancelled if 15 s pass '
                                          'without an admissible event.'),
    'ALT-B-PERSIST-GTD-120S': dict(model='PERSISTENT', time_in_force='GTD', time_to_live_ns=120_000_000_000,
                                   max_event_gap_ns=15_000_000_000,
                                   description='Same mechanism, expiring 120 s after submission.'),
}


class UnsupportedAssumption(ValueError):
    """The comparison would need an execution assumption the platform has no evidence or contract for."""


def _dec(value):
    return Decimal(str(value))


def _wire(value):
    return format(value, 'f') if isinstance(value, Decimal) else value


def _fractional(instrument):
    return (instrument or {}).get('instrument_kind') == 'CRYPTO_PAIR'


def _floor_step(value, instrument):
    if not _fractional(instrument):
        return Decimal(int(value))
    step = _dec(instrument['quantity_step'])
    return ((value / step).to_integral_value(rounding=ROUND_FLOOR) * step).quantize(step)


def _lot(value, instrument):
    """A quantity in the instrument's own representation: whole units, or a multiple of the lot step at its exponent."""
    return _dec(value).quantize(_dec(instrument['quantity_step'])) if _fractional(instrument) else Decimal(int(_dec(value)))


def event_identity(event):
    body = {key: _wire(event.get(key)) for key in ('instrument_id', 'available_time', 'event_time', 'provider_generation',
                                                    'cumulative_volume', 'high', 'low')}
    return 'MEV-' + sha256_bytes(canonical_bytes(body))[:32]


def events_from_buffer(buffer, *, instrument_id, observation_time_ns, price_scale=100):
    """Research events from the production execution buffer: its own bars, plus the cumulative count behind each.

    The production bar (``bar``) is kept unchanged for the baseline. ``cumulative_volume`` is the venue count that
    bar's window volume was derived from, which is what lets later events credit only newly traded shares.
    """
    bars = iter(buffer.bars_for_execution(observation_time_ns=observation_time_ns, price_scale=price_scale,
                                          instrument_id=instrument_id))
    events = []
    # The same rows, in the same order, that bars_for_execution walks; it skips a row with no session price.
    for row in buffer._visible_events(observation_time_ns=observation_time_ns, instrument_id=instrument_id):  # noqa: SLF001
        payload = row.envelope.get('payload') if isinstance(row.envelope.get('payload'), dict) else {}
        if _snapshot_price(payload) is None:
            continue
        bar = next(bars)
        events.append(market_event(bar, cumulative_volume=_cumulative_volume(payload)))
    return events


def market_event(bar, *, cumulative_volume, quality=None, session='REGULAR'):
    payload = bar['bar_payload']
    event = dict(instrument_id=str(bar['instrument_id']), available_time=int(bar['available_time']),
                 event_time=int(bar.get('event_time') or bar['available_time']),
                 provider_generation=int(bar.get('provider_generation') or 0),
                 quality=quality or str(bar.get('quality') or payload.get('quality') or 'PASS'), session=session,
                 high=str(payload['high']), low=str(payload['low']), cumulative_volume=cumulative_volume,
                 window_volume=payload.get('volume'), window_ns=payload.get('volume_window_ns'), bar=bar)
    event['event_id'] = event_identity(event)
    return event


def order_terms(*, order_id, instrument, side, quantity, submitted_ns, session_close_ns, time_in_force,
                provider_generation, order_type='MARKET', expire_at_ns=None, time_to_live_ns=None,
                max_event_gap_ns=None, reference_price=None):
    """Validated, explicit terms of one research order. Anything the platform cannot model is refused."""
    if order_type not in SUPPORTED_ORDER_TYPES:
        raise UnsupportedAssumption('ORDER_TYPE_UNSUPPORTED:' + str(order_type))
    if time_in_force not in SUPPORTED_TIME_IN_FORCE:
        raise UnsupportedAssumption('TIME_IN_FORCE_UNSUPPORTED:' + str(time_in_force))
    if side not in ('BUY', 'SELL'):
        raise ValueError('ORDER_SIDE_INVALID')
    quantity = _lot(quantity, instrument)
    if quantity <= 0:
        raise ValueError('ORDER_QUANTITY_INVALID')
    expiry = session_close_ns
    if time_in_force == 'GTD':
        if expire_at_ns is None and time_to_live_ns is None:
            raise ValueError('GTD_EXPIRY_REQUIRED')
        expiry = min(session_close_ns, expire_at_ns if expire_at_ns is not None else submitted_ns + int(time_to_live_ns))
    if expiry <= submitted_ns:
        raise ValueError('ORDER_EXPIRES_BEFORE_SUBMISSION')
    return dict(order_id=str(order_id), instrument_id=str(instrument['instrument_id']), instrument=dict(instrument),
                side=side, quantity=_wire(quantity), order_type=order_type, time_in_force=time_in_force,
                submitted_ns=int(submitted_ns), expire_at_ns=int(expiry), session_close_ns=int(session_close_ns),
                max_event_gap_ns=None if max_event_gap_ns is None else int(max_event_gap_ns),
                provider_generation=int(provider_generation),
                reference_price=None if reference_price is None else str(reference_price))


class ResearchAccount:
    """Cash, positions, realized P&L and costs from research fills only. Never a Paper ledger."""

    def __init__(self, *, cash_minor, policy, state=None):
        self.policy = policy
        state = state or dict(cash_minor=str(cash_minor), positions={}, realized_pnl_minor='0', commission_minor='0',
                              fees_minor='0', applied=[])
        self.cash = _dec(state['cash_minor'])
        self.positions = {key: dict(quantity=_dec(v['quantity']), cost_minor=_dec(v['cost_minor']))
                          for key, v in state['positions'].items()}
        self.realized = _dec(state['realized_pnl_minor'])
        self.commission = _dec(state['commission_minor'])
        self.fees = _dec(state['fees_minor'])
        self.applied = list(state['applied'])

    def apply_fill(self, fill, *, first_fill_of_order):
        """Idempotent: a fill id already applied changes nothing and returns False."""
        if fill['fill_id'] in self.applied:
            return False
        quantity, price = _dec(fill['fill_quantity']), _dec(fill['price'])
        notional = quantity * price * LEDGER_SCALE
        signed = quantity if fill['side'] == 'BUY' else -quantity
        commission = (quantity * int(self.policy.get('commission_minor_per_share', 0))).to_integral_value(rounding=ROUND_CEILING)
        fee = Decimal(int(self.policy.get('fee_minor_per_order', 0))) if first_fill_of_order else Decimal(0)
        # Conservative cash: a purchase rounds its cost up, a sale rounds its proceeds down, to the ledger minor unit.
        cash_delta = -notional.to_integral_value(rounding=ROUND_CEILING) if signed > 0 else notional.to_integral_value(rounding=ROUND_FLOOR)
        self.cash += cash_delta - commission - fee
        self.commission += commission
        self.fees += fee
        position = self.positions.setdefault(fill['instrument_id'], dict(quantity=Decimal(0), cost_minor=Decimal(0)))
        held = position['quantity']
        if held and (held > 0) != (signed > 0):
            closing = min(abs(held), abs(signed))
            average = position['cost_minor'] / abs(held)
            # A long closed by a sale gains price - cost; a short covered by a purchase gains cost - price.
            gain = (price * LEDGER_SCALE - average) * closing if held > 0 else (average - price * LEDGER_SCALE) * closing
            self.realized += gain
            position['cost_minor'] -= average * closing
            held_after = held + signed
            if held_after and (held_after > 0) != (held > 0):  # reversal: the excess opens at this price
                position['cost_minor'] = abs(held_after) * price * LEDGER_SCALE
            position['quantity'] = held_after
        else:
            position['quantity'] = held + signed
            position['cost_minor'] += abs(signed) * price * LEDGER_SCALE
        if not position['quantity']:
            position['cost_minor'] = Decimal(0)
        self.applied.append(fill['fill_id'])
        return True

    def short_reserve_minor(self, marks):
        """The Paper buying-power reserve on shorts: proceeds held plus the initial margin, at the given marks."""
        bps = Decimal(10000 + int(self.policy.get('short_initial_margin_bps', 5000)))
        total = Decimal(0)
        for instrument_id, position in self.positions.items():
            if position['quantity'] < 0:
                total += abs(position['quantity']) * _dec(marks[instrument_id]) * LEDGER_SCALE * bps / 10000
        return total.to_integral_value(rounding=ROUND_CEILING)

    def state(self):
        return dict(cash_minor=_wire(self.cash), realized_pnl_minor=_wire(self.realized),
                    commission_minor=_wire(self.commission), fees_minor=_wire(self.fees), applied=list(self.applied),
                    positions={k: dict(quantity=_wire(v['quantity']), cost_minor=_wire(v['cost_minor']))
                               for k, v in sorted(self.positions.items())})


class PersistentOrderSimulator:
    """Bounded multi-event execution over admissible events, with per-instrument shared liquidity accounting."""

    def __init__(self, *, policy, cash_minor=10_000_000, window_ns=TRADED_VOLUME_WINDOW_NS, state=None):
        self.policy = policy
        self.numerator = int(policy['participation_cap_numerator'])
        self.denominator = int(policy['participation_cap_denominator'])
        self.window_ns = int(window_ns)
        state = copy.deepcopy(state) if state else dict(orders={}, books={}, seen_events=[], journal=[], account=None)
        if state.get('schema', STATE_SCHEMA) != STATE_SCHEMA:
            raise ValueError('RESEARCH_STATE_SCHEMA_UNSUPPORTED')
        self.orders = state['orders']
        self.books = state['books']
        self.seen_events = list(state['seen_events'])
        self._seen = set(self.seen_events)
        self.journal = state['journal']
        self.account = ResearchAccount(cash_minor=cash_minor, policy=policy, state=state['account'])

    # Persistence -------------------------------------------------------------------------------------------------
    def state(self):
        """Everything needed to resume after a restart, as plain JSON."""
        return json.loads(json.dumps(dict(schema=STATE_SCHEMA, orders=self.orders, books=self.books,
                                          seen_events=self.seen_events, journal=self.journal,
                                          account=self.account.state()), default=_wire))

    @classmethod
    def from_state(cls, state, *, policy, window_ns=TRADED_VOLUME_WINDOW_NS):
        return cls(policy=policy, window_ns=window_ns, state=state)

    # Orders ------------------------------------------------------------------------------------------------------
    def submit(self, terms):
        if terms['order_id'] in self.orders:
            return self.orders[terms['order_id']]  # idempotent: the same order id is one order
        order = dict(terms, state='WORKING', filled_quantity='0', remaining_quantity=terms['quantity'], fills=[],
                     events_used=0, events_skipped={}, activation_time=None, last_event_ns=None, terminal_reason=None,
                     terminal_time=None, capacity_offered='0')
        self.orders[terms['order_id']] = order
        self._journal('ORDER_ACCEPTED', order['order_id'], terms['submitted_ns'])
        return order

    def cancel(self, order_id, *, at_ns, reason='OPERATOR_CANCEL'):
        order = self.orders[order_id]
        if order['state'] not in TERMINAL:
            self._terminal(order, 'CANCELLED', reason, at_ns)
        return order

    def close_session(self, at_ns):
        """Every order whose expiry has passed by ``at_ns`` expires; nothing carries into the next session."""
        for order in self._working():
            if at_ns >= order['expire_at_ns']:
                tif = order['expire_at_ns'] < order['session_close_ns']
                self._terminal(order, 'EXPIRED', 'TIME_IN_FORCE_EXPIRED' if tif else 'SESSION_CLOSE', order['expire_at_ns'])

    def end_of_evidence(self, last_event_ns):
        """Orders still working when the evidence stops before their expiry are UNRESOLVED, never assumed expired."""
        self.close_session(last_event_ns)
        for order in self._working():
            order.update(state='UNRESOLVED', terminal_reason='EVIDENCE_ENDED_BEFORE_EXPIRY', terminal_time=int(last_event_ns))

    def _working(self, instrument_id=None):
        rows = [o for o in self.orders.values() if o['state'] not in TERMINAL
                and (instrument_id is None or o['instrument_id'] == instrument_id)]
        return sorted(rows, key=lambda o: (o['submitted_ns'], o['order_id']))

    def _terminal(self, order, state, reason, at_ns):
        order.update(state=state, terminal_reason=reason, terminal_time=int(at_ns))
        self._journal('ORDER_' + state, order['order_id'], at_ns, reason=reason)

    def _journal(self, kind, order_id, at_ns, **extra):
        entry = dict(kind=kind, order_id=order_id, at_ns=int(at_ns), **extra)
        entry['entry_id'] = 'RJ-' + sha256_bytes(canonical_bytes({k: _wire(v) for k, v in entry.items()}))[:32]
        if entry['entry_id'] not in {e['entry_id'] for e in self.journal}:
            self.journal.append(entry)

    # Events ------------------------------------------------------------------------------------------------------
    def on_event(self, event):
        """Apply one market event. A replayed event (same identity) changes nothing."""
        if event['event_id'] in self._seen:
            return dict(duplicate=True, fills=[])
        self.seen_events.append(event['event_id'])
        self._seen.add(event['event_id'])
        offered = self._credit(event)
        fills = []
        for order in self._working(event['instrument_id']):
            if int(event['available_time']) <= order['submitted_ns']:
                continue  # no look-ahead: only events strictly after the order exist for it
            fill, offered = self._evaluate(order, event, offered)
            if fill:
                fills.append(fill)
        return dict(duplicate=False, fills=fills)

    def _credit(self, event):
        """Shares newly credited to this instrument's book at this event, and the participation capacity they add."""
        book = self.books.setdefault(event['instrument_id'], dict(last_cumulative=None, last_time=None,
                                                                  credited='0', capacity='0'))
        instrument = self._instrument(event['instrument_id'])
        cumulative = event.get('cumulative_volume')
        last = book['last_cumulative']
        credit = Decimal(0)
        if cumulative is not None:
            cumulative = _dec(cumulative)
            if last is not None and cumulative < _dec(last):
                credit = Decimal(0)  # the count went down (a new day): no evidence at this event, the book restarts
            elif last is not None and int(event['available_time']) - int(book['last_time']) <= self.window_ns:
                credit = cumulative - _dec(last)
            elif event.get('window_volume') is not None:
                credit = _dec(event['window_volume'])  # a fresh book: the production trailing-window volume
            book.update(last_cumulative=_wire(cumulative), last_time=int(event['available_time']))
        credited = _dec(book['credited']) + credit
        capacity = _floor_step(credited * self.numerator / self.denominator, instrument)
        offered = max(capacity - _dec(book['capacity']), Decimal(0))
        book.update(credited=_wire(credited), capacity=_wire(capacity))
        return offered

    def _instrument(self, instrument_id):
        for order in self.orders.values():
            if order['instrument_id'] == instrument_id:
                return order['instrument']
        return {}

    def _skip(self, order, reason):
        order['events_skipped'][reason] = order['events_skipped'].get(reason, 0) + 1

    def _evaluate(self, order, event, offered):
        at = int(event['available_time'])
        if at >= order['session_close_ns']:
            self._terminal(order, 'EXPIRED', 'SESSION_CLOSE', at)
            return None, offered
        if at >= order['expire_at_ns']:
            self._terminal(order, 'EXPIRED', 'TIME_IN_FORCE_EXPIRED', at)
            return None, offered
        if int(event['provider_generation']) != order['provider_generation']:
            # A reconnect starts a new evidence series; the order is not carried across it.
            self._terminal(order, 'CANCELLED', 'SOURCE_GENERATION_CHANGED', at)
            return None, offered
        gap = order['max_event_gap_ns']
        if gap is not None and order['last_event_ns'] is not None and at - order['last_event_ns'] > gap:
            self._terminal(order, 'CANCELLED', 'EVIDENCE_STALE', at)
            return None, offered
        if event.get('quality') != 'PASS':
            self._skip(order, 'EVENT_QUALITY_NOT_PASS')
            return None, offered
        if event.get('session') != 'REGULAR':
            self._skip(order, 'EVENT_SESSION_NOT_ELIGIBLE')
            return None, offered
        instrument = order['instrument']
        try:
            price = _dec(event['high'] if order['side'] == 'BUY' else event['low'])
            valid = price.is_finite() and price > 0 and _dec(event['high']) >= _dec(event['low'])
            if valid and _fractional(instrument):
                valid = price % _dec(instrument['tick_size']) == 0
        except (ArithmeticError, ValueError):
            valid = False
        if not valid:
            self._skip(order, 'EVENT_PRICE_INVALID')
            return None, offered
        order['events_used'] += 1
        order['last_event_ns'] = at
        if order['activation_time'] is None:
            order['activation_time'] = at
        remaining = _dec(order['remaining_quantity'])
        fill_qty = min(remaining, offered)
        if _fractional(instrument) and fill_qty < remaining:
            step, minimum = _dec(instrument['quantity_step']), _dec(instrument['minimum_quantity'])
            if 0 < remaining - fill_qty < minimum:  # never strand a remainder below the venue minimum
                fill_qty = _lot(((remaining - minimum) / step).to_integral_value(rounding=ROUND_FLOOR) * step, instrument)
            if fill_qty < minimum:
                fill_qty = Decimal(0)
        order['capacity_offered'] = _wire(_dec(order['capacity_offered']) + offered)
        fill = None
        if fill_qty > 0:
            offered -= fill_qty
            body = dict(order_id=order['order_id'], event_id=event['event_id'], instrument_id=order['instrument_id'],
                        side=order['side'], fill_quantity=_wire(fill_qty if _fractional(instrument) else int(fill_qty)),
                        price=str(price), fill_time=at)
            fill = dict(body, fill_id='RF-' + sha256_bytes(canonical_bytes(body))[:32])
            first = not order['fills']
            if self.account.apply_fill(fill, first_fill_of_order=first):
                order['fills'].append(fill)
                filled = _dec(order['filled_quantity']) + fill_qty
                order.update(filled_quantity=_wire(_lot(filled, instrument)), remaining_quantity=_wire(_lot(remaining - fill_qty, instrument)))
                self._journal('FILL', order['order_id'], at, fill_id=fill['fill_id'])
        if _dec(order['remaining_quantity']) == 0:
            self._terminal(order, 'FILLED', 'FILLED', at)
        elif order['time_in_force'] == 'IOC':
            self._terminal(order, 'CANCELLED', 'UNFILLED_REMAINDER', at)
        return fill, offered


def run_baseline(events, orders, *, policy):
    """The production simulator, one shared instance, each order once, the remainder cancelled at its fill event."""
    simulator = BarConservativeSimulator(policy=dict(policy, execution_mode='INTERNAL_SIMULATION'))
    account = ResearchAccount(cash_minor=policy.get('initial_cash_minor', 10_000_000), policy=policy)
    results = []
    for terms in sorted(orders, key=lambda o: (o['submitted_ns'], o['order_id'])):
        bars = [e['bar'] for e in events if e['instrument_id'] == terms['instrument_id']]
        intent = dict(created_time=terms['submitted_ns'], direction='long' if terms['side'] == 'BUY' else 'short',
                      instrument_id=terms['instrument_id'], intent_id=terms['order_id'], instrument=terms['instrument'],
                      execution_mode='INTERNAL_SIMULATION', order_type='MARKET')
        order, fill = simulator.simulate(intent=intent, risk_decision=dict(decision='APPROVE', approved_quantity=terms['quantity']),
                                         bars=bars, **({'position_quantity': Decimal(0)} if _fractional(terms['instrument']) else {}))
        row = dict(terms, state=order['state'], filled_quantity='0', fills=[], events_used=0, events_skipped={},
                   activation_time=order.get('activation_time'), terminal_reason=(order.get('reason_codes') or [None])[0],
                   terminal_time=order.get('activation_time'), capacity_offered=(order.get('participation_evidence') or {}).get('eligible_quantity', '0'),
                   simulator_order_id=order['order_id'])
        if order.get('participation_evidence'):
            row['events_used'] = 1
        if fill:
            research_fill = dict(order_id=terms['order_id'], event_id=None, instrument_id=terms['instrument_id'], side=terms['side'],
                                 fill_quantity=fill['fill_quantity'],
                                 price=str(Decimal(fill['fill_price_minor']) / Decimal(int(terms['instrument'].get('price_scale', policy.get('price_scale', LEDGER_SCALE))))),
                                 fill_time=fill['fill_time'], fill_id=fill['fill_id'])
            account.apply_fill(research_fill, first_fill_of_order=True)
            row.update(fills=[research_fill], filled_quantity=fill['fill_quantity'])
            if order['state'] == 'PARTIALLY_FILLED':
                row.update(state='CANCELLED', terminal_reason='UNFILLED_REMAINDER')
        results.append(row)
    return results, account


def run_scenario(scenario_id, events, base_orders, *, policy, session_close_ns, guard_close_ns=None):
    """One scenario over the same events and the same submitted orders as every other scenario."""
    spec = SCENARIOS[scenario_id]
    close = guard_close_ns or session_close_ns
    orders = [order_terms(**dict(o, session_close_ns=close, time_in_force=spec['time_in_force'],
                                 time_to_live_ns=spec.get('time_to_live_ns'),
                                 max_event_gap_ns=spec.get('max_event_gap_ns'))) for o in base_orders]
    if spec['model'] == 'BASELINE':
        rows, account = run_baseline(events, orders, policy=policy)
    else:
        engine = PersistentOrderSimulator(policy=policy, cash_minor=policy.get('initial_cash_minor', 10_000_000))
        pending = sorted(orders, key=lambda o: (o['submitted_ns'], o['order_id']))
        for event in sorted(events, key=lambda e: (e['available_time'], e['event_time'], e['event_id'])):
            while pending and pending[0]['submitted_ns'] < event['available_time']:
                engine.submit(pending.pop(0))
            engine.on_event(event)
        for terms in pending:
            engine.submit(terms)
        last = max((int(e['available_time']) for e in events), default=0)
        if last >= close:
            engine.close_session(close)
        else:
            engine.end_of_evidence(last)
        rows, account = [engine.orders[o['order_id']] for o in orders], engine.account
    return dict(scenario_id=scenario_id, label=LABEL, spec=spec, orders=[metrics(r) for r in rows],
                summary=summary(rows, account, events))


def metrics(order):
    """The per-order measurements the comparison reports."""
    fills = order['fills']
    submitted, filled = _dec(order['quantity']), _dec(order['filled_quantity'])
    reference = _dec(order['reference_price']) if order.get('reference_price') else None
    notional = sum((_dec(f['fill_quantity']) * _dec(f['price']) for f in fills), Decimal(0))
    average = notional / filled if filled else None
    adverse = None
    if average is not None and reference is not None:
        adverse = (average - reference) if order['side'] == 'BUY' else (reference - average)
    first = fills[0]['fill_time'] if fills else None
    return dict(order_id=order['order_id'], instrument_id=order['instrument_id'], side=order['side'],
                time_in_force=order['time_in_force'], submitted_quantity=_wire(submitted), filled_quantity=_wire(filled),
                unfilled_quantity=_wire(submitted - filled), fill_count=len(fills), partial=0 < filled < submitted,
                events_used=order['events_used'], events_skipped=dict(order['events_skipped']),
                capacity_offered=order.get('capacity_offered'), state=order['state'], terminal_reason=order['terminal_reason'],
                seconds_to_first_fill=None if first is None else (first - order['submitted_ns']) / 1e9,
                seconds_to_terminal=None if order.get('terminal_time') is None else (order['terminal_time'] - order['submitted_ns']) / 1e9,
                filled_notional=_wire(notional), average_fill_price=None if average is None else _wire(average.quantize(Decimal('0.000001'))),
                adverse_slippage_per_unit=None if adverse is None else _wire(adverse.quantize(Decimal('0.000001'))),
                adverse_slippage_minor=None if adverse is None else _wire((adverse * filled * LEDGER_SCALE).quantize(Decimal('0.01'))))


def summary(rows, account, events):
    marks = {}
    for event in sorted(events, key=lambda e: e['available_time']):
        marks[event['instrument_id']] = event['bar']['bar_payload'].get('close') or event['high']
    measured = [metrics(r) for r in rows]
    exposure = {}
    for order in rows:
        for fill in order['fills']:
            exposure.setdefault(order['instrument_id'], []).append(fill['fill_time'])
    return dict(orders=len(rows), submitted_quantity=_wire(sum((_dec(m['submitted_quantity']) for m in measured), Decimal(0))),
                filled_quantity=_wire(sum((_dec(m['filled_quantity']) for m in measured), Decimal(0))),
                filled_notional=_wire(sum((_dec(m['filled_notional']) for m in measured), Decimal(0))),
                partial_fills=sum(1 for m in measured if m['partial']), fills=sum(m['fill_count'] for m in measured),
                events_used=sum(m['events_used'] for m in measured),
                terminal_reasons=_count(m['terminal_reason'] for m in measured),
                cash_minor=_wire(account.cash), realized_pnl_minor=_wire(account.realized),
                commission_minor=_wire(account.commission), fees_minor=_wire(account.fees),
                positions={k: _wire(v['quantity']) for k, v in sorted(account.positions.items()) if v['quantity']},
                short_reserve_minor=_wire(account.short_reserve_minor(marks)) if marks else '0',
                first_fill_by_instrument={k: min(v) for k, v in exposure.items()})


def _count(values):
    out = {}
    for value in values:
        out[str(value)] = out.get(str(value), 0) + 1
    return dict(sorted(out.items()))


def compare(events, base_orders, *, policy, session_close_ns, guard_close_ns=None, scenarios=tuple(SCENARIOS)):
    return dict(label=LABEL, baseline_model=BASELINE_MODEL_VERSION, persistent_model=PERSISTENT_MODEL_VERSION,
                scenarios={sid: run_scenario(sid, events, base_orders, policy=policy, session_close_ns=session_close_ns,
                                             guard_close_ns=guard_close_ns) for sid in scenarios})


def main(argv=None):
    parser = argparse.ArgumentParser(description='Compare the one-chance baseline with bounded persistent orders '
                                                 '(research only).')
    parser.add_argument('--input', required=True, help='JSON: {policy, events, orders, session_close_ns, guard_close_ns?}')
    parser.add_argument('--out', required=True, help='new output file outside the serving state')
    args = parser.parse_args(argv)
    out = Path(args.out)
    if 'state-normal' in out.resolve().parts or out.exists():
        raise SystemExit('OUTPUT_MUST_BE_A_NEW_FILE_OUTSIDE_THE_SERVING_STATE')
    data = json.loads(Path(args.input).read_text(encoding='utf-8'))
    result = compare(data['events'], data['orders'], policy=data['policy'], session_close_ns=data['session_close_ns'],
                     guard_close_ns=data.get('guard_close_ns'))
    out.write_text(json.dumps(result, indent=2, sort_keys=True, default=_wire), encoding='utf-8')
    print(json.dumps({sid: s['summary'] for sid, s in result['scenarios'].items()}, default=_wire)[:4000])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
