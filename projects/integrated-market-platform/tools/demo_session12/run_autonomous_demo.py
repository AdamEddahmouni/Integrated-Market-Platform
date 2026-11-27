#!/usr/bin/env python3
"""Drive the real autonomous Paper controller into the durable demo state.

SOFTWARE_CONTROLLED: production controller, Action Decision gate, risk engine,
preview/submit route, simulator, ledger, experiment service and SQLite
persistence are used. Only clock, feed, provider health, screener evidence,
inference and the full-universe run tracker are controlled fixtures (AUTO-01
harness). No broker/Live path is reachable and nothing is market truth.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from demo_config import APP, REPO_EVIDENCE, bootstrap, install_network_guard, paths_for, write_json


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep-state", action="store_true")
    parser.add_argument("--launch-session", default=None,
                        help="unique launcher session token used for process-ownership verification")
    args = parser.parse_args()
    paths = bootstrap("paper", fresh=not args.keep_state, session=args.launch_session)
    guard = install_network_guard()

    from market_platform_foundation.local_state.startup import reset_local_state_for_tests
    from market_platform_foundation.local_state.paper_experiments import reset_paper_experiment_repository_for_tests
    from market_platform_foundation.ui_api.store import ReplayStore
    from market_platform_foundation.xa01.compatibility import register_equity
    from tests.intelligence.test_reevaluation import Clock
    from tests.support.paper_automation_harness import Automation, ClockedFeed, experiment

    reset_local_state_for_tests()
    reset_paper_experiment_repository_for_tests()
    for symbol in ("AAPL", "NVDA", "MSFT"):
        register_equity(symbol=symbol)

    store = ReplayStore(collection_root=APP.parent)
    store.load()
    store.mode = "PAPER"
    experiment(store)

    # Real epoch base: the persisted lease must be comparable with the serving
    # process's clock so the controller can hand off cleanly on restart.
    clock = Clock(time.time())
    feed = ClockedFeed(clock)
    patcher = feed.patched()
    patcher.__enter__()
    auto = Automation(store, clock=clock, feed=feed)
    steps: list[dict] = []

    def step(stage: str, result) -> None:
        steps.append({"stage": stage, "result": json.loads(json.dumps(result, default=str))})

    try:
        auto.quote("AAPL", 150, 2)
        auto.opportunity("AAPL")
        step("start", auto.go())
        step("cycle-1-intake", auto.cycle())
        step("select", {"run_id": auto.select("AAPL")})
        step("cycle-2-defer", auto.cycle())
        step("cycle-3-submit", auto.cycle())
        entry = auto.position("AAPL")
        auto.quote("AAPL", 151, 2)
        step("cycle-4-hold", auto.cycle(400))
        auto.quote("AAPL", 153, -2)
        step("cycle-5-exit", auto.cycle(400))
        step("cycle-6-idle", auto.cycle(400))
        report = auto.service.report()
        status = auto.service.status()
        record = {
            "schema_version": "imp-autonomous-demo-session12/1.0.0",
            "evidence_class": "SOFTWARE_CONTROLLED_FIXTURE_AUTONOMOUS_PAPER",
            "controller": "production PaperAutomationService with AUTO-01 controlled fixtures",
            "statement": report.get("statement"),
            "entry_position": entry,
            "final_position": auto.position("AAPL"),
            "orders": auto.orders(),
            "events": auto.events(),
            "report": report,
            "status": status,
            "steps": steps,
            "state_dir": str(paths["state"]),
            "network_guard": guard,
            "launch_session": args.launch_session,
        }
        write_json(REPO_EVIDENCE / "AUTONOMOUS-DEMO-SESSION12.json", record)
        # Hand the stopped fixture process's lease back so the serving process
        # can resume the same recorded policy instead of reporting a stale owner.
        auto.service.repository.release_lease(status["account_id"], auto.service.owner_id)
        try:
            auto.reevaluation.stop()
        except ValueError as exc:
            # The controller may own the loop as its external driver; release its
            # persisted lease directly so the serving process can take it over.
            loop = auto.reevaluation.bound_loop_id or auto.reevaluation._loop()
            loop_id = loop["loop_id"] if isinstance(loop, dict) else loop
            auto.reevaluation.repository.release_lease(loop_id, auto.reevaluation.owner_id)
        print(json.dumps({
            "status": status.get("status"), "orders": len(auto.orders()),
            "fills": report.get("fills", {}).get("count"),
            "realized_minor": report.get("outcomes", {}).get("realized_pnl_minor"),
            "entry_quantity": (entry or {}).get("quantity"),
            "final_position": auto.position("AAPL"), "state_dir": str(paths["state"]),
        }, indent=2, default=str))
        return 0
    finally:
        patcher.__exit__(None, None, None)


if __name__ == "__main__":
    sys.exit(main())
