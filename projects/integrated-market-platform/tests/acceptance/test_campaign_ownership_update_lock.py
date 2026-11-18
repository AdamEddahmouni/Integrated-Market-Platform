"""SOFTWARE_CONTROLLED contract: ownership read-modify-write is serialized across processes.

The poller registers itself, ``register-child`` adds a role, the supervisor refreshes its pid and the next cycle, and
``shutdown`` flips the arm status, each by rewriting the whole ownership record. Without serialization one of two
concurrent writers was lost (a FULL run read a registered poller as ``"registered": false`` / PROCESS_DEAD).

Not market evidence. Disposable state only. Execution stays BLOCKED.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from supervision_processes import remove_tree  # noqa: E402

from market_platform_foundation.platform.operator_diagnostics import campaign_supervision  # noqa: E402
from market_platform_foundation.platform.operator_diagnostics.campaign_supervision import (  # noqa: E402
    CampaignOwnership,
    ProcessIdentity,
    ownership_path,
    read_ownership,
    update_ownership,
    write_ownership,
)

WRITERS = 6
UPDATES_PER_WRITER = 5

_WRITER = """
import sys, time
from pathlib import Path
sys.path[:0] = [{src!r}, {root!r}]
from market_platform_foundation.platform.operator_diagnostics.campaign_supervision import (
    ProcessIdentity, update_ownership,
)
state, writer, go = sys.argv[1], int(sys.argv[2]), Path(sys.argv[3])
while not go.exists():
    time.sleep(0.005)
for n in range({updates}):
    role = f"w{{writer}}-{{n}}"
    update_ownership(state, lambda o: setattr(o, "child_processes", o.child_processes + [ProcessIdentity(role=role, pid=writer)]))
"""


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _armed(state: Path) -> None:
    write_ownership(
        CampaignOwnership(
            campaign_id="SW-OWNERSHIP-LOCK",
            runtime_sha="dddddddddddddddddddddddddddddddddddddddd",
            supervisor_pid=os.getpid(),
            supervisor_identity="imp-campaign-supervisor",
            child_processes=[],
            arm_timestamp_utc=_utc(),
            observation_window_id="OBS-SW",
            expected_poll_cadence_seconds=30.0,
            expected_next_cycle_utc=_utc(),
            state_directory=str(state),
            arm_status="ARMED_RUNNING",
            required_roles=["supervisor"],
        )
    )


class OwnershipUpdateLockTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="imp-ownership-lock-", ignore_cleanup_errors=True)
        self.state = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(remove_tree, self.state)
        _armed(self.state)
        path = ownership_path(self.state)
        self.lock = path.with_name(path.name + ".lock")

    def test_concurrent_writers_in_separate_processes_lose_no_update(self) -> None:
        script = self.state / "writer.py"
        script.write_text(
            _WRITER.format(src=str(ROOT / "src"), root=str(ROOT), updates=UPDATES_PER_WRITER), encoding="utf-8"
        )
        go = self.state / "go"
        writers = [
            subprocess.Popen([sys.executable, str(script), str(self.state), str(index), str(go)],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            for index in range(WRITERS)
        ]
        go.write_text("go", encoding="utf-8")
        for writer in writers:
            out, err = writer.communicate(timeout=120)
            self.assertEqual(writer.returncode, 0, msg=out + err)
        ownership = read_ownership(self.state)
        assert ownership is not None
        roles = sorted(child.role for child in ownership.child_processes)
        expected = sorted(f"w{w}-{n}" for w in range(WRITERS) for n in range(UPDATES_PER_WRITER))
        self.assertEqual(roles, expected)
        self.assertFalse(self.lock.exists())

    def test_a_later_field_change_keeps_an_earlier_shutdown(self) -> None:
        update_ownership(self.state, lambda o: setattr(o, "arm_status", "CLEAN_SHUTDOWN"))
        # A supervisor holding a pre-shutdown copy only expresses its own change.
        update_ownership(self.state, lambda o: setattr(o, "supervisor_pid", 4242))
        ownership = read_ownership(self.state)
        assert ownership is not None
        self.assertEqual(ownership.arm_status, "CLEAN_SHUTDOWN")
        self.assertEqual(ownership.supervisor_pid, 4242)

    def test_lock_left_by_a_killed_holder_is_broken_once_stale(self) -> None:
        self.lock.write_text("999999\n", encoding="ascii")
        aged = time.time() - campaign_supervision.OWNERSHIP_LOCK_STALE_SECONDS - 5
        os.utime(self.lock, (aged, aged))
        updated = update_ownership(self.state, lambda o: setattr(o, "child_processes", [ProcessIdentity(role="api", pid=1)]))
        self.assertIsNotNone(updated)
        self.assertFalse(self.lock.exists())

    def test_a_live_lock_is_waited_for_then_refused_visibly(self) -> None:
        self.lock.write_text(f"{os.getpid()}\n", encoding="ascii")
        with mock.patch.object(campaign_supervision, "OWNERSHIP_LOCK_WAIT_SECONDS", 0.3):
            with self.assertRaises(OSError):
                update_ownership(self.state, lambda o: setattr(o, "arm_status", "CLEAN_SHUTDOWN"))
        ownership = read_ownership(self.state)
        assert ownership is not None
        self.assertEqual(ownership.arm_status, "ARMED_RUNNING")
        self.lock.unlink()

    def test_create_refused_while_an_unlink_is_pending_is_retried(self) -> None:
        real_open = os.open
        refusals = iter([PermissionError(13, "Permission denied")] * 2)

        def _open(path, flags, *args):
            for exc in refusals:
                raise exc
            return real_open(path, flags, *args)

        with mock.patch.object(campaign_supervision.os, "open", side_effect=_open):
            updated = update_ownership(self.state, lambda o: setattr(o, "arm_status", "CLEAN_SHUTDOWN"))
        assert updated is not None
        self.assertEqual(updated.arm_status, "CLEAN_SHUTDOWN")
        self.assertFalse(self.lock.exists())

    def test_a_lasting_permission_error_is_raised_after_the_wait(self) -> None:
        with mock.patch.object(campaign_supervision, "OWNERSHIP_LOCK_WAIT_SECONDS", 0.1), mock.patch.object(
            campaign_supervision.os, "open", side_effect=PermissionError(13, "Permission denied")
        ):
            with self.assertRaises(PermissionError):
                update_ownership(self.state, lambda o: setattr(o, "arm_status", "CLEAN_SHUTDOWN"))

    def test_lock_is_released_when_the_change_raises(self) -> None:
        def _boom(_: CampaignOwnership) -> None:
            raise ValueError("refused")

        with self.assertRaises(ValueError):
            update_ownership(self.state, _boom)
        self.assertFalse(self.lock.exists())
        self.assertIsNotNone(update_ownership(self.state, lambda o: None))

    def test_missing_ownership_is_reported_not_created(self) -> None:
        ownership_path(self.state).unlink()
        self.assertIsNone(update_ownership(self.state, lambda o: setattr(o, "arm_status", "CLEAN_SHUTDOWN")))
        self.assertFalse(ownership_path(self.state).exists())
        self.assertFalse(self.lock.exists())


if __name__ == "__main__":
    unittest.main()
