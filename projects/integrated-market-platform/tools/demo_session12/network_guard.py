"""Smoke-only network guard for a served application on loopback (copy of the rehearsal guard).

The server must accept loopback connections, so binding and accepting are allowed. Every
outbound connection or datagram, and every name lookup that is not loopback, is logged and refused.
"""
import os
import sys

_LOG = os.environ.get("PF01_NETWORK_LOG")
_LOCAL = {"127.0.0.1", "localhost", "::1", "", None}


def _hook(event, args):
    if event in {"socket.connect", "socket.sendto"}:
        detail = repr(args[1:])
    elif event in {"socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"}:
        if args and args[0] in _LOCAL:
            return
        detail = repr(args[:2])
    else:
        return
    with open(_LOG, "a", encoding="utf-8") as handle:
        handle.write(f"{os.getpid()} {event} {detail}\n")
    raise ConnectionRefusedError("SMOKE_NETWORK_DENIED")  # an OSError: callers treat it as an unreachable host


if _LOG:
    sys.addaudithook(_hook)
