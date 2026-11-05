"""Immutable bounded action/candidate receipts on the existing local-state DB."""
from __future__ import annotations

import json
import threading

from .connection import CRITICAL_WRITE_RETRY_SECONDS
from .paths import persistence_enabled
from .startup import open_local_state


class ActionDecisionRepository:
    def __init__(self, connection=None):
        self.connection = connection
        self._memory = {}
        self.lock = threading.RLock()
        if connection is not None:
            with connection.transaction(retry_seconds=CRITICAL_WRITE_RETRY_SECONDS):
                connection.execute('CREATE TABLE IF NOT EXISTS action_decision_records (kind TEXT NOT NULL, id TEXT NOT NULL, instrument_id TEXT, decision_time TEXT, payload TEXT NOT NULL, PRIMARY KEY(kind,id))')
                connection.execute('CREATE INDEX IF NOT EXISTS action_decision_history ON action_decision_records(kind,instrument_id,decision_time)')
                # Additive: whole-day totals read one day's range instead of every decision ever recorded.
                connection.execute('CREATE INDEX IF NOT EXISTS action_decision_time ON action_decision_records(kind,decision_time)')

    def get(self, kind, identifier):
        with self.lock:
            if self.connection:
                row = self.connection.execute('SELECT payload FROM action_decision_records WHERE kind=? AND id=?', (kind,identifier)).fetchone()
                encoded = row[0] if row else None
            else:
                encoded = self._memory.get((kind,identifier))
            return json.loads(encoded) if encoded else None

    def put(self, kind, identifier, value):
        if kind not in ('candidate_run','decision'):
            raise ValueError('ACTION_RECORD_KIND_INVALID')
        encoded = json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)
        if len(encoded.encode('utf-8')) > (512000 if kind=='candidate_run' else 128000):
            raise ValueError('ACTION_RECORD_BOUND_EXCEEDED')
        with self.lock:
            def insert():
                previous = self.get(kind,identifier)
                if previous is not None:
                    if previous != value: raise ValueError('IMMUTABLE_ACTION_RECORD_COLLISION')
                    return
                if self.connection:
                    self.connection.execute('INSERT INTO action_decision_records VALUES (?,?,?,?,?)',
                        (kind,identifier,value.get('instrument_id'),value.get('decision_time'),encoded))
                else: self._memory[kind,identifier] = encoded
            if self.connection and not self.connection.in_transaction:
                with self.connection.transaction(retry_seconds=CRITICAL_WRITE_RETRY_SECONDS): insert()
            else: insert()

    def recent(self, kind, limit):
        """The newest records of one kind, newest first. Bounded read; nothing is modified."""
        if kind not in ('candidate_run','decision') or not isinstance(limit, int) or not 1 <= limit <= 200:
            raise ValueError('ACTION_RECORD_READ_INVALID')
        with self.lock:
            if self.connection:
                rows = self.connection.execute('SELECT payload FROM action_decision_records WHERE kind=? ORDER BY rowid DESC LIMIT ?', (kind,limit)).fetchall()
                return [json.loads(row[0]) for row in rows]
            return [json.loads(v) for (k,_),v in reversed(list(self._memory.items())) if k==kind][:limit]

    def evaluation_decisions(self, account_id, cutoff, *, limit=10001):
        """Bounded accounting read; compare instants, never ISO lexical spelling."""
        from datetime import datetime
        instant = lambda value: datetime.fromisoformat(value.replace('Z', '+00:00'))
        with self.lock:
            if self.connection:
                rows = self.connection.execute(
                    "SELECT payload FROM action_decision_records WHERE kind='decision' "
                    "AND json_extract(payload,'$.position.account_id')=? LIMIT ?",
                    (account_id, limit)).fetchall()
                values = [json.loads(r[0]) for r in rows]
            else:
                values = [json.loads(v) for (k, _), v in self._memory.items() if k == 'decision']
                values = [r for r in values if r['position']['account_id'] == account_id]
            if len(values) >= limit:
                raise ValueError('EVALUATION_ACCOUNT_SOURCE_BOUND_EXCEEDED')
            return sorted([r for r in values if instant(r['decision_time']) <= instant(cutoff)],
                          key=lambda r:(instant(r['decision_time']), r['decision_id']))

    def day_activity(self, start, end, *, limit=20000):
        """Decision totals in [start, end): states, blocker occurrences, model errors. Bounded indexed read.

        The lexical index range is padded a day each side; membership is then decided by instant."""
        from datetime import datetime, timedelta
        instant = lambda value: datetime.fromisoformat(value.replace('Z', '+00:00'))
        low, high = instant(start), instant(end)
        with self.lock:
            if self.connection:
                rows = self.connection.execute(
                    "SELECT decision_time,json_extract(payload,'$.action_state'),json_extract(payload,'$.blocker_codes'),"
                    "json_extract(payload,'$.model.error_message') FROM action_decision_records INDEXED BY action_decision_time "
                    "WHERE kind='decision' AND decision_time>=? AND decision_time<? LIMIT ?",
                    ((low - timedelta(days=1)).date().isoformat(), (high + timedelta(days=2)).date().isoformat(), limit)).fetchall()
            else:
                values = [json.loads(v) for (k, _), v in self._memory.items() if k == 'decision']
                rows = [(r['decision_time'], r['action_state'], json.dumps(r.get('blocker_codes') or []),
                         (r.get('model') or {}).get('error_message')) for r in values]
        if len(rows) >= limit:
            raise ValueError('ACTION_DAY_ACTIVITY_BOUND_EXCEEDED')
        states, blockers, errors, total = {}, {}, {}, 0
        for decided, state, codes, error in rows:
            if not decided or not low <= instant(decided) < high:
                continue
            total += 1
            states[state] = states.get(state, 0) + 1
            for code in json.loads(codes or '[]'):
                blockers[code] = blockers.get(code, 0) + 1
            if error:
                errors[error] = errors.get(error, 0) + 1
        return dict(decisions=total, by_state=states, blocker_occurrences=blockers, model_errors=errors,
                    window=dict(start=start, end=end), basis='ACTION_DECISION_TIME_INDEX')

    def history(self, instrument_id):
        with self.lock:
            if self.connection:
                rows = self.connection.execute('SELECT payload FROM action_decision_records WHERE kind=? AND instrument_id=? ORDER BY decision_time DESC, rowid DESC LIMIT 100', ('decision',instrument_id)).fetchall()
                return [json.loads(row[0]) for row in rows]
            return list(reversed([json.loads(v) for (k,_),v in self._memory.items() if k=='decision' and json.loads(v)['instrument_id']==instrument_id]))[:100]


_REPOSITORY = None
_KEY = None


def action_repository():
    global _REPOSITORY, _KEY
    local = open_local_state() if persistence_enabled() else None
    key = id(local.connection) if local else None
    if _REPOSITORY is None or key != _KEY:
        _REPOSITORY = ActionDecisionRepository(local.connection if local else None)
        _KEY = key
    return _REPOSITORY
