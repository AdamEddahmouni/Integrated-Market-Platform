"""Deployment-layout toolchain completeness and isolated entrypoint imports."""
import contextlib
import importlib
import io
import json
from pathlib import Path
import runpy
import sys
import tempfile
import types
import unittest
from unittest import mock

PROJECT = Path(__file__).resolve().parents[2]


class PackageTests(unittest.TestCase):
    def test_receipt_dependency_uses_the_validated_target_without_launch_paths(self):
        from tools.release_candidate.sprint04_v1 import binding as B
        from market_platform_foundation.local_state import integrity_receipt as R
        from tests.platform.test_sprint04_operational_binding import save
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / 'app'
            module = target / 'src/market_platform_foundation/local_state/integrity_receipt.py'
            module.parent.mkdir(parents=True)
            module.write_bytes(Path(R.__file__).read_bytes())
            stores = {}
            for name in ('state', 'stream'):
                p = root / (name + '.sqlite3')
                p.write_bytes(b'synthetic-receipt-store')
                R.write_receipt(p, elapsed_seconds=0, label='synthetic-receipt-layout')
                stores[name] = str(p)
            save(root / 'ISOLATED-RELEASE.json', {'schema': 'imp-isolated-release/1', 'root': str(root)})
            cfg = {'schema': 'imp-operational-release/1', 'isolation_root': str(root), 'target': str(target),
                   'state_db': stores['state'], 'stores': stores, 'hold_record': str(root / 'hold'),
                   'acceptance_record': str(root / 'acceptance'), 'evidence_dir': str(root / 'evidence'),
                   'machine': {'kind': 'offline', 'path': str(root / 'machine')}, 'account_id': 'a', 'policy_id': 'p',
                   'harness_identity_sha256': B.HARNESS, 'window_seconds': 60,
                   'plan': {'from_revision': '1' * 40, 'account_id': 'a', 'policy_id': 'p',
                            'packages': [{'name': 'p', 'rc': str(root / 'rc'), 'preimage_dir': str(root / 'undo'),
                                          'manifest_sha256': '2' * 64, 'commit': '3' * 40}]}}
            save(root / 'config.json', cfg)
            cached = {k: v for k, v in sys.modules.items() if k == 'market_platform_foundation' or k.startswith('market_platform_foundation.')}
            paths = list(sys.path)
            try:
                for key in cached:
                    del sys.modules[key]
                sys.path[:] = [p for p in paths if not (Path(p or '.') / 'market_platform_foundation').exists()]
                configured = B.load_config(root / 'config.json')
                try:
                    result = B.Operations(configured, owner=None)._receipts()
                except ModuleNotFoundError:
                    result = {'pass': False, 'problems': ['TARGET_RUNTIME_NOT_RESOLVABLE']}
                self.assertTrue(result['pass'], result)
            finally:
                for key in list(sys.modules):
                    if key == 'market_platform_foundation' or key.startswith('market_platform_foundation.'):
                        del sys.modules[key]
                sys.modules.update(cached)
                sys.path[:] = paths

    def test_packaged_entrypoint_releases_without_launch_application_paths_or_caches(self):
        from tests.platform.test_sprint04_operational_binding import Fixture
        import tests.platform.test_sprint04_operational_binding as fixtures
        from tools.release_candidate.sprint04_v1.package import stage
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(Path(tmp))
            bundle = f.root / 'bundle'
            stage(PROJECT, bundle)
            prefixes = ('tools', 'market_platform_foundation')
            aliases = ('release_journal', 'write_build_identity')
            cached = {k: v for k, v in sys.modules.items() if k in aliases or any(k == p or k.startswith(p + '.') for p in prefixes)}
            paths = [p for p in sys.path if p and not Path(p).resolve().is_relative_to(PROJECT)]
            try:
                for key in cached:
                    del sys.modules[key]
                importlib.invalidate_caches()
                bundle_tools = types.ModuleType('tools')
                bundle_tools.__path__ = [str(bundle / 'tools')]
                sys.modules['tools'] = bundle_tools
                with mock.patch.object(sys, 'path', [str(bundle), *paths]), mock.patch.object(
                        fixtures, 'SCRIPTS', bundle / 'tools/release_candidate/sprint04_v1'):
                    code, result = f.command()
                    self.assertEqual((code, result['outcome']), (0, 'COMMITTED'), result)
                    self.assertTrue(Path(sys.modules['tools.release_candidate.sprint04_v1.binding'].__file__).is_relative_to(bundle))
            finally:
                for key in list(sys.modules):
                    if key in aliases or any(key == p or key.startswith(p + '.') for p in prefixes):
                        del sys.modules[key]
                sys.modules.update(cached)

    def test_builder_ships_a_hash_checked_self_contained_toolchain(self):
        module = PROJECT / 'tools/release_candidate/sprint04_v1/package.py'
        self.assertTrue(module.is_file(), 'versioned package builder missing')
        from tools.release_candidate.sprint04_v1.package import stage, verify
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'bundle'
            result = stage(PROJECT, out)
            self.assertGreater(len(result['files']), 10)
            self.assertEqual(verify(out), [])
            self.assertTrue((out / 'tools/release_candidate/release_journal.py').is_file())
            self.assertTrue((out / 'tools/platform/imp_keeper.py').is_file())
            self.assertTrue((out / 'tools/platform/local_launcher.py').is_file())
            self.assertTrue((out / 'tools/release_candidate/sprint04_v1/binding.py').is_file())
            # Remove all cached source-package modules and source sys.path entries. Only the bundle may resolve imports.
            # Resolve path entries so relative entries ('.', 'src') cannot smuggle the source tree back in.
            original = dict(sys.modules)
            try:
                for key in list(sys.modules):
                    if key == 'tools' or key.startswith('tools.'):
                        del sys.modules[key]
                importlib.invalidate_caches()
                tools_namespace = types.ModuleType('tools')
                tools_namespace.__path__ = [str(out / 'tools')]
                sys.modules['tools'] = tools_namespace
                paths = [p for p in sys.path if p and not Path(p).resolve().is_relative_to(PROJECT)]
                with mock.patch.object(sys, 'path', [str(out), *paths]):
                    imported = importlib.import_module('tools.release_candidate.sprint04_v1.binding')
                    self.assertTrue(Path(imported.__file__).is_relative_to(out))
                    self.assertTrue(Path(imported.J.__file__).is_relative_to(out))
                    self.assertTrue(Path(imported.A.__file__).is_relative_to(out))
            finally:
                for key in list(sys.modules):
                    if key == 'tools' or key.startswith('tools.'):
                        del sys.modules[key]
                sys.modules.update({k: v for k, v in original.items() if k == 'tools' or k.startswith('tools.')})
            (out / 'tools/release_candidate/release_journal.py').unlink()
            self.assertIn('tools/release_candidate/release_journal.py', str(verify(out)))
            output = io.StringIO()
            # Bootstrap must check the on-disk package, even when an interpreter cached a previously good import.
            script = out / 'tools/release_candidate/sprint04_v1/deploy_chain.py'
            with mock.patch.object(sys, 'argv', [str(script), '--config', str(out / 'absent.json')]), contextlib.redirect_stdout(output):
                with self.assertRaises(SystemExit) as stopped:
                    runpy.run_path(str(script), run_name='__main__')
            self.assertEqual(stopped.exception.code, 2)
            self.assertIn('TOOLCHAIN', output.getvalue())


if __name__ == '__main__':
    unittest.main()
