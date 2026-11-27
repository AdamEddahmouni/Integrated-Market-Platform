#!/usr/bin/env python3
"""Drive the real autonomous Paper controller into durable isolated demo state.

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

from demo_config import APP, EVIDENCE_ROOT, bootstrap, install_network_guard, paths_for, write_json


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep-state", action="store_true")
    parser.add_argument("--scenario", choices=("aapl", "multi"), default="aapl",
                        help="aapl preserves the original entry/HOLD/exit demo; multi adds loss, flat and refusal evidence")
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
    for symbol in ("AAPL", "NVDA", "MSFT", "AMD"):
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
    try:
        auto = Automation(store, clock=clock, feed=feed)
        steps: list[dict] = []
        episodes: list[dict] = []
        refusals: list[dict] = []

        def step(stage: str, result) -> None:
            steps.append({"stage": stage, "result": json.loads(json.dumps(result, default=str))})

        def start_selection(symbol: str, *, first: bool) -> None:
            if first:
                step("start", auto.go())
                step(f"{symbol}-cycle-1-intake", auto.cycle())
            else:
                step(f"{symbol}-cycle-1-intake", auto.cycle(1800))
            active = auto.service.status().get("universe", {}).get("active_run_id")
            if not active:
                raise RuntimeError(f"CONTROLLED_UNIVERSE_RUN_NOT_STARTED:{symbol}")
            step(f"{symbol}-select", {"run_id": auto.select(symbol)})

        def run_episode(symbol: str, entry_price: float, hold_price: float, exit_price: float,
                        *, first: bool = False) -> None:
            auto.quote(symbol, entry_price, 2)
            auto.opportunity(symbol)
            start_selection(symbol, first=first)
            step(f"{symbol}-cycle-2-defer", auto.cycle())
            step(f"{symbol}-cycle-3-submit", auto.cycle())
            entered = auto.position(symbol)
            if not entered:
                raise RuntimeError(f"CONTROLLED_ENTRY_NOT_FILLED:{symbol}:{json.dumps(steps[-3:],default=str)[:12000]}")
            auto.quote(symbol, hold_price, 2)
            step(f"{symbol}-cycle-4-hold", auto.cycle(400))
            hold_decision = auto.actions.history(symbol)[0]
            auto.quote(symbol, exit_price, -2)
            step(f"{symbol}-cycle-5-exit", auto.cycle(400))
            step(f"{symbol}-cycle-6-idle", auto.cycle(400))
            episodes.append({
                "instrument_id": symbol,
                "entry_position": entered,
                "hold_decision": {
                    "decision_id": hold_decision.get("decision_id"),
                    "action_state": hold_decision.get("action_state"),
                    "position": hold_decision.get("position"),
                },
                "final_position": auto.position(symbol),
                "orders": [order for order in auto.orders() if order.get("instrument_id") == symbol],
            })

        run_episode("AAPL", 150, 151, 153, first=True)
        if args.scenario == "multi":
            run_episode("NVDA", 100, 101, 99)
            run_episode("MSFT", 200, 200, 200)
            auto.quote("AMD", 50, 2)
            auto.ai.no_quote.add("AMD")
            auto.opportunity("AMD")
            start_selection("AMD", first=False)
            refusals.append({"instrument_id": "AMD", "cycle": auto.cycle()})
            refusals.append({"instrument_id": "AMD", "cycle": auto.cycle()})
            refusals.append({"instrument_id": "AMD", "decision_history": auto.actions.history("AMD")})
            auto.ai.no_quote.clear()

        report = auto.service.report()
        status = auto.service.status()
        ledger = store.paper_ledger
        record = {
            "schema_version": "imp-autonomous-demo-session12/2.0.0",
            "scenario": args.scenario,
            "evidence_class": "SOFTWARE_CONTROLLED_FIXTURE_AUTONOMOUS_PAPER",
            "controller": "production PaperAutomationService with AUTO-01 controlled fixtures",
            "statement": report.get("statement"),
            "entry_position": episodes[0]["entry_position"],
            "final_position": episodes[0]["final_position"],
            "episodes": episodes,
            "refusals": refusals,
            "final_positions": [position for position in ledger.project_positions() if position.get("quantity")],
            "account": ledger.project_account(),
            "valuation": ledger.project_valuation(),
            "trades": ledger.project_trades(),
            "orders": auto.orders(),
            "events": auto.events(),
            "report": report,
            "status": status,
            "steps": steps,
            "state_dir": str(paths["state"]),
            "network_guard": guard,
            "launch_session": args.launch_session,
        }
        evidence_name = f"AUTONOMOUS-DEMO-SESSION16-{args.scenario}.json"
        write_json(EVIDENCE_ROOT / evidence_name, record)

        # Hand the stopped fixture process's lease back so the serving process
        # can resume the same recorded policy instead of reporting a stale owner.
        auto.service.repository.release_lease(status["account_id"], auto.service.owner_id)
        try:
            auto.reevaluation.stop()
        except ValueError:
            loop = auto.reevaluation.bound_loop_id or auto.reevaluation._loop()
            loop_id = loop["loop_id"] if isinstance(loop, dict) else loop
            auto.reevaluation.repository.release_lease(loop_id, auto.reevaluation.owner_id)
        print(json.dumps({
            "status": status.get("status"),
            "orders": len(auto.orders()),
            "fills": report.get("fills", {}).get("count"),
            "realized_minor": report.get("outcomes", {}).get("realized_pnl_minor"),
            "entry_quantity": episodes[0]["entry_position"].get("quantity"),
            "final_position": episodes[0]["final_position"],
            "state_dir": str(paths["state"]),
        }, indent=2, default=str))
        return 0
    finally:
        patcher.__exit__(None, None, None)


if __name__ == "__main__":
    sys.exit(main())
