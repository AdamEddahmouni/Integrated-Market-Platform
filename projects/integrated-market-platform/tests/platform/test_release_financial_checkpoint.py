"""Sprint 04 REL-7: the complete financial checkpoint and its exact comparison. Disposable stores written by the
application's own persistence; the historical fixture is read from captured JSON, never from a live store."""
from __future__ import annotations

import copy
import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing, contextmanager
from pathlib import Path
from unittest import mock

from market_platform_foundation.local_state import startup
from market_platform_foundation.local_state.connection import LocalStateConnection
from market_platform_foundation.local_state.paper_automation import PaperAutomationRepository
from market_platform_foundation.local_state.repository import LocalStateRepository
from market_platform_foundation.local_state.startup import session_record_from_ledger
from market_platform_foundation.paper.contracts import build_instrument_ref
from market_platform_foundation.paper.ledger import PaperExecutionLedger
from tests.trading_correctness.test_paper_short_selling import _ledger, _mark, _Orders
from tools.release_candidate import financial_checkpoint as F

POLICY, ARMING = 'PAP-S04-SYNTHETIC', 'ARM-S04-SYNTHETIC'
CAPTURE = Path('D:/IMP/market-day-20261104/readiness/evidence')
ROUND_TRIP = (('AAA', 'BUY', 60, '50.00'), ('AAA', 'SELL', 60, '51.00'), ('BBB', 'SELL', 100, '20.00'), ('BBB', 'BUY', 100, '19.50'))
OPEN_BOOK = (('AAA', 'BUY', 60, '50.00'), ('AAA', 'SELL', 20, '52.00'), ('BBB', 'SELL', 100, '20.00'), ('BBB', 'BUY', 30, '19.00'))


def sha_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def automate(connection, account):
    """The controller, policy, one submitted intent and one event, through the automation repository."""
    automation = PaperAutomationRepository(connection)
    automation.put_policy({'policy_id': POLICY, 'account_id': account, 'synthetic': True}, now=1.0)
    automation.save_controller({'account_id': account, 'policy_id': POLICY, 'desired_state': 'STOPPED',
                                'arming': {'arming_id': ARMING, 'policy_id': POLICY}, 'emergency': None,
                                'updated_at': 'volatile', 'updated_epoch': 1.0})
    automation.put_intent({'intent_id': 'I-1', 'account_id': account, 'decision_id': 'D-1', 'state': 'SUBMITTED'}, now=2.0)
    automation.append_event(account, 'STOPPED', {'by': 'test'}, now=3.0)


class Store:
    """A disposable state store holding one Paper account, written the way the platform writes it."""

    def __init__(self, path: Path, trades=ROUND_TRIP, *, marks=None):
        self.path = path
        self.ledger = ledger = _ledger()
        self.account = ledger.paper_account_id
        with self.open() as (connection, repo):
            repo.persist_paper_events(session=session_record_from_ledger(ledger), events=ledger.events, idempotency_index={})
            ledger.persist_sink = lambda current, events: repo.persist_paper_events(
                session=session_record_from_ledger(current), events=events, idempotency_index=current.idempotency_index)
            orders = _Orders(ledger)
            for instrument, side, quantity, price in trades:
                orders.submit(instrument, side, quantity, price)
            for instrument, mark in (marks or {}).items():
                _mark(ledger, instrument, mark)
            with mock.patch.object(startup, 'open_local_state', return_value=repo):
                startup.persist_ledger(ledger)
            automate(connection, self.account)
        ledger.persist_sink = None

    @contextmanager
    def open(self):
        with LocalStateConnection(self.path, verify=False) as connection:
            yield connection, LocalStateRepository(connection)

    def sql(self, statement, *args):
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute(statement, args)
            conn.commit()

    def take(self):
        return F.take(self.path, self.account)


class CheckpointCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def store(self, name='state.sqlite3', **kwargs) -> Store:
        return Store(self.root / name, **kwargs)


class CheckpointTests(CheckpointCase):
    def test_a_flat_account_checkpoint_is_complete_exact_and_read_only(self):
        store = self.store()
        before_bytes = sha_file(store.path)
        first, second = store.take(), store.take()
        self.assertEqual((first['status'], first['problems']), ('COMPLETE', []))
        self.assertEqual(sha_file(store.path), before_bytes)
        self.assertEqual(F.flat_problems(first), [])
        verdict = F.compare(first, second)
        self.assertEqual((verdict['classification'], verdict['acceptable'], verdict['findings']), ('EXACT', True, []))
        session = first['sessions'][store.ledger.session_id]
        self.assertEqual(session['economic']['ledger'], json.loads(json.dumps(store.ledger._project_ledger(), default=str)))
        self.assertEqual(session['events']['count'], len(store.ledger.events))
        self.assertEqual(first['controller']['policy_id'], POLICY)
        self.assertEqual(first['intents']['states'], {'SUBMITTED': 1})
        self.assertIsInstance(session['economic']['ledger']['cash_minor'], int)  # exact minor units, never floats

    def test_flatness_names_open_positions_working_orders_and_unresolved_intents(self):
        store = self.store(trades=OPEN_BOOK)
        problems = F.flat_problems(store.take())
        self.assertIn('OPEN_POSITIONS:AAA,BBB', problems)
        with store.open() as (connection, _):
            PaperAutomationRepository(connection).put_intent(
                {'intent_id': 'I-2', 'account_id': store.account, 'decision_id': 'D-2', 'state': 'PREVIEWED'}, now=4.0)
        self.assertIn('UNRESOLVED_INTENTS:1', F.flat_problems(store.take()))
        checkpoint = store.take()
        checkpoint['sessions'][store.ledger.session_id]['economic']['orders'].append({'order_id': 'O-W', 'state': 'WORKING'})
        self.assertIn('WORKING_ORDERS:1', F.flat_problems(checkpoint))

    def test_events_appended_while_quiesced_are_not_parity(self):
        store = self.store()
        before = store.take()
        with store.open() as (_, repo):
            store.ledger.persist_sink = lambda current, events: repo.persist_paper_events(
                session=session_record_from_ledger(current), events=events, idempotency_index=current.idempotency_index)
            orders = _Orders(store.ledger)
            orders.count = len(ROUND_TRIP)  # the next idempotency key, as the platform would issue it
            orders.submit('CCC', 'BUY', 1, '10.00')
        verdict = F.compare(before, store.take())
        self.assertEqual(verdict['classification'], 'UNEXPECTED_FINANCIAL_DIFFERENCE')
        self.assertIn('EVENTS_APPENDED_WHILE_QUIESCED', [f['what'] for f in verdict['findings']])
        self.assertFalse(verdict['acceptable'])

    def test_missing_events_and_sequence_gaps(self):
        store = self.store()
        before = store.take()
        last = max(e['sequence'] for e in store.ledger.events)
        store.sql('DELETE FROM paper_events WHERE session_id=? AND sequence=?', store.ledger.session_id, last)
        self.assertEqual(F.compare(before, store.take())['classification'], 'MISSING_FINANCIAL_EVENTS')
        gap = self.store('gap.sqlite3')
        gap_before = gap.take()
        gap.sql('DELETE FROM paper_events WHERE session_id=? AND sequence=?', gap.ledger.session_id, 3)
        after = gap.take()
        self.assertEqual(after['status'], 'INCOMPLETE')
        self.assertTrue(any(p.startswith('SEQUENCE_GAP') for p in after['problems']))
        self.assertEqual(F.compare(gap_before, after)['classification'], 'INCOMPLETE_EVIDENCE')

    def test_a_rewritten_fill_is_conflicting_state_not_a_new_balance(self):
        store = self.store()
        before = store.take()
        with closing(sqlite3.connect(store.path)) as conn:
            event_id, payload = conn.execute("SELECT event_id, payload_json FROM paper_events WHERE event_type='FillRecorded' "
                                             "ORDER BY sequence LIMIT 1").fetchone()
            body = json.loads(payload)
            body['fill']['fill_price_minor'] = int(body['fill']['fill_price_minor']) + 1
            conn.execute('UPDATE paper_events SET payload_json=? WHERE event_id=?', (json.dumps(body), event_id))
            conn.commit()
        verdict = F.compare(before, store.take())
        self.assertEqual(verdict['classification'], 'CONFLICTING_ACCOUNT_STATE')
        self.assertEqual(verdict['findings'][0]['what'], 'STORED_EVENTS_REWRITTEN')

    def test_only_mark_derived_valuation_changed_is_explained(self):
        store = self.store(trades=OPEN_BOOK, marks={'AAA': 5100, 'BBB': 1950})
        before = store.take()
        _mark(store.ledger, 'AAA', 5200)
        with store.open() as (_, repo), mock.patch.object(startup, 'open_local_state', return_value=repo):
            startup.persist_ledger(store.ledger)
        verdict = F.compare(before, store.take())
        self.assertEqual((verdict['classification'], verdict['acceptable'], verdict['explanation']),
                         ('EXPLAINED_DERIVED_DIFFERENCE', True, 'MARK_SNAPSHOT_CHANGED_LEDGER_IDENTICAL'))

    def test_the_same_events_replaying_to_different_money_fails(self):
        store = self.store()
        before = store.take()
        original = PaperExecutionLedger._project_ledger

        def a_new_build_that_counts_one_cent_differently(self, **kwargs):
            state = copy.deepcopy(original(self, **kwargs))
            state['cash_minor'] += 1
            return state
        with mock.patch.object(PaperExecutionLedger, '_project_ledger', a_new_build_that_counts_one_cent_differently):
            after = store.take()
        verdict = F.compare(before, after)
        self.assertEqual(verdict['classification'], 'UNEXPECTED_FINANCIAL_DIFFERENCE')
        self.assertEqual(verdict['findings'][0]['what'], 'SAME_EVENTS_DIFFERENT_ECONOMICS')

    def test_idempotency_intent_policy_and_arming_changes(self):
        cases = {
            'idempotency': ("INSERT INTO paper_idempotency VALUES (?, 'extra-key', 'O-X')", 'IDEMPOTENCY_INDEX_CHANGED',
                            'UNEXPECTED_FINANCIAL_DIFFERENCE'),
            'intent': ("UPDATE paper_automation_intents SET state='FAILED' WHERE intent_id='I-1' AND ?<>''", 'INTENTS_CHANGED',
                       'UNEXPECTED_FINANCIAL_DIFFERENCE'),
            'arming': ("UPDATE paper_automation_controllers SET payload=json_set(payload,'$.arming.arming_id','ARM-OTHER') WHERE ?<>''",
                       'CONTROLLER_ARMING_ID_CHANGED', 'CONFLICTING_ACCOUNT_STATE'),
            'policy': ("UPDATE paper_automation_policies SET payload=json_set(payload,'$.synthetic',0) WHERE ?<>''",
                       'POLICY_CHANGED', 'CONFLICTING_ACCOUNT_STATE'),
        }
        for name, (statement, what, classification) in cases.items():
            with self.subTest(case=name):
                store = self.store(f'{name}.sqlite3')
                before = store.take()
                store.sql(statement, store.ledger.session_id)
                verdict = F.compare(before, store.take())
                self.assertEqual(verdict['classification'], classification)
                self.assertIn(what, [f['what'] for f in verdict['findings']])

    def test_incomplete_evidence_never_passes(self):
        store = self.store()
        good = store.take()
        missing = F.take(store.path, 'NO-SUCH-ACCOUNT')
        self.assertEqual(missing['status'], 'INCOMPLETE')
        self.assertIn('NO_SESSION_FOR_ACCOUNT', missing['problems'])
        with mock.patch.object(startup, 'ledger_from_session', side_effect=ValueError('reader broken')):
            unreplayed = store.take()
        self.assertTrue(any(p.startswith('REPLAY_FAILED') for p in unreplayed['problems']))
        for after in (missing, unreplayed, F.take(store.path, store.account, replay=False)):
            verdict = F.compare(good, after)
            self.assertEqual((verdict['classification'], verdict['acceptable']), ('INCOMPLETE_EVIDENCE', False))

    def test_non_financial_automation_events_may_advance_but_not_disappear(self):
        store = self.store()
        before = store.take()
        with store.open() as (connection, _):
            PaperAutomationRepository(connection).append_event(store.account, 'PLATFORM_STARTED', {'by': 'test'}, now=5.0)
        verdict = F.compare(before, store.take())
        self.assertEqual((verdict['classification'], verdict['non_financial_advance']), ('EXACT', {'automation_events_appended': 1}))
        store.sql('DELETE FROM paper_automation_events WHERE account_id=?', store.account)
        self.assertEqual(F.compare(before, store.take())['classification'], 'CONFLICTING_ACCOUNT_STATE')


class HistoricalFixtureTests(CheckpointCase):
    """The captured 35 orders / 24 fills (Sprint 03 parity fixture) persisted to a disposable store and replayed by
    the checkpoint: $99,996.50 before, $99,996.49 after the separately reported one-cent borrow aggregate."""

    def test_captured_history_replays_exactly_through_the_store(self):
        try:
            orders = json.loads((CAPTURE / 'paper-orders.json').read_text(encoding='utf-8'))['orders']
            fills = json.loads((CAPTURE / 'paper-fills.json').read_text(encoding='utf-8'))['fills']
        except OSError:
            self.skipTest('captured readiness evidence not present on this machine')
        ledger = _ledger()
        for order in sorted(orders, key=lambda o: o['submitted_sequence']):
            instrument = build_instrument_ref(instrument_id=order['instrument_id'], symbol=order['symbol'])
            intent = dict(instrument=instrument, instrument_id=order['instrument_id'], side=order['side'], direction=order['direction'],
                          desired_quantity=order['desired_quantity'], created_time=order['created_time'],
                          order_type=order['order_type'], client_order_id=order['client_order_id'],
                          idempotency_key=order['idempotency_key'], correlation_id=order.get('correlation_id'))
            intent['intent_id'] = order['intent_id']
            ledger.append_intent(intent)
            ledger.append_order(order, intent=intent)
            for fill in fills:
                if fill['order_id'] == order['order_id']:
                    ledger.append_fill(fill, order=order)
            ledger.record_idempotent_order(idempotency_key=order['idempotency_key'], order_id=order['order_id'])
        path = self.root / 'historical.sqlite3'

        def persist(first=False):
            with LocalStateConnection(path, verify=False) as connection:
                LocalStateRepository(connection).persist_paper_events(
                    session=session_record_from_ledger(ledger), events=ledger.events, idempotency_index=ledger.idempotency_index)
                if first:
                    automate(connection, ledger.paper_account_id)
        persist(first=True)
        before = F.take(path, ledger.paper_account_id)
        facts = before['sessions'][ledger.session_id]['economic']
        self.assertEqual((len(fills), len(facts['fills']), len(facts['orders'])), (24, 24, 35))
        self.assertEqual((before['status'], facts['ledger']['cash_minor'], F.flat_problems(before)), ('COMPLETE', 9_999_650, []))
        ledger._append('ShortBorrowFeeAccrued', dict(instrument_id='S03-HISTORICAL-AGGREGATE', fee_minor=1,
                                                     accrual_date='HISTORICAL_REPORTED_AGGREGATE', as_of_ns=0))
        persist()
        after = F.take(path, ledger.paper_account_id)
        derived = after['sessions'][ledger.session_id]['economic']['derived']['valuation']
        self.assertEqual((derived['cash_minor'], derived['equity_minor']), (9_999_649, 9_999_649))
        self.assertIn('EVENTS_APPENDED_WHILE_QUIESCED', [f['what'] for f in F.compare(before, after)['findings']])
        self.assertEqual(F.compare(after, F.take(path, ledger.paper_account_id))['classification'], 'EXACT')


if __name__ == '__main__':
    unittest.main()
