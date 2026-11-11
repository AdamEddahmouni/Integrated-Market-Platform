"""A hermetic test fails closed instead of dialling the live OpenD gateway.

On the development workstation ``127.0.0.1:11111`` is the production OpenD daemon.
An offline tier run must never read from it: the helpers below point at a closed
loopback port, and this guard turns an accidental dial into an assertion.
"""

from __future__ import annotations

import socket
import unittest

from tests.support.hermetic_environment import (
    PRODUCTION_OPEND_PORT,
    UNREACHABLE_LOOPBACK_PORT,
    refuse_production_opend,
    unreachable_opend_env,
)


class ProductionOpenDGuardTests(unittest.TestCase):
    def test_the_guard_refuses_the_production_gateway(self) -> None:
        refused: list[tuple[str, int]] = []
        with self.assertRaises(AssertionError) as caught:
            with refuse_production_opend() as seen:
                refused = seen
                socket.create_connection(("127.0.0.1", PRODUCTION_OPEND_PORT), timeout=0.05)
        self.assertIn("production OpenD gateway", str(caught.exception))
        self.assertEqual(refused, [("127.0.0.1", PRODUCTION_OPEND_PORT)])

    def test_the_guard_allows_a_hermetic_loopback_port(self) -> None:
        with refuse_production_opend() as refused:
            sock = socket.socket()
            try:
                with self.assertRaises(OSError):  # nothing listens on the closed port
                    sock.connect(("127.0.0.1", int(UNREACHABLE_LOOPBACK_PORT)))
            finally:
                sock.close()
        self.assertEqual(refused, [])

    def test_unreachable_env_is_what_the_provider_reads(self) -> None:
        from market_platform_foundation.market_data.live_config import moomoo_port

        with unreachable_opend_env():
            self.assertEqual(moomoo_port(), int(UNREACHABLE_LOOPBACK_PORT))
        self.assertNotEqual(int(UNREACHABLE_LOOPBACK_PORT), PRODUCTION_OPEND_PORT)


if __name__ == "__main__":
    unittest.main()
