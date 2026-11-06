"""The moomoo library's own log file keeps warnings and errors only (2026-11-06: 10.4 GB of DEBUG lines on C:)."""
import logging
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from types import SimpleNamespace

from market_platform_foundation.market_data.moomoo_sdk_logging import SDK_FILE_LOG_LEVEL, quiet_sdk_file_log


class FakeLogger:
    def __init__(self, fail=False):
        self._level, self.fail, self.sets = logging.DEBUG, fail, 0

    @property
    def file_level(self):
        return self._level

    @file_level.setter
    def file_level(self, value):
        if self.fail:
            raise RuntimeError('vendor changed')
        self._level, self.sets = value, self.sets + 1


def sdk(logger):
    return SimpleNamespace(common=SimpleNamespace(ft_logger=SimpleNamespace(logger=logger)))


class QuietSdkFileLogTests(unittest.TestCase):
    def test_sets_warning_once(self):
        logger = FakeLogger()
        self.assertTrue(quiet_sdk_file_log(sdk(logger)))
        self.assertTrue(quiet_sdk_file_log(sdk(logger)))
        self.assertEqual((logger.file_level, logger.sets), (logging.WARNING, 1))

    def test_never_raises(self):
        self.assertFalse(quiet_sdk_file_log(SimpleNamespace()))
        self.assertFalse(quiet_sdk_file_log(None))
        self.assertFalse(quiet_sdk_file_log(sdk(FakeLogger(fail=True))))

    def test_the_vendor_library_writes_only_warnings_to_its_file(self):
        try:
            import importlib.util

            if importlib.util.find_spec('moomoo') is None:
                self.skipTest('moomoo library not installed')
        except ValueError:
            self.skipTest('moomoo library not importable')
        with tempfile.TemporaryDirectory() as appdata:
            # A child process, so the vendor logger (created at import) writes under this temp APPDATA, not the user's.
            # The child decides availability itself: the parent's import state can differ from a fresh interpreter's.
            code = textwrap.dedent('''
                try:
                    import moomoo as ft
                    ft.common.ft_logger.logger
                except (ImportError, AttributeError):
                    raise SystemExit(77)
                from market_platform_foundation.market_data.moomoo_sdk_logging import quiet_sdk_file_log
                assert quiet_sdk_file_log(ft)
                log = ft.common.ft_logger.logger
                log.debug("debug-line-should-not-appear")
                log.info("info-line-should-not-appear")
                log.warning("warning-line-kept")
                log.fileHandler.flush()
            ''')
            env = dict(os.environ, APPDATA=appdata)
            result = subprocess.run([sys.executable, '-c', code], env=env, capture_output=True, text=True, timeout=120)
            if result.returncode == 77:
                self.skipTest('moomoo library not importable in a child interpreter')
            self.assertEqual(result.returncode, 0, result.stderr[-2000:])
            text = ''.join(p.read_text(encoding='utf-8', errors='replace') for p in Path(appdata).rglob('py_*.log*'))
            self.assertIn('warning-line-kept', text)
            self.assertNotIn('should-not-appear', text)
        self.assertEqual(SDK_FILE_LOG_LEVEL, logging.WARNING)


if __name__ == '__main__':
    unittest.main()
