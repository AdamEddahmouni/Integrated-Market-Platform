"""PF-01 supervisor uses disposable SQLite and synthetic owned processes."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from market_platform_foundation.local_state.connection import LocalStateConnection
from market_platform_foundation.news.supervision import OWNERSHIP_LEASE_SECONDS

class Process:
    _next = 4000
    def __init__(self):
        self.exit = None; self.stopped = False
        self.pid = Process._next; Process._next += 1
    def poll(self): return self.exit
    def stop(self): self.stopped = True; self.exit = 0

class SupervisionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/'imp-state.sqlite3'
        self.db = LocalStateConnection(self.path); self.addCleanup(self.db.close)
        self.now = 1000.; self.children=[]
        self.env={'IMP_PF01_SUPERVISION_ENABLED':'1','IMP_NEWS_COLLECTION_ENABLED':'1',
                  'IMP_PERSIST_STATE':'1','IMP_STATE_DIR':str(self.path.parent)}
    def spawn(self):
        child=Process(); self.children.append(child); return child
    def supervisor(self):
        from market_platform_foundation.news.supervision import CollectionSupervisor
        owner=CollectionSupervisor(self.db,spawn=self.spawn,env=self.env,clock=lambda:self.now)
        self.addCleanup(owner.stop); return owner
    def test_default_off_never_spawns(self):
        self.env['IMP_PF01_SUPERVISION_ENABLED']='0'
        owner=self.supervisor(); owner.tick()
        self.assertEqual(self.children,[]); self.assertEqual(owner.status()['state'],'DISABLED')
    def test_duplicate_owner_refused_and_browser_not_required(self):
        owner=self.supervisor(); owner.tick(); owner.tick()
        self.assertEqual(len(self.children),1)
        with self.assertRaisesRegex(ValueError,'OWNER_ACTIVE'): self.supervisor()
    def run_for(self,owner,seconds,step=30):
        for _ in range(int(seconds/step)): self.now+=step; owner.tick()
    def test_crashes_have_persistent_bounded_restart_budget(self):
        owner=self.supervisor(); owner.tick()
        for backoff in (120,240,480):
            self.children[-1].exit=1; owner.tick(); spawned=len(self.children)
            self.run_for(owner,backoff-30); self.assertEqual(len(self.children),spawned)
            self.run_for(owner,30); self.assertEqual(len(self.children),spawned+1)
        self.children[-1].exit=1; owner.tick()
        self.assertEqual(owner.status()['state'],'COOLDOWN')
        self.assertEqual(owner.status()['reason'],'RESTART_LIMIT_EXCEEDED')
        exits=[e for e in owner.status()['events'] if e['reason']=='CHILD_PROCESS_EXIT_GAP_UNVERIFIED']
        self.assertEqual([e.get('exit_code') for e in exits],[1,1,1,1])
        # The budget is evidence in the store, not process memory: a new supervisor inherits it.
        owner.stop(); restarted=self.supervisor(); self.run_for(restarted,600)
        self.assertEqual(len(self.children),4)
        self.assertEqual(restarted.status()['crashes'],4)
        self.assertEqual(restarted.status()['restarts_in_window'],3)
    def saved(self):
        from market_platform_foundation.news.supervision import SUPERVISION_JOB
        return json.loads(self.db.execute('SELECT payload_json FROM news_collection_jobs WHERE job_id=?',(SUPERVISION_JOB,)).fetchone()[0])
    def test_operator_stop_records_a_child_that_did_not_confirm_its_final_drain(self):
        owner=self.supervisor(); owner.tick()
        child=self.children[-1]; child.stop=lambda: setattr(child,'exit',1)
        owner.stop()
        saved=self.saved()
        self.assertEqual((saved['state'],saved['reason']),('STOPPED','OPERATOR_STOP_CHILD_EXIT_UNVERIFIED'))
        self.assertEqual(saved['events'][-1]['reason'],'CHILD_STOP_EXIT_GAP_UNVERIFIED')
        self.assertEqual(saved['events'][-1]['exit_code'],1)
    def test_child_handle_that_fails_to_stop_is_recorded_and_the_lease_is_still_released(self):
        owner=self.supervisor(); owner.tick()
        def broken(): raise TimeoutError('synthetic: child did not exit')
        self.children[-1].stop=broken
        owner.stop()
        saved=self.saved()
        self.assertEqual((saved['state'],saved['reason']),('STOPPED','OPERATOR_STOP_CHILD_EXIT_UNVERIFIED'))
        self.assertEqual(saved['events'][-1]['reason'],'CHILD_STOP_EXIT_GAP_UNVERIFIED')
        self.assertIsNone(self.db.execute('SELECT lease_owner FROM news_collection_jobs WHERE job_id=?',('__pf01_supervision__',)).fetchone()[0])
    def test_clean_operator_stop_stays_a_plain_stop(self):
        owner=self.supervisor(); owner.tick(); owner.stop()
        saved=self.saved()
        self.assertEqual((saved['state'],saved['reason']),('STOPPED','OPERATOR_STOP'))
        self.assertNotIn('CHILD_STOP_EXIT_GAP_UNVERIFIED',[event['reason'] for event in saved['events']])
    def test_unclean_stop_during_an_outage_is_recorded_without_tainting_a_later_clean_stop(self):
        owner=self.supervisor(); owner.tick()
        child=self.children[-1]; child.stop=lambda: setattr(child,'exit',1)
        with patch.object(Path,'stat',side_effect=FileNotFoundError): owner.tick()
        self.run_for(owner,600)
        self.assertEqual(len(self.children),2)
        owner.stop()
        saved=self.saved()
        self.assertIn({'reason':'CHILD_STOP_EXIT_GAP_UNVERIFIED','exit_code':1},
                      [{key:event[key] for key in event if key!='at'} for event in saved['events']])
        self.assertEqual((saved['state'],saved['reason']),('STOPPED','OPERATOR_STOP'))
    def test_missing_storage_stops_child_and_never_recreates_path(self):
        owner=self.supervisor(); owner.tick()
        with patch.object(Path,'stat',side_effect=FileNotFoundError): owner.tick()
        self.assertTrue(self.children[-1].stopped)
        self.assertEqual(owner.status()['reason'],'STORAGE_UNAVAILABLE')
    def test_disabled_configuration_stops_owned_child(self):
        owner=self.supervisor(); owner.tick(); self.env['IMP_NEWS_COLLECTION_ENABLED']='0'; owner.tick()
        self.assertTrue(self.children[-1].stopped)
    def test_trading_gates_refuse_spawn(self):
        self.env['IMP_PAPER_EXECUTION']='1'
        owner=self.supervisor(); owner.tick()
        self.assertEqual(self.children,[]); self.assertEqual(owner.status()['reason'],'EXECUTION_GATE_ENABLED')
    def test_lapsed_unclaimed_lease_stops_child_then_reowns_and_restarts(self):
        owner=self.supervisor(); owner.tick(); self.now+=OWNERSHIP_LEASE_SECONDS+180; owner.tick()
        self.assertTrue(self.children[-1].stopped)
        # Unclaimed by anyone else: re-owned through the fenced write, and only a new child may run.
        self.assertEqual(owner.status()['state'],'BACKOFF')
        self.assertEqual(owner.status()['reason'],'SUPERVISOR_LEASE_LAPSED')
        self.assertIn('SUPERVISION_OUTAGE_GAP_UNVERIFIED',[e['reason'] for e in owner.status()['events']])
        self.run_for(owner,90); self.assertEqual(len(self.children),1)
        self.run_for(owner,30); self.assertEqual(len(self.children),2)
    def test_child_exits_when_its_recorded_parent_pid_is_gone(self):
        from market_platform_foundation.news.supervision import require_live_owner
        payload = json.dumps({'owner_pid': 4242})
        # Still supervised: no exception.
        require_live_owner('owner-1', self.now + 600, payload, 'owner-1', now=self.now, alive=lambda pid: True)
        # The recorded supervisor pid is gone: the child must end with the ownership reason.
        with self.assertRaisesRegex(ValueError, 'SUPERVISOR_OWNERSHIP_LOST'):
            require_live_owner('owner-1', self.now + 600, payload, 'owner-1', now=self.now, alive=lambda pid: False)
        # Foreign owner and expired lease keep the original behaviour.
        with self.assertRaisesRegex(ValueError, 'SUPERVISOR_OWNERSHIP_LOST'):
            require_live_owner('owner-2', self.now + 600, payload, 'owner-1', now=self.now, alive=lambda pid: True)
        with self.assertRaisesRegex(ValueError, 'SUPERVISOR_OWNERSHIP_LOST'):
            require_live_owner('owner-1', self.now - 1, payload, 'owner-1', now=self.now, alive=lambda pid: True)

    def test_pid_alive_reports_the_current_process_and_rejects_a_missing_pid(self):
        import os
        from market_platform_foundation.news.supervision import pid_alive
        self.assertTrue(pid_alive(os.getpid()))
        self.assertFalse(pid_alive(0))

    def test_pid_alive_rejects_a_reused_pid_start_token(self):
        import os
        from market_platform_foundation.news.supervision import pid_alive, process_started_at
        started = process_started_at(os.getpid())
        self.assertIsInstance(started, int)
        self.assertTrue(pid_alive(os.getpid(), started))
        self.assertFalse(pid_alive(os.getpid(), started + 1))

    def test_dead_owner_reclaim_rejects_a_mismatched_start_token(self):
        from market_platform_foundation.news.supervision import SUPERVISION_JOB, reclaim_dead_owner_lease
        owner = self.supervisor(); owner.tick()
        payload = self.saved()
        payload['owner_started'] = 1
        payload['child_started'] = 2
        self.db.execute('UPDATE news_collection_jobs SET payload_json=? WHERE job_id=?',
                        (json.dumps(payload), SUPERVISION_JOB))
        result = reclaim_dead_owner_lease(
            self.db, alive=lambda pid: True, started_at=lambda pid: 3, clock=lambda: self.now)
        self.assertTrue(result['reclaimed'], result)

    def test_dead_owner_lease_is_reclaimed_only_when_supervisor_and_child_are_gone(self):
        from market_platform_foundation.news.supervision import SUPERVISION_JOB, reclaim_dead_owner_lease
        owner = self.supervisor(); owner.tick()
        child = self.children[-1]
        lease = lambda: self.db.execute('SELECT lease_owner,lease_until FROM news_collection_jobs WHERE job_id=?',
                                        (SUPERVISION_JOB,)).fetchone()
        self.assertIsNotNone(lease()[0])
        # A live owner is never fenced, whatever its child is doing.
        result = reclaim_dead_owner_lease(self.db, alive=lambda pid: True, clock=lambda: self.now)
        self.assertEqual((result['reclaimed'], result['reason']), (False, 'OWNER_ALIVE'))
        self.assertIsNotNone(lease()[0])
        # A dead supervisor whose child is still alive may still be holding the market stream.
        result = reclaim_dead_owner_lease(self.db, alive=lambda pid: pid == child.pid, clock=lambda: self.now)
        self.assertEqual((result['reclaimed'], result['reason']), (False, 'CHILD_ALIVE'))
        self.assertIsNotNone(lease()[0])
        # Both gone: the lease is cleared, fenced by the observed owner, and recorded.
        result = reclaim_dead_owner_lease(self.db, alive=lambda pid: False, clock=lambda: self.now)
        self.assertTrue(result['reclaimed'])
        self.assertIsNone(lease()[0])
        saved = self.saved()
        self.assertEqual(saved['state'], 'STOPPED')
        self.assertEqual(saved['reason'], 'DEAD_OWNER_LEASE_RECLAIMED')
        self.assertEqual(saved['events'][-1]['reason'], 'DEAD_OWNER_LEASE_RECLAIMED')
        # A takeover now succeeds at once instead of waiting for the 600 s lease.
        self.supervisor()

    def test_own_retries_immediately_after_a_dead_owner_lease_is_reclaimed(self):
        import tools.platform.pf01_supervisor as sup
        attempts = []
        def fake_supervisor(connection, **kwargs):
            attempts.append(1)
            if len(attempts) < 2: raise ValueError('SUPERVISOR_OWNER_ACTIVE')
            return 'taken'
        with patch.dict('os.environ', {'IMP_PF01_SUPERVISION_ENABLED': '1'}, clear=False), \
             patch.object(sup, 'CollectionSupervisor', fake_supervisor), \
             patch.object(sup, 'reclaim_dead_owner_lease', lambda connection: {'reclaimed': True, 'owner_pid': 1}), \
             patch.object(sup.time, 'sleep', lambda seconds: None):
            self.assertEqual(sup.own(self.db, spawn=lambda: None, clock=lambda: 0), 'taken')
        self.assertEqual(len(attempts), 2)
        self.assertLess(sup.OWNER_WAIT_SECONDS, sup.OWNERSHIP_LEASE_SECONDS)

    def test_lease_claimed_by_another_supervisor_is_never_reacquired(self):
        owner=self.supervisor(); owner.tick(); self.now+=OWNERSHIP_LEASE_SECONDS+180
        replacement=self.supervisor(); owner.tick()
        self.assertTrue(self.children[0].stopped)
        self.assertEqual(owner.status()['state'],'BLOCKED')
        self.assertEqual(owner.status()['reason'],'OWNERSHIP_LOST')
        self.assertEqual(replacement.status()['state'],'WAITING')
    def test_abrupt_parent_restart_records_gap_and_waits_for_child_lease(self):
        owner=self.supervisor(); owner.tick(); self.now+=OWNERSHIP_LEASE_SECONDS+1
        replacement=self.supervisor(); replacement.tick()
        self.assertEqual(len(self.children),1)
        self.now+=60; replacement.tick(); self.now+=61; replacement.tick()
        self.assertEqual(len(self.children),2)
        self.assertIn('UNCLEAN_SUPERVISOR_RESTART',[e['reason'] for e in replacement.status()['events']])
        owner.tick(); self.assertTrue(self.children[0].stopped)
    def test_evidence_failure_stops_process_before_unrecorded_restart(self):
        owner=self.supervisor(); owner.tick()
        with patch.object(self.db,'execute',side_effect=OSError('secret value')): owner.tick()
        self.assertTrue(self.children[-1].stopped)
        self.assertNotIn('secret',json.dumps(owner.status()))

    def test_supervision_projection_marks_expired_lease_stale(self):
        from market_platform_foundation.news.supervision import supervision_status
        owner=self.supervisor(); owner.tick()
        status=supervision_status(self.env,clock=lambda:self.now)
        self.assertEqual(status['state'],'RUNNING')
        self.now+=OWNERSHIP_LEASE_SECONDS+1
        self.assertEqual(supervision_status(self.env,clock=lambda:self.now)['state'],'STALE')

    def test_supervisor_storage_guard_stops_child(self):
        owner=self.supervisor(); owner.tick()
        with patch.object(owner,'_storage_ok',return_value=False): owner.tick()
        self.assertTrue(self.children[-1].stopped)
        self.assertEqual(owner.status()['reason'],'STORAGE_UNAVAILABLE')

class HeadlessTests(unittest.TestCase):
    def test_headless_lifecycle_never_loads_store_or_recovers_paper(self):
        from tools.ui1 import run_ui_api
        from market_platform_foundation.news import collection
        from market_platform_foundation.market_data import persistence
        from market_platform_foundation.news import supervision
        stop=threading.Event(); stop.set()
        env={'IMP_NEWS_COLLECTION_ENABLED':'1','IMP_NEWS_COLLECTION_PROVIDERS':'finviz','IMP_STATE_DIR':'synthetic','IMP_PERSIST_STATE':'1'}
        with patch.dict('os.environ',env,clear=True), patch.object(collection,'validate_collection_storage'), \
             patch.object(supervision,'require_current_schema'), \
             patch.object(collection,'start_collection',return_value=object()) as news, \
             patch.object(collection,'stop_collection'), \
             patch.object(persistence,'start_persistence',return_value=None), \
             patch.object(run_ui_api,'_load_store',side_effect=AssertionError('store invoked')), \
             patch.object(run_ui_api,'resume_paper_automation',side_effect=AssertionError('Paper invoked')), \
             patch.object(run_ui_api,'start_screener_warmup',side_effect=AssertionError('warmup invoked')):
            run_ui_api.collect_only(stop)
        news.assert_called_once_with('LIVE_OBSERVATIONAL')
