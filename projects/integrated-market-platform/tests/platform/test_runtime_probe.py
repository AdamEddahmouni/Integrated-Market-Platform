"""Launcher runtime-probe classification: slow imports are not missing packages.

The probe runs a real CPython child, but the sklearn package is a tiny temporary fake. No
production package is copied, linked or imported; only the interpreter is the existing runtime.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.platform.local_launcher import (  # noqa: E402
    LauncherError,
    PlatformController,
    backend_python_runtime_issue,
    runtime_probe_message,
)


class FakeSystem:
    def which(self, executable: str) -> str | None:
        return "npm.cmd" if executable in {"npm.cmd", "npm"} else None


def make_root(base: Path) -> Path:
    root = base / "repo"
    for relative in (".venv/Scripts/python.exe", "tools/ui1/run_ui_api.py", "ui/node_modules/.ready"):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fixture", encoding="utf-8")
    return root


class ProbeSubprocessTests(unittest.TestCase):
    def run_probe(self, source: str | None, *, timeout: float = 5.0) -> str | None:
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp) / "site"
            site.mkdir()
            if source is not None:
                package = site / "sklearn"
                package.mkdir()
                (package / "__init__.py").write_text(source, encoding="utf-8")
            else:
                # Simulate an interpreter without the package even when the
                # developer venv used to run this test has sklearn installed.
                (site / "sitecustomize.py").write_text(
                    "import sys\n"
                    "sys.path[:] = [p for p in sys.path if 'site-packages' not in p "
                    "and 'dist-packages' not in p]\n",
                    encoding="utf-8",
                )
            with mock.patch.dict(os.environ, {"PYTHONPATH": str(site), "PYTHONNOUSERSITE": "1"}, clear=False):
                return backend_python_runtime_issue(Path(sys.executable), timeout=timeout)

    def test_import_success_is_none(self) -> None:
        self.assertIsNone(self.run_probe("VALUE = 1\n"))

    def test_absent_package_is_missing_not_timeout(self) -> None:
        self.assertEqual(self.run_probe(None), "SKLEARN_NOT_INSTALLED")

    def test_slow_import_is_a_timeout_not_missing(self) -> None:
        issue = self.run_probe("import time\ntime.sleep(5)\n", timeout=1.0)
        self.assertEqual(issue, "SKLEARN_PROBE_TIMEOUT")

    def test_import_error_keeps_its_diagnostic(self) -> None:
        issue = self.run_probe("raise RuntimeError('boom')\n")
        self.assertIsNotNone(issue)
        self.assertTrue(issue.startswith("SKLEARN_IMPORT_FAILED:"))
        self.assertIn("boom", issue)

    def test_missing_interpreter_is_a_probe_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            issue = backend_python_runtime_issue(Path(tmp) / "missing-python.exe", timeout=1.0)
        self.assertIsNotNone(issue)
        self.assertTrue(issue.startswith("PYTHON_PROBE_FAILED:"))


class ProbeMessageTests(unittest.TestCase):
    def test_timeout_never_claims_the_package_is_missing(self) -> None:
        message = runtime_probe_message("SKLEARN_PROBE_TIMEOUT")
        self.assertIn("slow or blocked import", message)
        self.assertNotIn("missing required runtime package", message)

    def test_missing_package_keeps_the_install_action(self) -> None:
        message = runtime_probe_message("SKLEARN_NOT_INSTALLED")
        self.assertIn("missing required runtime package scikit-learn", message)
        self.assertIn("SETUP_PLATFORM.cmd", message)

    def test_launcher_uses_the_timeout_classification(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(Path(tmp))
            controller = PlatformController(
                root=root,
                system=FakeSystem(),
                environ={},
                python_runtime_probe=lambda _python: "SKLEARN_PROBE_TIMEOUT",
            )
            with self.assertRaises(LauncherError) as caught:
                controller._validate_prerequisites()
        message = str(caught.exception)
        self.assertIn("slow or blocked import", message)
        self.assertNotIn("missing required runtime package", message)

    def test_launcher_keeps_the_missing_package_message(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(Path(tmp))
            controller = PlatformController(
                root=root,
                system=FakeSystem(),
                environ={},
                python_runtime_probe=lambda _python: "SKLEARN_NOT_INSTALLED",
            )
            with self.assertRaises(LauncherError) as caught:
                controller._validate_prerequisites()
        self.assertIn("missing required runtime package scikit-learn", str(caught.exception))

    def test_boolean_injected_probe_remains_supported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(Path(tmp))
            controller = PlatformController(
                root=root,
                system=FakeSystem(),
                environ={},
                python_runtime_probe=lambda _python: False,
            )
            with self.assertRaises(LauncherError):
                controller._validate_prerequisites()


if __name__ == "__main__":
    unittest.main()
