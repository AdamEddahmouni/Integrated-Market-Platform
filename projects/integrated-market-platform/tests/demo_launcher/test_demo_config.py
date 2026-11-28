"""Fail-closed network isolation and ownership-verified state reset tests."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_APP = Path(__file__).resolve().parents[2]
TOOLS = _APP / "tools" / "demo_session12"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
_DEMO_TMP = tempfile.TemporaryDirectory(prefix="imp-demo-launcher-tests-")
os.environ.setdefault("IMP_DEMO_PACKAGE_ROOT", _DEMO_TMP.name)

import demo_config as cfg


class DemoConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self._env_saved: dict[str, str | None] = {}

    def _set_env(self, name: str, value: str | None) -> None:
        if name not in self._env_saved:
            original = os.environ.get(name)
            self._env_saved[name] = original
            self.addCleanup(self._restore_env, name, original)
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value

    @staticmethod
    def _restore_env(name: str, value: str | None) -> None:
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value

    def _patch(self, target, name: str, value) -> None:
        old = getattr(target, name)
        setattr(target, name, value)
        self.addCleanup(setattr, target, name, old)

    def _set_guard(self, path: Path) -> None:
        self._patch(cfg, "discover_guard", lambda: path)

    def test_bundled_guard_is_discovered_without_portable_root(self) -> None:
        """The guard must travel with the demo tooling for clean machines."""
        self._set_env("IMP_DEMO_GUARD_PATH", None)
        self._patch(cfg, "PORTABLE", None)
        found = cfg.discover_guard(None)
        self.assertIsNotNone(found)
        self.assertEqual(found.resolve(), (TOOLS / "network_guard.py").resolve())
        self.assertTrue(found.is_file())

    def test_guard_override_still_wins_over_bundled_copy(self) -> None:
        explicit = self.tmp / "explicit_guard.py"
        explicit.write_text("pass\n", encoding="utf-8")
        self._set_env("IMP_DEMO_GUARD_PATH", str(explicit))
        self.assertEqual(cfg.discover_guard(None), explicit)

    def test_missing_guard_fails_closed(self) -> None:
        self._set_guard(self.tmp / "absent_guard.py")
        self._set_env("PF01_NETWORK_LOG", str(self.tmp / "network.log"))
        with self.assertRaisesRegex(cfg.DemoConfigError, "NETWORK_GUARD_MISSING"):
            cfg.install_network_guard()

    def test_missing_audit_log_fails_closed(self) -> None:
        guard = self.tmp / "guard.py"
        guard.write_text("pass\n", encoding="utf-8")
        self._set_guard(guard)
        self._set_env("PF01_NETWORK_LOG", None)
        with self.assertRaisesRegex(cfg.DemoConfigError, "NETWORK_GUARD_LOG_MISSING"):
            cfg.install_network_guard()

    def test_corrupt_guard_fails_closed(self) -> None:
        guard = self.tmp / "corrupt_guard.py"
        guard.write_text("this is not python (((\n", encoding="utf-8")
        self._set_guard(guard)
        self._set_env("PF01_NETWORK_LOG", str(self.tmp / "network.log"))
        with self.assertRaisesRegex(cfg.DemoConfigError, "NETWORK_GUARD_INIT_FAILED"):
            cfg.install_network_guard()

    def test_guard_without_denial_hook_fails_verification(self) -> None:
        guard = self.tmp / "no_op_guard.py"
        guard.write_text("# installs no audit hook\n", encoding="utf-8")
        self._set_guard(guard)
        self._set_env("PF01_NETWORK_LOG", str(self.tmp / "network.log"))
        with self.assertRaisesRegex(cfg.DemoConfigError, "NETWORK_GUARD_UNVERIFIED"):
            cfg.install_network_guard()

    def test_installed_real_guard_denies_external_request(self) -> None:
        """Run in a child process: audit hooks are process-global and irreversible."""
        log = self.tmp / "network.log"
        code = (
            "import os,sys,socket\n"
            f"sys.path.insert(0, {str(TOOLS)!r})\n"
            f"os.environ['PF01_NETWORK_LOG'] = {str(log)!r}\n"
            "import demo_config as c\n"
            "c.install_network_guard()\n"
            "try:\n"
            "    s=socket.socket(); s.settimeout(2); s.connect(('192.0.2.1',9))\n"
            "except OSError as exc:\n"
            "    print(type(exc).__name__, str(exc))\n"
            "    sys.exit(0 if 'SMOKE_NETWORK_DENIED' in str(exc) else 3)\n"
            "sys.exit(4)\n"
        )
        completed = subprocess.run([sys.executable, "-B", "-c", code],
                                   capture_output=True, text=True, timeout=30)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("SMOKE_NETWORK_DENIED", completed.stdout)

    def test_reset_refuses_unowned_state(self) -> None:
        self._patch(cfg, "STATE_ROOT", self.tmp / "state")
        with self.assertRaisesRegex(cfg.DemoConfigError, "no launcher ownership marker"):
            cfg.verify_reset_target("paper")

    def test_reset_refuses_noncanonical_or_redirected_state(self) -> None:
        state = self.tmp / "state"
        state.mkdir(parents=True, exist_ok=True)
        cfg.write_ownership_marker(state / "paper", session="s")
        alias = self.tmp / "alias"
        alias.mkdir()
        created = subprocess.run(["cmd", "/c", "mklink", "/J", str(state / "paper-junction"), str(alias)],
                                 capture_output=True, text=True)
        self.assertEqual(created.returncode, 0, created.stdout + created.stderr)
        self._patch(cfg, "STATE_ROOT", state / "paper-junction")
        with self.assertRaisesRegex(cfg.DemoConfigError, "SAFE_RESET_REFUSED"):
            cfg.verify_reset_target("paper")

    def test_reset_refuses_overlap_with_protected_root(self) -> None:
        self._patch(cfg, "APP", self.tmp)
        self._patch(cfg, "PORTABLE", None)
        state = self.tmp / "state"
        state.mkdir(parents=True, exist_ok=True)
        cfg.write_ownership_marker(state / "paper", session="s")
        self._patch(cfg, "STATE_ROOT", state)
        with self.assertRaisesRegex(cfg.DemoConfigError, "overlaps protected root"):
            cfg.verify_reset_target("paper")

    def test_reset_retires_instead_of_deleting(self) -> None:
        state = self.tmp / "state"
        self._patch(cfg, "STATE_ROOT", state)
        self._patch(cfg, "EVIDENCE_ROOT", self.tmp / "evidence")
        self._patch(cfg, "SCREENSHOT_ROOT", self.tmp / "screenshots")
        self._patch(cfg, "REPO_EVIDENCE", self.tmp / "repo-evidence")
        root = state / "replay"
        cfg.write_ownership_marker(root, session="s")
        (root / "keep-me.txt").write_text("historical evidence\n", encoding="utf-8")
        paths = cfg.prepare_paths("replay", fresh=True, session="s2")
        self.assertEqual(paths["root"], root)
        self.assertTrue(paths["root"].exists())
        retired = list(state.glob("replay.retired-*"))
        self.assertEqual(len(retired), 1)
        self.assertEqual((retired[0] / "keep-me.txt").read_text(encoding="utf-8"),
                         "historical evidence\n")
        self.assertTrue((root / cfg.OWNERSHIP_MARKER).is_file())

    def test_dependency_isolation_detects_junction(self) -> None:
        ui = self.tmp / "ui"
        modules = ui / "node_modules"
        modules.mkdir(parents=True)
        self._patch(cfg, "APP", self.tmp)
        self.assertTrue(cfg.verify_dependency_isolation()["acceptable"])
        target = self.tmp / "shared"
        target.mkdir()
        created = subprocess.run(["cmd", "/c", "mklink", "/J", str(modules), str(target)],
                                 capture_output=True, text=True)
        if created.returncode == 0:
            report = cfg.verify_dependency_isolation()
            self.assertFalse(report["acceptable"])
            self.assertTrue(report["shared_via_reparse_point"])
            # A junction to a hash-manifested copy under the package's own
            # deps/ root is a separately owned arrangement and is accepted.
            manifest = self.tmp / "deps" / "ui-node_modules.manifest.json"
            manifest.parent.mkdir(parents=True, exist_ok=True)
            manifest.write_text(json.dumps({
                "schema": "imp-demo-owned-deps/1.0.0",
                "destination": str(target), "files": 1,
            }), encoding="utf-8")
            self._patch(cfg, "PACKAGE_ROOT", self.tmp)
            owned = cfg.verify_dependency_isolation()
            self.assertTrue(owned["acceptable"])
            self.assertTrue(owned["product_owned"])
            self.assertTrue(owned["verified_copy"])


if __name__ == "__main__":
    unittest.main()
