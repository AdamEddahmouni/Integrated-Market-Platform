"""A partially started demo must roll back only processes it actually owns."""
from __future__ import annotations

import argparse
import os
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

import demo_config as cfg
import launch_demo as ld
import process_owner as po


class LaunchDemoFailureTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.procs: list[subprocess.Popen] = []
        self.addCleanup(self._clean_procs)

    def _clean_procs(self) -> None:
        for proc in self.procs:
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=10)

    def _patch(self, target, name: str, value) -> None:
        old = getattr(target, name)
        setattr(target, name, value)
        self.addCleanup(setattr, target, name, old)

    def test_vite_config_is_resolved_from_the_application_root(self) -> None:
        outside_repository_launcher = self.tmp / "durable-launcher"
        app = self.tmp / "application"
        resolved = ld.vite_config_path(app)
        self.assertEqual(resolved, app / "tools" / "demo_session12" / "vite.demo.config.ts")
        self.assertNotIn(outside_repository_launcher.parts, resolved.parts)

    def test_partial_startup_rolls_back_owned_processes(self) -> None:
        manifest_path = self.tmp / "ownership" / "launch-manifest.json"
        self._patch(ld, "MANIFEST_PATH", manifest_path)
        self._patch(cfg, "PACKAGE_ROOT", self.tmp)
        self._patch(ld, "doctor", lambda args: 0)
        self._patch(cfg, "verify_environment", lambda **kw: {"source_head": "deadbeef"})
        self._patch(ld, "assert_port_free_for_launch", lambda port, manifest: None)

        class FakeCompleted:
            returncode = 0
            stdout = "controlled autonomous scenario ok"
            stderr = ""

        self._patch(ld.subprocess, "run", lambda *a, **kw: FakeCompleted())

        def fake_spawn(name, command, env, cwd, log_dir):
            proc = subprocess.Popen([sys.executable, "-B", "-c", "import time; time.sleep(30)"])
            self.procs.append(proc)
            return proc

        self._patch(ld, "_spawn", fake_spawn)

        def fake_record(**kwargs):
            return po.ProcessRecord(
                role=kwargs["role"], pid=kwargs["pid"], filetime="ft", exe="python.exe",
                command_line=f"--launch-session {kwargs['launcher_session']}",
                launcher_session=kwargs["launcher_session"], expected_port=kwargs["expected_port"],
            ).seal()

        self._patch(ld, "record_process", fake_record)
        self._patch(ld, "_verify_health",
                    lambda role, record, deadline: (False, "simulated health failure"))

        stopped: list[str] = []

        def fake_terminate(record):
            stopped.append(record.role)
            return True, "simulated stop"

        self._patch(ld, "terminate_owned", fake_terminate)
        self._patch(ld, "verify", lambda record, check_port=False: (False, "not running"))

        args = argparse.Namespace(acknowledge_shared_deps=True, allow_source_change=False)
        code = ld.start(args)

        self.assertEqual(code, 4)
        # Both backends were started before health checks; both must roll back.
        self.assertEqual(stopped, ["paper-backend", "replay-backend"])
        self.assertEqual(len(self.procs), 2)
        self.assertFalse(manifest_path.exists())  # failed launch leaves no owned manifest

    def test_readiness_allows_port_binding_grace_period(self) -> None:
        calls = {"port_checks": 0}

        def fake_verify(record, check_port=False):
            if not check_port:
                return True, "verified"
            calls["port_checks"] += 1
            if calls["port_checks"] < 3:
                return False, "no listener on expected loopback port"
            return True, "verified"

        self._patch(ld, "verify", fake_verify)

        def fake_http(port, path, timeout=3.0):
            if path == "/auth/status":
                return 200, {"authority_boundary": "OPERATOR_AUTHENTICATION",
                             "enforcement_mode": "LOOPBACK_TRUST"}
            return 200, {"statement": "simulated ledger"}

        self._patch(ld, "_http_json", fake_http)
        record = po.ProcessRecord(
            role="paper-backend", pid=1, filetime="ft", exe="python.exe",
            command_line="--launch-session s", launcher_session="s", expected_port=8792,
        ).seal()
        role = {"role": "paper-backend", "port": 8792, "mode": "paper"}
        ok, reason = ld._verify_health(role, record, __import__("time").monotonic() + 10)
        self.assertTrue(ok, reason)
        self.assertGreaterEqual(calls["port_checks"], 3)


if __name__ == "__main__":
    unittest.main()
