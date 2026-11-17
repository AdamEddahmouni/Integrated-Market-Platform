"""Sprint 04 (REL-14): the keeper never starts a half-installed tree, and with no release pending its emergency
recovery is unchanged. Fakes and disposable journals only; no live keeper, service or store is touched."""
import json
import unittest
from unittest import mock

from tests.platform.test_imp_keeper import KeeperCase
from tools.platform import imp_keeper
from tools.platform.imp_keeper import TICK_SECONDS
from tools.release_candidate import release_journal as J

SERVING, CANDIDATE = 'a' * 40, 'b' * 40


class KeeperReleaseGateTests(KeeperCase):
    def identity(self, revision):
        self.paths.app.mkdir(parents=True, exist_ok=True)
        (self.paths.app / 'BUILD-IDENTITY.json').write_text(json.dumps({'source_revision': revision}), encoding='utf-8')

    def journal(self, *phases):
        body = J.begin(self.paths.app, from_revision=SERVING, release='rehearsal',
                       packages=[{'name': 'only', 'commit': CANDIDATE, 'manifest_sha256': 'f' * 64,
                                  'preimage_dir': str(self.paths.app.parent / 'pre')}],
                       preflight_sha256='1' * 64, financial_checkpoint_sha256='2' * 64)
        current = J.PREPARED
        for phase in phases:
            J.advance(self.paths.app, release_id=body['release_id'], expected=current, phase=phase)
            current = phase
        return body

    def everything_down(self):
        self.ops.collector_running, self.ops.answering = False, False

    def test_with_no_release_pending_a_dead_platform_and_collector_are_still_recovered(self):
        self.everything_down()
        keeper = self.keeper()
        self.run_until(keeper, lambda: self.ops.actions('platform_start') and self.ops.actions('collector_spawn'))
        self.assertEqual(self.log('RELEASE'), [])

    def test_emergency_recovery_is_not_a_planned_release_a_stale_receipt_does_not_block_it(self):
        # A planned release refuses on an expired receipt (release_preflight.receipt_gate); the keeper's unattended
        # recovery keeps its own rule: restart, and wait while a whole-store check is visibly running.
        self.ops.receipt_age = None
        self.everything_down()
        keeper = self.keeper()
        self.run_until(keeper, lambda: self.ops.actions('platform_start'))
        self.assertEqual(self.log('RELEASE'), [])

    def test_an_install_killed_mid_way_withholds_collector_and_platform_starts_but_not_opend(self):
        self.identity(SERVING)
        self.journal(J.INSTALLING)
        self.everything_down()
        self.ops.opend_running = False
        keeper = self.keeper()
        self.run_ticks(keeper, 40)
        self.assertEqual(self.ops.actions('collector_spawn'), [])
        self.assertEqual(self.ops.actions('platform_start'), [])
        self.assertTrue(self.ops.actions('opend_launch'))  # not IMP source: still recovered
        withheld = self.log('RELEASE', 'WITHHELD')
        self.assertEqual(len(withheld), 1)  # recorded once, not every tick
        self.assertEqual(withheld[0]['cause'], 'INCOMPLETE:RELEASE_INSTALLING')

    def test_an_apply_marker_without_any_journal_withholds_starts(self):
        J.durable_write(J.apply_marker_path(self.paths.app), {'release': 'by-hand', 'commit': CANDIDATE, 'preimage_dir': 'x'})
        self.everything_down()
        self.run_ticks(self.keeper(), 20)
        self.assertEqual(self.ops.actions('platform_start'), [])
        self.assertEqual(self.log('RELEASE', 'WITHHELD')[0]['cause'], 'INCOMPLETE:APPLY_IN_PROGRESS')

    def test_a_verified_tree_may_start_but_only_with_the_identity_the_journal_names(self):
        self.journal(J.INSTALLING, J.FILES_APPLIED, J.VERIFIED)
        self.identity(SERVING)  # files say VERIFIED, identity says the old revision: something is inconsistent
        self.everything_down()
        keeper = self.keeper()
        self.run_ticks(keeper, 10)
        self.assertEqual(self.ops.actions('platform_start'), [])
        self.assertTrue(self.log('RELEASE', 'WITHHELD')[0]['cause'].startswith('IDENTITY_CONFLICT'))
        self.identity(CANDIDATE)
        self.run_until(keeper, lambda: self.ops.actions('platform_start'))
        self.assertEqual(len(self.log('RELEASE', 'CLEARED')), 1)

    def test_a_malformed_journal_withholds_and_repeated_inspection_changes_nothing(self):
        J.journal_path(self.paths.app).parent.mkdir(parents=True)
        J.journal_path(self.paths.app).write_text('{"schema": "imp-release-journal/1", "phase": "COMMITTED"', encoding='utf-8')
        before = J.journal_path(self.paths.app).read_bytes()
        self.everything_down()
        self.run_ticks(self.keeper(), 30)
        self.assertEqual(self.ops.actions('platform_start'), [])
        self.assertEqual(J.journal_path(self.paths.app).read_bytes(), before)
        self.assertEqual([e['cause'] for e in self.log('RELEASE')], ['MALFORMED:JOURNAL_UNREADABLE'])

    def test_rolled_back_and_committed_releases_allow_recovery(self):
        for final, revision in ((J.ROLLED_BACK, SERVING), (J.COMMITTED, CANDIDATE)):
            with self.subTest(final=final):
                self.setUp()
                self.identity(revision)
                if final == J.ROLLED_BACK:
                    self.journal(J.INSTALLING, J.ROLLBACK_REQUIRED, J.ROLLED_BACK)
                else:
                    self.journal(J.INSTALLING, J.FILES_APPLIED, J.VERIFIED, J.RECOVERY_CHECKED, J.COMMITTED)
                self.everything_down()
                self.run_until(self.keeper(), lambda: self.ops.actions('platform_start'))
                self.assertEqual(self.log('RELEASE'), [])

    def test_a_keeper_that_cannot_import_the_journal_module_withholds_when_release_state_exists(self):
        # e.g. the release introducing release_journal.py killed after the keeper was copied and before the module
        self.journal(J.INSTALLING)
        self.everything_down()
        with mock.patch.object(imp_keeper, 'release_journal', None):
            self.run_ticks(self.keeper(), 20)
        self.assertEqual(self.ops.actions('platform_start'), [])
        self.assertEqual(self.ops.actions('collector_spawn'), [])
        self.assertTrue(self.log('RELEASE', 'WITHHELD')[0]['cause'].startswith('JOURNAL_SUPPORT_UNAVAILABLE:'))

    def test_without_the_journal_module_and_without_release_state_recovery_is_unchanged(self):
        self.everything_down()
        with mock.patch.object(imp_keeper, 'release_journal', None):
            self.run_until(self.keeper(), lambda: self.ops.actions('platform_start') and self.ops.actions('collector_spawn'))
        self.assertEqual(self.log('RELEASE'), [])

    def test_an_inspection_that_raises_withholds_instead_of_guessing(self):
        self.everything_down()
        with mock.patch.object(J, 'inspect', side_effect=OSError('disk')):
            self.run_ticks(self.keeper(), 20)
        self.assertEqual(self.ops.actions('platform_start'), [])
        self.assertEqual([e['cause'] for e in self.log('RELEASE')], ['UNREADABLE:OSError'])

    def test_a_finished_release_superseded_outside_the_journal_does_not_stop_recovery(self):
        self.identity('c' * 40)  # deployed later by a path that keeps no journal
        self.journal(J.INSTALLING, J.FILES_APPLIED, J.VERIFIED, J.RECOVERY_CHECKED, J.COMMITTED)
        self.everything_down()
        self.run_until(self.keeper(), lambda: self.ops.actions('platform_start'))
        self.assertEqual(self.log('RELEASE'), [])

    def test_a_paused_keeper_does_not_even_read_the_journal(self):
        self.journal(J.INSTALLING)
        self.paths.paused_file.parent.mkdir(parents=True, exist_ok=True)
        self.paths.paused_file.write_text('', encoding='utf-8')
        self.everything_down()
        self.run_ticks(self.keeper(), 5, step=TICK_SECONDS)
        self.assertEqual(self.log('RELEASE'), [])


if __name__ == '__main__':
    unittest.main()
