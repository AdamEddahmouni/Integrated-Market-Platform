"""Process-ownership safety tests: no process is stopped without proof of identity."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_APP = Path(__file__).resolve().parents[2]
_TOOLS = _APP / "tools" / "demo_session12"
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))
_DEMO_TMP = tempfile.TemporaryDirectory(prefix="imp-demo-launcher-tests-")
os.environ.setdefault("IMP_DEMO_PACKAGE_ROOT", _DEMO_TMP.name)

import process_owner as po


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _spawn_listener(port: int, token: str | None = None) -> subprocess.Popen:
    code = (
        "import socket,sys,time\n"
        f"s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)\n"
        f"s.bind(('127.0.0.1',{port})); s.listen(4)\n"
        "sys.stdout.write('READY\\n'); sys.stdout.flush()\n"
        "time.sleep(60)\n"
    )
    command = [sys.executable, "-B", "-c", code]
    if token:
        command += ["--launch-session", token]
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    assert proc.stdout is not None and proc.stdout.readline().strip() == "READY"
    return proc


def _record(role: str, pid: int, port: int, token: str, filetime: str | None = None) -> po.ProcessRecord:
    live = po.query_process(pid)
    assert live is not None
    return po.ProcessRecord(
        role=role, pid=pid,
        filetime=filetime or str(live["filetime"]),
        exe=str(live["exe"]), command_line=str(live["cmd"]),
        launcher_session=token, expected_port=port,
    ).seal()


def _cleanup(proc: subprocess.Popen, *, port: int | None = None, token: str | None = None) -> None:
    if proc.poll() is None:
        proc.kill()
    proc.wait(timeout=10)
    if proc.stdout is not None:
        proc.stdout.close()
    if port and token:
        for pid in po.listening_pids(port):
            live = po.query_process(pid)
            if live and token in str(live.get("cmd", "") or ""):
                subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                                f"Stop-Process -Id {pid} -Force -ErrorAction SilentlyContinue"],
                               capture_output=True)


class ProcessOwnerTests(unittest.TestCase):
    def test_owned_process_verifies_then_stops_only_itself(self) -> None:
        port = _free_port()
        token = po.new_session_id()
        proc = _spawn_listener(port, token)
        self.addCleanup(_cleanup, proc, port=port, token=token)
        record = po.record_process(role="unit-backend", pid=proc.pid, launcher_session=token,
                                   expected_port=port)
        ok, reason = po.verify(record)
        self.assertTrue(ok, reason)
        owners = po.listening_pids(port)
        self.assertTrue(owners and any(
            token in str((po.query_process(pid) or {}).get("cmd", "") or "") for pid in owners
        ))
        stopped, detail = po.terminate_owned(record)
        self.assertTrue(stopped, detail)
        self.assertIsNone(po.query_process(proc.pid))
        self.assertFalse(po.verify(record)[0])

    def test_pid_reuse_is_rejected_by_creation_time(self) -> None:
        port_a, port_b = _free_port(), _free_port()
        token = po.new_session_id()
        first = _spawn_listener(port_a, token)
        second = _spawn_listener(port_b, token)
        self.addCleanup(_cleanup, first, port=port_a, token=token)
        self.addCleanup(_cleanup, second, port=port_b, token=token)
        record = _record("unit", first.pid, port_a, token)
        other = po.query_process(second.pid)
        self.assertIsNotNone(other)
        reused = po.ProcessRecord(
            role="unit", pid=first.pid, filetime=str(other["filetime"]),
            exe=record.exe, command_line=record.command_line,
            launcher_session=token, expected_port=port_a,
        ).seal()
        ok, reason = po.verify(reused)
        self.assertFalse(ok)
        self.assertIn("creation time", reason)
        stopped, detail = po.terminate_owned(reused)
        self.assertFalse(stopped)
        self.assertIn("refusing", detail)
        self.assertIsNotNone(po.query_process(first.pid))

    def test_stale_pid_record_is_not_running(self) -> None:
        record = po.ProcessRecord(
            role="stale", pid=2_000_000_000, filetime="0", exe="python.exe",
            command_line="--launch-session abc", launcher_session="abc", expected_port=1,
        ).seal()
        ok, reason = po.verify(record)
        self.assertFalse(ok)
        self.assertIn("no longer running", reason)

    def test_unrelated_listener_is_reported_and_left_running(self) -> None:
        port = _free_port()
        proc = _spawn_listener(port)  # deliberately no session token
        self.addCleanup(_cleanup, proc)
        manifest = po.OwnershipManifest(path=po.Path(tempfile.gettempdir()) / "empty-manifest.json")
        with self.assertRaises(po.PortConflictError):
            po.assert_port_free_for_launch(port, manifest)
        self.assertIsNotNone(po.query_process(proc.pid))

    def test_owned_listener_is_accepted(self) -> None:
        port = _free_port()
        token = po.new_session_id()
        proc = _spawn_listener(port, token)
        self.addCleanup(_cleanup, proc, port=port, token=token)
        record = _record("unit", proc.pid, port, token)
        manifest = po.OwnershipManifest(path=po.Path(tempfile.gettempdir()) / "owned-manifest.json")
        manifest.records.append(record)
        po.assert_port_free_for_launch(port, manifest)  # must not raise

    def test_expected_port_is_part_of_ownership(self) -> None:
        port = _free_port()
        other_port = _free_port()
        token = po.new_session_id()
        proc = _spawn_listener(port, token)
        self.addCleanup(_cleanup, proc, port=port, token=token)
        record = _record("unit", proc.pid, other_port, token)
        ok, reason = po.verify(record, check_port=True)
        self.assertFalse(ok)
        self.assertIn("expected loopback port", reason)

    def test_manifest_round_trip_and_clear(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = po.Path(tmp) / "launch-manifest.json"
            manifest = po.OwnershipManifest(path=path, session="s1", source_head="abc")
            manifest.records.append(po.ProcessRecord(
                role="r", pid=42, filetime="123", exe="python.exe",
                command_line="--launch-session s1", launcher_session="s1", expected_port=8791,
            ).seal())
            manifest.save()
            loaded = po.OwnershipManifest.load(path)
            self.assertEqual(loaded.schema, po.MANIFEST_SCHEMA)
            self.assertEqual(loaded.records[0].fingerprint, manifest.records[0].fingerprint)
            loaded.clear()
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
