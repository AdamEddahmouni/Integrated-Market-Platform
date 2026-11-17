"""Complete Paper financial checkpoint before a release and exact comparison after it (Sprint 04, REL-7). Read-only.

  financial_checkpoint.py take    --database <state>\\imp-state.sqlite3 --account <id> --application <app> --out <file>
  financial_checkpoint.py compare --before <file> --after <file>

``take`` opens the store read-only and reads everything in one read transaction (one consistent snapshot, bounded
by the account's sessions): the sessions, every ``paper_events`` row with a hash chain over its stored bytes, the
idempotency index, the mark snapshot, the automation controller, its policy and intents, the automation event
high-water mark and the store's schema version. It then replays the events through the application's own restore
path (``local_state.startup.ledger_from_session``) and records the exact economic facts: the ledger (cash, cost
basis, realized P&L, commissions, fees, borrow fees), orders, fills and positions, all in the integer minor units
or exact strings the ledger itself uses. Nothing is rounded and nothing is recomputed from current market data.

``compare`` decides one of:

* ``EXACT`` - the same events byte for byte and the same economic facts;
* ``EXPLAINED_DERIVED_DIFFERENCE`` - identical events and ledger facts, and only mark-derived valuation changed,
  together with the stored mark snapshot it is derived from;
* ``INCOMPLETE_EVIDENCE`` - either checkpoint could not establish its facts;
* ``MISSING_FINANCIAL_EVENTS`` - events present before are gone;
* ``CONFLICTING_ACCOUNT_STATE`` - another account, session, policy or arming, or stored events rewritten;
* ``UNEXPECTED_FINANCIAL_DIFFERENCE`` - anything else: events appended while the account was meant to be quiesced,
  a changed idempotency index or intent, or the same events replaying to different money.

Only the first two let a release continue. A mismatch is never repaired here: nothing is reset, deleted or rewritten.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from contextlib import closing
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

SCHEMA = 'imp-financial-checkpoint/1'
ACCEPTABLE = frozenset({'EXACT', 'EXPLAINED_DERIVED_DIFFERENCE'})
# intelligence/inference/paper_automation.py IntentState: SUBMITTED already produced its order (terminal); BLOCKED,
# DEFERRED and FAILED ended without one. CREATED and PREVIEWED may still produce an order. Any other state is unknown
# here and counts as unresolved (fail closed).
RESOLVED_INTENT_STATES = frozenset({'SUBMITTED', 'BLOCKED', 'DEFERRED', 'FAILED'})
UNRESOLVED_INTENT_STATES = frozenset({'CREATED', 'PREVIEWED'})
# paper/contracts.py ORDER_LIFECYCLE_TERMINAL_STATES: an order in any other state (CREATED, SUBMITTED, WORKING,
# CANCEL_PENDING, ... or a state unknown here) may still fill, so it is not flat (fail closed).
TERMINAL_ORDER_STATES = frozenset({'FILLED', 'CANCELLED', 'REJECTED', 'EXPIRED', 'RISK_REJECTED'})
# Controller payload keys that change on every heartbeat or lease renewal, not with the account.
_CONTROLLER_VOLATILE = frozenset({'updated_at', 'updated_epoch', 'heartbeat', 'heartbeat_epoch', 'lease', 'lease_until',
                                  'owner_id', 'liveness', 'last_cycle', 'last_cycle_at', 'last_cycle_epoch', 'worker'})
_EVENT_COLUMNS = ('event_id', 'session_id', 'event_type', 'event_time', 'available_time', 'correlation_id', 'payload_json',
                  'schema_version', 'sequence')


def _sha(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), default=str).encode('utf-8')).hexdigest()


def _table(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def _economic_facts(session: dict[str, Any], events: list[dict[str, Any]], idempotency: dict[str, str],
                    snapshot: dict[str, Any] | None) -> dict[str, Any]:
    """Replay through the application's restore code, with its store opener pointed at the snapshot just read."""
    from market_platform_foundation.local_state import startup

    class _Snapshot:
        def load_snapshot(self, session_id: str) -> dict[str, Any] | None:
            return snapshot if session_id == session['session_id'] else None

    original = startup.open_local_state
    startup.open_local_state = lambda **_: _Snapshot()  # never the live store, never a write
    try:
        ledger = startup.ledger_from_session(dict(session), events, dict(idempotency))
    finally:
        startup.open_local_state = original
    valuation = ledger.project_valuation()
    return {
        'ledger': ledger._project_ledger(),
        'orders': [{k: o.get(k) for k in ('order_id', 'intent_id', 'state', 'quantity', 'cumulative_filled_quantity',
                                          'working_remaining')} for o in ledger.project_orders()],
        'fills': [{k: f.get(k) for k in ('fill_id', 'order_id', 'instrument_id', 'direction', 'fill_quantity', 'fill_price_minor',
                                         'fill_time', 'commission_minor', 'fees_minor')} for f in ledger.project_fills()],
        'positions': [{k: p.get(k) for k in ('instrument_id', 'quantity', 'cost_basis_minor', 'realized_pnl_minor')}
                      for p in ledger.project_positions()],
        'derived': {
            'valuation': {k: valuation.get(k) for k in ('cash_minor', 'equity_minor', 'realized_pnl_minor', 'unrealized_pnl_minor',
                                                        'total_commission_minor', 'total_fees_minor', 'total_borrow_fees_minor')},
            'position_values': [{k: p.get(k) for k in ('instrument_id', 'market_value_minor', 'unrealized_pnl_minor')}
                                for p in ledger.project_positions()],
        },
    }


def take(database: Path, account_id: str, *, replay: bool = True) -> dict[str, Any]:
    """One read-only, consistent checkpoint of the account. ``status`` is COMPLETE or INCOMPLETE with ``problems``."""
    database = Path(database)
    problems: list[str] = []
    result: dict[str, Any] = {'schema': SCHEMA, 'account_id': account_id, 'database': str(database), 'sessions': {}}
    with closing(sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True, timeout=30)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute('BEGIN')  # every read below sees the same committed state
        try:
            if not _table(conn, 'schema_meta') or not _table(conn, 'paper_sessions') or not _table(conn, 'paper_events'):
                return {**result, 'status': 'INCOMPLETE', 'problems': ['PAPER_TABLES_MISSING']}
            result['store_schema_version'] = conn.execute('SELECT MAX(schema_version) FROM schema_meta').fetchone()[0]
            sessions = [dict(row) for row in conn.execute(
                'SELECT * FROM paper_sessions WHERE paper_account_id=? ORDER BY created_at, session_id', (account_id,))]
            if not sessions:
                problems.append('NO_SESSION_FOR_ACCOUNT')
            open_sessions = [s for s in sessions if s.get('status') == 'OPEN']
            if len(open_sessions) != 1:
                problems.append(f'OPEN_SESSIONS_{len(open_sessions)}')
            raw: dict[str, tuple[dict[str, Any], list[dict[str, Any]], dict[str, str], dict[str, Any] | None]] = {}
            for session in sessions:
                sid = session['session_id']
                rows = conn.execute(f"SELECT {', '.join(_EVENT_COLUMNS)} FROM paper_events WHERE session_id=? ORDER BY sequence",
                                    (sid,)).fetchall()
                chain, link, types = [], '0' * 64, {}
                for index, row in enumerate(rows):
                    link = hashlib.sha256((link + json.dumps([row[c] for c in _EVENT_COLUMNS], separators=(',', ':'))).encode('utf-8')).hexdigest()
                    chain.append(link)
                    types[row['event_type']] = types.get(row['event_type'], 0) + 1
                    if index and row['sequence'] != rows[index - 1]['sequence'] + 1:
                        problems.append(f'SEQUENCE_GAP:{sid}:{rows[index - 1]["sequence"]}->{row["sequence"]}')
                idempotency = {str(r['idempotency_key']): str(r['order_id']) for r in conn.execute(
                    'SELECT idempotency_key, order_id FROM paper_idempotency WHERE session_id=? ORDER BY idempotency_key', (sid,))} \
                    if _table(conn, 'paper_idempotency') else {}
                snap_row = conn.execute('SELECT last_event_sequence, projection_hash, projection_json FROM paper_snapshots WHERE session_id=?',
                                        (sid,)).fetchone() if _table(conn, 'paper_snapshots') else None
                snapshot = json.loads(snap_row['projection_json']) if snap_row is not None else None
                result['sessions'][sid] = {
                    'status': session.get('status'), 'created_at': session.get('created_at'),
                    'starting_cash_minor': session.get('starting_cash_minor'),
                    'configuration_hash': session.get('configuration_hash'), 'execution_mode': session.get('execution_mode'),
                    'session_row_sha256': _sha(session),
                    'events': {'count': len(rows), 'first_sequence': rows[0]['sequence'] if rows else None,
                               'last_sequence': rows[-1]['sequence'] if rows else None, 'chain': chain,
                               'head': chain[-1] if chain else None, 'types': types,
                               'event_ids_sha256': _sha([r['event_id'] for r in rows])},
                    'idempotency': {'count': len(idempotency), 'sha256': _sha(sorted(idempotency.items()))},
                    'snapshot': None if snap_row is None else {'last_event_sequence': snap_row['last_event_sequence'],
                                                               'projection_hash': snap_row['projection_hash']},
                }
                events = []
                for row in rows:
                    event = {c: row[c] for c in _EVENT_COLUMNS if c != 'payload_json'}
                    event['payload'] = json.loads(row['payload_json'])
                    events.append(event)
                raw[sid] = (session, events, idempotency, snapshot)
            controller = conn.execute('SELECT payload FROM paper_automation_controllers WHERE account_id=?', (account_id,)).fetchone() \
                if _table(conn, 'paper_automation_controllers') else None
            payload = json.loads(controller['payload']) if controller is not None else None
            if payload is None:
                problems.append('NO_AUTOMATION_CONTROLLER')
                result['controller'] = None
            else:
                stable = {k: v for k, v in payload.items() if k not in _CONTROLLER_VOLATILE}
                result['controller'] = {'policy_id': payload.get('policy_id'), 'desired_state': payload.get('desired_state'),
                                        'status': payload.get('status'), 'armed': payload.get('armed'),
                                        'arming_id': (payload.get('arming') or {}).get('arming_id'),
                                        'emergency': payload.get('emergency'), 'stable_sha256': _sha(stable)}
                policy = conn.execute('SELECT payload FROM paper_automation_policies WHERE policy_id=?',
                                      (payload.get('policy_id'),)).fetchone() if _table(conn, 'paper_automation_policies') else None
                result['policy'] = None if policy is None else {'policy_id': payload.get('policy_id'),
                                                                'payload_sha256': hashlib.sha256(policy['payload'].encode('utf-8')).hexdigest()}
                if policy is None:
                    problems.append('ACTIVE_POLICY_ROW_MISSING')
            intents = [dict(r) for r in conn.execute(
                'SELECT intent_id, decision_id, state FROM paper_automation_intents WHERE account_id=? ORDER BY intent_id', (account_id,))] \
                if _table(conn, 'paper_automation_intents') else []
            states: dict[str, int] = {}
            for intent in intents:
                states[intent['state']] = states.get(intent['state'], 0) + 1
            result['intents'] = {'count': len(intents), 'states': states, 'sha256': _sha(intents),
                                 'unresolved': [i['intent_id'] for i in intents if i['state'] not in RESOLVED_INTENT_STATES]}
            if _table(conn, 'paper_automation_events'):
                count, high = conn.execute('SELECT COUNT(*), MAX(sequence) FROM paper_automation_events WHERE account_id=?',
                                           (account_id,)).fetchone()
                result['automation_events'] = {'count': count, 'high_water': high}
            else:
                result['automation_events'] = {'count': 0, 'high_water': None}
        finally:
            conn.execute('COMMIT')
    if replay:
        for sid, (session, events, idempotency, snapshot) in raw.items():
            try:
                facts = _economic_facts(session, events, idempotency, snapshot)
            except Exception as exc:  # noqa: BLE001 - a replay that fails is missing evidence, never a pass
                problems.append(f'REPLAY_FAILED:{sid}:{type(exc).__name__}')
                continue
            result['sessions'][sid]['economic'] = facts
            result['sessions'][sid]['economic_sha256'] = _sha({k: v for k, v in facts.items() if k != 'derived'})
            result['sessions'][sid]['derived_sha256'] = _sha(facts['derived'])
    else:
        problems.append('REPLAY_NOT_RUN')
    result['status'] = 'INCOMPLETE' if problems else 'COMPLETE'
    result['problems'] = problems
    result['checkpoint_sha256'] = _sha({k: v for k, v in result.items() if k != 'checkpoint_sha256'})
    return result


def flat_problems(checkpoint: dict[str, Any]) -> list[str]:
    """Why the account is not flat under the existing release rule: positions, working orders, unresolved intents."""
    problems = []
    for sid, session in checkpoint.get('sessions', {}).items():
        if session.get('status') != 'OPEN':
            continue
        facts = session.get('economic')
        if facts is None:
            problems.append(f'FLATNESS_UNKNOWN:{sid}')
            continue
        open_positions = [p['instrument_id'] for p in facts['positions'] if _nonzero(p.get('quantity'))]
        if open_positions:
            problems.append(f'OPEN_POSITIONS:{",".join(sorted(map(str, open_positions)))}')
        working = [o['order_id'] for o in facts['orders'] if o.get('state') not in TERMINAL_ORDER_STATES]
        if working:
            problems.append(f'WORKING_ORDERS:{len(working)}')
    unresolved = (checkpoint.get('intents') or {}).get('unresolved') or []
    if unresolved:
        problems.append(f'UNRESOLVED_INTENTS:{len(unresolved)}')
    return problems


def _nonzero(quantity: Any) -> bool:
    """Exact: integer shares or the ledger's decimal strings; an unreadable quantity counts as open."""
    try:
        return Decimal(str(quantity)) != 0
    except (InvalidOperation, ValueError):
        return True


def compare(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Classify the difference between a pre-release and a post-recovery checkpoint of the same account."""
    findings: list[dict[str, Any]] = []

    def found(classification: str, what: str, **detail: Any) -> None:
        findings.append({'classification': classification, 'what': what, **detail})

    for label, checkpoint in (('before', before), ('after', after)):
        if checkpoint.get('schema') != SCHEMA or checkpoint.get('status') != 'COMPLETE':
            found('INCOMPLETE_EVIDENCE', f'{label.upper()}_CHECKPOINT_INCOMPLETE', problems=checkpoint.get('problems'))
    if findings:
        return _verdict(findings)
    if before['account_id'] != after['account_id']:
        found('CONFLICTING_ACCOUNT_STATE', 'ACCOUNT_CHANGED')
    if set(before['sessions']) - set(after['sessions']):
        found('MISSING_FINANCIAL_EVENTS', 'SESSIONS_MISSING', sessions=sorted(set(before['sessions']) - set(after['sessions'])))
    if set(after['sessions']) - set(before['sessions']):
        found('UNEXPECTED_FINANCIAL_DIFFERENCE', 'SESSIONS_ADDED', sessions=sorted(set(after['sessions']) - set(before['sessions'])))
    derived_only = []
    for sid in sorted(set(before['sessions']) & set(after['sessions'])):
        b, a = before['sessions'][sid], after['sessions'][sid]
        if b['session_row_sha256'] != a['session_row_sha256']:
            found('CONFLICTING_ACCOUNT_STATE', 'SESSION_ROW_CHANGED', session=sid)
        bc, ac = b['events']['chain'], a['events']['chain']
        if len(ac) < len(bc):
            found('MISSING_FINANCIAL_EVENTS', 'EVENTS_MISSING', session=sid, before=len(bc), after=len(ac))
        elif ac[:len(bc)] != bc:
            first = next(i for i, (x, y) in enumerate(zip(bc, ac)) if x != y)
            found('CONFLICTING_ACCOUNT_STATE', 'STORED_EVENTS_REWRITTEN', session=sid, first_index=first)
        elif len(ac) > len(bc):
            found('UNEXPECTED_FINANCIAL_DIFFERENCE', 'EVENTS_APPENDED_WHILE_QUIESCED', session=sid, appended=len(ac) - len(bc))
        if b['idempotency'] != a['idempotency']:
            found('UNEXPECTED_FINANCIAL_DIFFERENCE', 'IDEMPOTENCY_INDEX_CHANGED', session=sid)
        if b.get('economic_sha256') != a.get('economic_sha256') and bc == ac:
            found('UNEXPECTED_FINANCIAL_DIFFERENCE', 'SAME_EVENTS_DIFFERENT_ECONOMICS', session=sid,
                  fields=_differing(b.get('economic'), a.get('economic')))
        if b.get('derived_sha256') != a.get('derived_sha256'):
            if b['snapshot'] != a['snapshot'] and b.get('economic_sha256') == a.get('economic_sha256') and bc == ac:
                derived_only.append(sid)
            elif bc == ac and b.get('economic_sha256') == a.get('economic_sha256'):
                found('UNEXPECTED_FINANCIAL_DIFFERENCE', 'VALUATION_CHANGED_WITHOUT_ITS_INPUTS', session=sid)
    bc, ac = before.get('controller') or {}, after.get('controller') or {}
    for key in ('policy_id', 'arming_id', 'armed', 'emergency'):
        if bc.get(key) != ac.get(key):
            found('CONFLICTING_ACCOUNT_STATE', f'CONTROLLER_{key.upper()}_CHANGED', before=bc.get(key), after=ac.get(key))
    if before.get('policy') != after.get('policy'):
        found('CONFLICTING_ACCOUNT_STATE', 'POLICY_CHANGED')
    if before['intents']['sha256'] != after['intents']['sha256']:
        found('UNEXPECTED_FINANCIAL_DIFFERENCE', 'INTENTS_CHANGED', before=before['intents']['states'], after=after['intents']['states'])
    be, ae = before['automation_events'], after['automation_events']
    if (ae['count'] or 0) < (be['count'] or 0) or ((be['high_water'] or 0) > (ae['high_water'] or 0)):
        found('CONFLICTING_ACCOUNT_STATE', 'AUTOMATION_EVENTS_REMOVED', before=be, after=ae)
    verdict = _verdict(findings)
    if verdict['classification'] == 'EXACT' and derived_only:
        verdict.update(classification='EXPLAINED_DERIVED_DIFFERENCE', acceptable=True,
                       explanation='MARK_SNAPSHOT_CHANGED_LEDGER_IDENTICAL', sessions=derived_only)
    verdict['non_financial_advance'] = {'automation_events_appended': (ae['count'] or 0) - (be['count'] or 0)}
    return verdict


_SEVERITY = ('INCOMPLETE_EVIDENCE', 'MISSING_FINANCIAL_EVENTS', 'CONFLICTING_ACCOUNT_STATE', 'UNEXPECTED_FINANCIAL_DIFFERENCE')


def _verdict(findings: list[dict[str, Any]]) -> dict[str, Any]:
    present = {f['classification'] for f in findings}
    classification = next((c for c in _SEVERITY if c in present), 'EXACT')
    return {'classification': classification, 'acceptable': classification in ACCEPTABLE, 'findings': findings}


def _differing(before: Any, after: Any) -> list[str]:
    if not isinstance(before, dict) or not isinstance(after, dict):
        return ['economic']
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=('take', 'compare'))
    parser.add_argument('--database', type=Path)
    parser.add_argument('--account')
    parser.add_argument('--application', type=Path, help='the tree whose restore code replays the events')
    parser.add_argument('--site-packages', type=Path, help="the application's third-party packages")
    parser.add_argument('--out', type=Path)
    parser.add_argument('--before', type=Path)
    parser.add_argument('--after', type=Path)
    args = parser.parse_args(argv)
    if args.command == 'take':
        if not (args.database and args.account and args.application and args.out):
            raise SystemExit('TAKE_NEEDS_DATABASE_ACCOUNT_APPLICATION_OUT')
        application = args.application.resolve()
        sys.path[:0] = [str(application / 'src'), str(application)] + ([str(args.site_packages)] if args.site_packages else [])
        checkpoint = take(args.database, args.account)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(checkpoint, indent=1, sort_keys=True, default=str), encoding='utf-8')
        print(json.dumps({'status': checkpoint['status'], 'problems': checkpoint['problems'],
                          'checkpoint_sha256': checkpoint['checkpoint_sha256'], 'flat_problems': flat_problems(checkpoint)}))
        return 0 if checkpoint['status'] == 'COMPLETE' else 1
    if not (args.before and args.after):
        raise SystemExit('COMPARE_NEEDS_BEFORE_AND_AFTER')
    verdict = compare(*(json.loads(p.read_text(encoding='utf-8')) for p in (args.before, args.after)))
    print(json.dumps(verdict, indent=1, sort_keys=True, default=str))
    return 0 if verdict['acceptable'] else 1


if __name__ == '__main__':
    sys.exit(main())
