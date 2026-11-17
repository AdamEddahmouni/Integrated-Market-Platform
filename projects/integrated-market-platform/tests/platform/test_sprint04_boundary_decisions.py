"""Cheap real boundary decisions: no installation, service or durable journal writes."""
import json
from pathlib import Path
import tempfile
import unittest

from tools.release_candidate import release_journal as J


class BoundaryDecisionTests(unittest.TestCase):
    def test_missing_journal_with_history_withholds_services(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            J.release_dir(target).mkdir(parents=True)
            (J.release_dir(target) / J.HISTORY).write_text('{"event":"PHASE","phase":"INSTALLING"}\n')
            status = J.inspect(target)
            self.assertFalse(status['may_start_services'], status)
            self.assertFalse(status['may_resume_paper'], status)

    def test_checkpoint_hash_is_recomputed_from_all_checkpoint_content(self):
        from tools.release_candidate.sprint04_v1 import binding
        validate = getattr(binding, 'checkpoint_valid', None)
        self.assertTrue(callable(validate), 'checkpoint content verification missing')
        from tools.release_candidate import financial_checkpoint as F
        body = {'schema': F.SCHEMA, 'status': 'COMPLETE', 'account_id': 'synthetic', 'sessions': {}}
        expected = F._sha(body)
        body['checkpoint_sha256'] = expected
        self.assertTrue(validate(body, expected))
        body['account_id'] = 'changed'
        self.assertFalse(validate(body, expected))

    def test_installer_completion_records_are_required_for_resume(self):
        from tools.release_candidate.sprint04_v1 import binding
        validate = getattr(binding, 'installation_problems', None)
        self.assertTrue(callable(validate), 'installer record validation missing')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = {'release': 'fixture', 'commit': '2' * 40}
            package = {'preimage_dir': str(root / 'undo'), 'commit': '2' * 40}
            self.assertIn('INSTALLATION_RECORD_INVALID', str(validate(root / 'app', package, manifest)))
            (root / 'undo').mkdir()
            (root / 'undo/APPLIED.json').write_text(json.dumps({'release': 'fixture', 'commit': '2' * 40,
                 'target': str(root / 'app'), 'complete': True}))
            self.assertEqual(validate(root / 'app', package, manifest), [])
            (root / 'undo/ROLLED_BACK.json').write_text('{}')
            self.assertIn('INSTALLATION_RECORD_INVALID', str(validate(root / 'app', package, manifest)))

    def test_package_paths_cannot_replace_release_control_files(self):
        from tests.platform.test_release_rehearsal import Chain
        from tools.release_candidate.sprint04_v1.binding import Operations
        from tools.release_candidate.controlled_release import ReleaseStop
        import hashlib
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            chain = Chain(root)
            p = chain.packages[0]
            m = p['manifest']
            m['files'].append({'path': '.local/release/JOURNAL.json', 'sha256': '0' * 64})
            path = p['rc'] / 'RC_MANIFEST.json'
            path.write_text(json.dumps(m))
            p['manifest_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
            ops = Operations({'target': str(chain.app), '_root': str(root), 'evidence_dir': str(root / 'evidence'),
                              'machine': {'path': str(root / 'machine.json')}}, owner=None)
            with self.assertRaisesRegex(ReleaseStop, 'UNSAFE_OR_DUPLICATE_MANIFEST_PATH'):
                ops._payload_problems(p)


if __name__ == '__main__':
    unittest.main()
