"""Process-level: the real collection child ends itself when its recorded parent pid is gone.

Unlike the unit tests, this starts ``tools/ui1/run_ui_api.py --collect-only`` in a
separate process against a disposable state store, with a supervision lease that
names a dead ``owner_pid``. The child must exit with the ownership reason, not
idle as an orphan.
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from market_platform_foundation.local_state.connection import LocalStateConnection
from market_platform_foundation.news.supervision import SUPERVISION_JOB, child_exit_code

APP = Path(__file__).resolve().parents[2]
OWNER = 'owner-under-test'
CHILD_TIMEOUT_SECONDS = 240


PROCESS_TESTS = os.environ.get('IMP_PROCESS_TESTS') == '1'


class CollectionChildProcessTests(unittest.TestCase):
    def setUp(self):
        # The child holds the store open until it exits; a Windows handle can outlive the wait briefly.
        self.temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.temp.cleanup)
        self.state = Path(self.temp.name) / 'imp-state.sqlite3'
        LocalStateConnection(self.state).close()

    def _dead_pid(self) -> int:
        finished = subprocess.Popen([sys.executable, '-c', 'pass'])
        finished.wait(timeout=60)
        return finished.pid

    def _child_env(self) -> dict[str, str]:
        # No real IMP_* setting leaks in: the child sees only this test's configuration.
        env = {key: value for key, value in os.environ.items() if not key.startswith('IMP_')}
        env.update({
            'IMP_STATE_DIR': self.temp.name,
            'IMP_PERSIST_STATE': '1',
            'IMP_NEWS_COLLECTION_ENABLED': '1',
            'IMP_NEWS_COLLECTION_PROVIDERS': 'finviz',
            'IMP_PF01_SUPERVISOR_OWNER': OWNER,
            'PYTHONPATH': str(APP / 'src'),
        })
        return env

    def _write_lease(self, owner_pid: int) -> None:
        payload = json.dumps({'state': 'RUNNING', 'reason': None, 'owner_pid': owner_pid, 'child_pid': None})
        with sqlite3.connect(self.state) as db:
            db.execute('INSERT INTO news_collection_jobs (job_id,payload_json,next_due,lease_owner,lease_until) '
                       'VALUES (?,?,?,?,?)', (SUPERVISION_JOB, payload, 0, OWNER, time.time() + 600))

    @unittest.skipUnless(PROCESS_TESTS, 'process-level; set IMP_PROCESS_TESTS=1')
    def test_real_child_exits_when_its_recorded_parent_pid_is_gone(self):
        self._write_lease(self._dead_pid())
        started = time.time()
        # stdin stays open, as the supervisor holds it: an EOF is itself a stop request.
        child = subprocess.Popen(
            [sys.executable, '-B', str(APP / 'tools/ui1/run_ui_api.py'), '--collect-only'],
            cwd=str(APP), env=self._child_env(), stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            code = child.wait(timeout=CHILD_TIMEOUT_SECONDS)
        finally:
            child.stdin.close()
        stderr = child.stderr.read()
        self.assertLess(time.time() - started, CHILD_TIMEOUT_SECONDS)
        self.assertEqual(code, child_exit_code('SUPERVISOR_OWNERSHIP_LOST'),
                         f'child did not exit for ownership loss; stderr={stderr[-800:]}')
        self.assertIn('SUPERVISOR_OWNERSHIP_LOST', stderr)

    @unittest.skipUnless(PROCESS_TESTS, 'process-level; set IMP_PROCESS_TESTS=1')
    def test_stalled_startup_exits_when_stop_is_requested(self):
        """A child stalled before its loop must not survive a supervisor stop/restart.

        This is the session-end wedge: the old child is blocked in startup, so it
        cannot read stdin or reach the owner check; the supervisor stops waiting
        and restarts, leaving it alive. The startup guard must dump the stack and
        exit within the stop grace.
        """
        env = self._child_env()
        env.update(IMP_PF01_TEST_STARTUP_BLOCK_SECONDS='120', IMP_PF01_STOP_GRACE_SECONDS='2')
        child = subprocess.Popen(
            [sys.executable, '-B', str(APP / 'tools/ui1/run_ui_api.py'), '--collect-only'],
            cwd=str(APP), env=env, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE, text=True)
        try:
            time.sleep(3)  # the phase event precedes the deterministic stall
            self.assertIsNone(child.poll(), 'child did not reach the startup stall')
            child.stdin.close()
            code = child.wait(timeout=15)
            stderr = child.stderr.read()
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=30)
            if child.stdin is not None and not child.stdin.closed:
                child.stdin.close()
        self.assertNotEqual(code, 0)
        self.assertIn('pf01.startup_watchdog', stderr)
        self.assertIn('pf01.collect_phase', stderr)
        self.assertIn('Thread', stderr)  # faulthandler captured the blocked startup stack

    @unittest.skipUnless(PROCESS_TESTS, 'process-level; set IMP_PROCESS_TESTS=1')
    def test_real_child_keeps_running_while_its_recorded_parent_is_alive(self):
        self._write_lease(os.getpid())
        child = subprocess.Popen(
            [sys.executable, '-B', str(APP / 'tools/ui1/run_ui_api.py'), '--collect-only'],
            cwd=str(APP), env=self._child_env(), stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            time.sleep(15)
            self.assertIsNone(child.poll(), 'child exited although its recorded parent is alive')
        finally:
            child.kill()
            child.stdin.close()
            child.communicate(timeout=30)


if __name__ == '__main__':
    unittest.main()
