"""Sprint 03: independent Windows writers, small disposable SQLite stores only."""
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
from types import SimpleNamespace
from unittest.mock import patch

from market_platform_foundation.local_state.connection import LocalStateConnection
from market_platform_foundation.local_state.repository import LocalStateRepository
from market_platform_foundation.local_state.startup import session_record_from_ledger
from tests.trading_correctness.test_idempotency_replay import _ledger

ROOT = Path(__file__).resolve().parents[2]
WORKER = ROOT / "tests/support/paper_recovery_worker.py"


class WriterFencingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        (self.folder / "S03-DISPOSABLE").touch()
        self.path = self.folder / "imp-state.sqlite3"
        self.connection = LocalStateConnection(self.path, verify=False)
        self.addCleanup(self.connection.close)
        self.repo = LocalStateRepository(self.connection)
        self.ledger = _ledger()
        self.ledger.paper_account_id = "S03-SYNTHETIC-ACCOUNT"
        self.session = session_record_from_ledger(self.ledger)
        self.session["paper_account_id"] = "S03-SYNTHETIC-ACCOUNT"
        self.repo.persist_paper_events(session=self.session, events=self.ledger.events, idempotency_index={})
        self.child_records = []
        self.addCleanup(self.preserve_process_evidence)

    def preserve_process_evidence(self):
        rows = []
        for proc, output, argv, store in self.child_records:
            row = dict(pid=proc.pid, exit_code=proc.returncode, argv=argv, store=str(store),
                       result=json.loads(output.read_text(encoding="utf-8")) if output.exists() else "NO_OUTPUT")
            reader = sqlite3.connect(store.resolve().as_uri() + "?mode=ro", uri=True)
            try:
                row["durable_events"] = [dict(event_id=e[0], event_type=e[1], sequence=e[2], payload=json.loads(e[3]))
                                         for e in reader.execute("SELECT event_id,event_type,sequence,payload_json FROM paper_events ORDER BY session_id,sequence")]
                row["durable_ownership"] = list(reader.execute("SELECT session_id,idempotency_key,order_id FROM paper_idempotency ORDER BY session_id,idempotency_key"))
            finally:
                reader.close()
            rows.append(row)
        target = Path(tempfile.gettempdir()) / ("s03-writer-evidence-" + self._testMethodName + ".json")
        target.write_text(json.dumps(dict(parent_pid=os.getpid(), case=self.id(), children=rows), indent=2), encoding="utf-8")

    def child(self, name="second", **options):
        output = self.folder / (name + ".json")
        argv = [sys.executable, str(WORKER), "--store", str(self.path), "--output", str(output)]
        for key, value in options.items():
            argv.append("--" + key.replace("_", "-"))
            if value is not True:
                argv.append(str(value))
        env = {k: v for k, v in os.environ.items() if not k.startswith("IMP_")}
        env["PYTHONPATH"] = str(ROOT) + os.pathsep + str(ROOT / "src")
        proc = subprocess.Popen(argv, cwd=str(self.folder), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        store = Path(options.get("store", self.path))
        self.child_records.append((proc, output, argv, store))
        self.addCleanup(lambda: proc.kill() if proc.poll() is None else None)
        return proc, output

    def wait_file(self, path):
        deadline = time.monotonic() + 15
        while not path.exists():
            if time.monotonic() > deadline:
                self.fail("disposable worker did not report: " + str(path))
            time.sleep(.02)
        return json.loads(path.read_text(encoding="utf-8"))

    def test_second_independent_process_cannot_mutate_owned_account(self):
        proc, output = self.child()
        stdout, stderr = proc.communicate(timeout=20)
        self.assertEqual(proc.returncode, 0, (stdout, stderr))
        result = self.wait_file(output)
        self.assertEqual(result["result"], "DENIED", result)
        self.assertIn("PAPER_WRITER_BUSY", result["error"])
        self.assertEqual(len(self.repo.load_events(self.ledger.session_id)), 2)

    def test_ordinary_reads_continue_and_nested_writes_are_reentrant(self):
        other = LocalStateConnection(self.path, verify=False)
        self.addCleanup(other.close)
        reader = LocalStateRepository(other)
        self.assertEqual(len(reader.load_events(self.ledger.session_id)), 2)
        with self.connection.transaction():
            self.repo.persist_paper_events(session=self.session, events=[], idempotency_index={})
        self.assertEqual(len(reader.load_events(self.ledger.session_id)), 2)

    def test_conflicting_sequence_and_protection_are_never_silently_ignored(self):
        changed = dict(self.ledger.events[-1], event_id="synthetic-conflicting-event")
        with self.assertRaisesRegex(ValueError, "PAPER_EVENT_HISTORY_CONFLICT"):
            self.repo.persist_paper_events(session=self.session, events=[changed], idempotency_index={})
        self.repo.persist_paper_events(session=self.session, events=[], idempotency_index={"synthetic-key": "order-a"})
        with self.assertRaisesRegex(ValueError, "PAPER_IDEMPOTENCY_CONFLICT"):
            self.repo.persist_paper_events(session=self.session, events=[], idempotency_index={"synthetic-key": "order-b"})

    def test_same_and_different_intents_race_with_exactly_one_owner(self):
        for suffix, second_key in (("same", "s03-race"), ("different", "s03-other")):
            with self.subTest(suffix=suffix):
                self.connection.close()
                store = self.folder / (suffix + ".sqlite3")
                with LocalStateConnection(store, verify=False) as connection:
                    LocalStateRepository(connection).persist_paper_events(
                        session=self.session, events=self.ledger.events, idempotency_index={})
                gate, release = self.folder / (suffix + ".go"), self.folder / (suffix + ".release")
                children = [self.child(suffix + str(i), wait=gate, hold=release,
                                       store=store, intent="s03-race" if i == 0 else second_key) for i in range(2)]
                gate.touch()
                try:
                    results = [self.wait_file(output) for _, output in children]
                    self.assertEqual(sorted(r["result"] for r in results), ["DENIED", "OWNED"], results)
                    winner = next(r for r in results if r["result"] == "OWNED")
                    self.assertEqual((winner["orders"], winner["fills"]), (1, 1))
                    self.assertEqual(winner["financial"]["position_shares"], 10)
                    self.assertNotEqual(results[0]["pid"], results[1]["pid"])
                finally:
                    release.touch()
                    for proc, _ in children:
                        stdout, stderr = proc.communicate(timeout=20)
                        self.assertEqual(proc.returncode, 0, (stdout, stderr))

    def test_different_account_in_same_store_and_different_store_are_independent(self):
        other_ledger = _ledger()
        other = session_record_from_ledger(other_ledger)
        other["paper_account_id"] = "S03-SYNTHETIC-SECOND"
        self.repo.persist_paper_events(session=other, events=other_ledger.events, idempotency_index={})
        self.connection.close()
        release = self.folder / "release-owner"
        owner, owner_file = self.child("owner", hold=release, session=self.session["session_id"])
        try:
            self.assertEqual(self.wait_file(owner_file)["result"], "OWNED")
            second, output = self.child("account-b", account=other["paper_account_id"], session=other["session_id"])
            stdout, stderr = second.communicate(timeout=20)
            self.assertEqual(second.returncode, 0, (stdout, stderr))
            self.assertEqual(self.wait_file(output)["result"], "OWNED")
            store_b = self.folder / "second-store.sqlite3"
            with LocalStateConnection(store_b, verify=False) as connection:
                repo = LocalStateRepository(connection)
                repo.persist_paper_events(session=self.session, events=self.ledger.events, idempotency_index={})
            second, output = self.child("store-b", store=store_b)
            stdout, stderr = second.communicate(timeout=20)
            self.assertEqual(second.returncode, 0, (stdout, stderr))
            self.assertEqual(self.wait_file(output)["result"], "OWNED")
        finally:
            release.touch()
            owner.communicate(timeout=20)

    def test_stale_sidecar_does_not_block_new_owner(self):
        self.connection.close()
        paths = list(self.folder.glob("*.paper-*.lock"))
        self.assertEqual(len(paths), 1)
        paths[0].write_bytes(b"dead owner diagnostic artifact")
        proc, output = self.child("after-stale")
        stdout, stderr = proc.communicate(timeout=20)
        self.assertEqual(proc.returncode, 0, (stdout, stderr))
        self.assertEqual(self.wait_file(output)["result"], "OWNED")

    def test_other_connection_cannot_close_or_replace_owned_snapshot(self):
        with LocalStateConnection(self.path, verify=False) as connection:
            repo = LocalStateRepository(connection)
            with self.assertRaisesRegex(ValueError, "PAPER_WRITER_BUSY"):
                repo.close_session(self.ledger.session_id)
            with self.assertRaisesRegex(ValueError, "PAPER_WRITER_BUSY"):
                repo.save_snapshot(session_id=self.ledger.session_id, last_event_sequence=1, projection={})
        self.assertEqual(self.repo.load_session(self.ledger.session_id)["status"], "OPEN")

    def test_active_experiment_restore_claims_ownership_before_reading_financial_events(self):
        from market_platform_foundation.ui_api.paper_experiment import restore_active_experiment_ledger

        with LocalStateConnection(self.path, verify=False) as connection:
            repo = LocalStateRepository(connection)
            experiments = SimpleNamespace(list=lambda **kwargs: [{"paper_session_id": self.ledger.session_id}])
            with patch("market_platform_foundation.local_state.startup.open_local_state", return_value=repo), \
                 patch("market_platform_foundation.ui_api.paper_experiment.paper_experiment_repository", return_value=experiments):
                with self.assertRaisesRegex(ValueError, "PAPER_WRITER_BUSY"):
                    restore_active_experiment_ledger()

    def test_stale_prefix_cannot_reopen_closed_session_or_replace_snapshot(self):
        stale = list(self.ledger.events)
        self.ledger.close_session()
        closed = session_record_from_ledger(self.ledger, status="CLOSED")
        self.repo.persist_paper_events(session=closed, events=self.ledger.events, idempotency_index={})
        last = self.ledger.events[-1]["sequence"]
        self.repo.save_snapshot(session_id=self.ledger.session_id, last_event_sequence=last, projection={"marker": "current"})
        with self.assertRaisesRegex(ValueError, "PAPER_(EVENT_HISTORY_CONFLICT|SESSION_CLOSED)"):
            self.repo.persist_paper_events(session=self.session, events=stale, idempotency_index={})
        with self.assertRaisesRegex(ValueError, "PAPER_SNAPSHOT_STALE"):
            self.repo.save_snapshot(session_id=self.ledger.session_id, last_event_sequence=stale[-1]["sequence"],
                                    projection={"marker": "stale"})
        self.assertEqual(self.repo.load_session(self.ledger.session_id)["status"], "CLOSED")
        self.assertEqual(self.repo.load_snapshot(self.ledger.session_id), {"marker": "current"})

    def test_lost_lock_handle_fails_closed_instead_of_silently_reacquiring(self):
        handle, _, _ = self.connection._paper_writers._handles[self.session["paper_account_id"]]
        handle.close()  # explicit owned-fixture abnormal lock loss
        with self.assertRaisesRegex(ValueError, "PAPER_WRITER_OWNERSHIP_LOST"):
            self.repo.persist_paper_events(session=self.session, events=[], idempotency_index={})
        with LocalStateConnection(self.path, verify=False) as replacement:
            LocalStateRepository(replacement).persist_paper_events(session=self.session, events=[], idempotency_index={})

    def test_controller_lease_and_nested_ledger_transaction_do_not_deadlock(self):
        from market_platform_foundation.local_state.paper_automation import PaperAutomationRepository

        automation = PaperAutomationRepository(self.connection)
        account = self.session["paper_account_id"]
        automation.save_controller(dict(account_id=account, updated_epoch=1, desired_state="RUNNING"))
        automation.acquire_lease(account, "S03-CONTROLLER", now=1, lease_seconds=180)
        with self.ledger.submit_critical_section(), self.connection.transaction():
            self.repo.persist_paper_events(session=self.session, events=[], idempotency_index={})
            automation.heartbeat(account, "S03-CONTROLLER", now=2, lease_seconds=180)
        self.assertEqual(automation.get_controller(account)["owner_id"], "S03-CONTROLLER")


if __name__ == "__main__":
    unittest.main()
