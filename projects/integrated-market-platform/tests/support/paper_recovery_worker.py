"""Disposable Sprint 03 process. Only test-created stores are accepted by the caller."""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from unittest.mock import patch

from market_platform_foundation.local_state.connection import LocalStateConnection
from market_platform_foundation.local_state.repository import LocalStateRepository
from market_platform_foundation.local_state.startup import ledger_from_session, session_record_from_ledger
from tests.trading_correctness.test_recovery_idempotency import submit


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--store", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--account", default="S03-SYNTHETIC-ACCOUNT")
    parser.add_argument("--wait")
    parser.add_argument("--hold")
    parser.add_argument("--hard-exit", action="store_true")
    parser.add_argument("--intent")
    parser.add_argument("--session")
    args = parser.parse_args()
    path = Path(args.store).resolve()
    # Never accept a live-looking store: every fixture contains a deliberate sentinel.
    if not (path.parent / "S03-DISPOSABLE").is_file():
        raise ValueError("DISPOSABLE_STORE_REQUIRED")
    result = dict(pid=os.getpid(), store=str(path), account=args.account, attempted_mutation="persist_paper_events")
    connection = LocalStateConnection(path, verify=False)
    repo = LocalStateRepository(connection)
    try:
        row = repo.load_session(args.session) if args.session else repo.latest_open_session()
        assert row is not None
        row["policy"] = json.loads(row["policy_json"])
        if row["paper_account_id"] != args.account:
            raise ValueError("SYNTHETIC_ACCOUNT_MISMATCH")
        if args.wait:
            deadline = time.monotonic() + 20
            while not Path(args.wait).exists():
                if time.monotonic() > deadline:
                    raise TimeoutError("fixture barrier")
                time.sleep(.02)
        repo.persist_paper_events(session=row, events=[], idempotency_index={})
        result["result"] = "OWNED"
        if args.intent:
            os.environ["IMP_PAPER_EXECUTION"] = "1"
            with patch("market_platform_foundation.local_state.startup.open_local_state", return_value=None):
                ledger = ledger_from_session(row, repo.load_events(row["session_id"]), repo.load_idempotency(row["session_id"]))
            ledger.persist_sink = lambda current, events: repo.persist_paper_events(
                session=session_record_from_ledger(current), events=events, idempotency_index=current.idempotency_index)
            submission = submit(ledger, args.intent)
            result.update(duplicate=submission["duplicate"], order_id=submission["order_id"],
                          orders=len(ledger.project_orders()), fills=len(ledger.project_fills()),
                          financial=ledger._project_ledger(), ownership=ledger.idempotency_index)
        Path(args.output).write_text(json.dumps(result), encoding="utf-8")
        if args.hold:
            deadline = time.monotonic() + 20
            while not Path(args.hold).exists():
                if time.monotonic() > deadline:
                    raise TimeoutError("fixture hold")
                time.sleep(.02)
        if args.hard_exit:
            os._exit(73)  # disposable process crash: no Python cleanup
    except ValueError as exc:
        result.update(result="DENIED", error=str(exc))
        Path(args.output).write_text(json.dumps(result), encoding="utf-8")
    finally:
        connection.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
