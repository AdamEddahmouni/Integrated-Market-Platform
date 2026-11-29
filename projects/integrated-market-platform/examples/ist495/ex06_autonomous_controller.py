"""Example 6 - the autonomous Paper controller, end to end, in a throwaway state folder.

Code: src/market_platform_foundation/ui_api/paper_automation.py -> PaperAutomationService
      (with the decision gate, pre-trade risk, simulator, ledger and accounting underneath)
Harness: tests/support/paper_automation_harness.py (controlled clock, feed and deterministic inference)

This re-creates the same "multi" scenario the recorded demo account was built from (AAPL win,
NVDA loss, MSFT flat, AMD refused for a missing quote), but in a temporary IMP_STATE_DIR that is
deleted afterwards. It never touches the demo account, its ports or its files.
"""
import os
import unittest

from _common import title


from tests.trading_correctness.test_paper_automation import AutoBase  # noqa: E402
from market_platform_foundation.xa01.compatibility import register_equity  # noqa: E402


def money(minor):
    return "n/a" if minor is None else f"${int(minor) / 100:,.2f}"


class ControllerWalkthrough(AutoBase):
    def test_walkthrough(self):
        title("Example 6 - autonomous controller: ENTER -> HOLD -> EXIT, a loss, a flat trade, a refusal")
        print(f"Isolated state folder: {os.environ['IMP_STATE_DIR']}")
        for symbol in ("AAPL", "NVDA", "MSFT", "AMD"):
            register_equity(symbol=symbol)
        a = self.auto

        def actions(result):
            return [(x.get("action"), x.get("outcome"), x.get("side"), x.get("quantity"),
                     x.get("filled_quantity"), x.get("reason") or x.get("blocker"))
                    for x in result.get("actions", [])]

        def episode(symbol, entry, hold, exit_, first):
            print(f"\n--- {symbol}: entry quote {entry}, then {hold}, then {exit_} (thesis reverses) ---")
            a.quote(symbol, entry, 2)
            a.opportunity(symbol)
            if first:
                print("  start:", a.go()["status"])
                a.cycle()
            else:
                a.cycle(1800)
            a.select(symbol)
            print("  cycle: adopt selection, decide, preview ->", actions(a.cycle()))
            print("  cycle: submit at risk-approved size      ->", actions(a.cycle()))
            print("  position:", {k: a.position(symbol)[k] for k in ("quantity", "side")})
            a.quote(symbol, hold, 2)
            a.cycle(400)
            print("  cycle: re-evaluate ->", a.actions.history(symbol)[0]["action_state"])
            a.quote(symbol, exit_, -2)
            print("  cycle: thesis reversed ->", actions(a.cycle(400)))
            print("  position after exit:", a.position(symbol))

        episode("AAPL", 150, 151, 153, first=True)
        episode("NVDA", 100, 101, 99, first=False)
        episode("MSFT", 200, 200, 200, first=False)

        print("\n--- AMD: candidate selected, but its quote is unavailable ---")
        a.quote("AMD", 50, 2)
        a.ai.no_quote.add("AMD")
        a.opportunity("AMD")
        a.cycle(1800)
        a.select("AMD")
        a.cycle()
        a.cycle()
        latest = a.actions.history("AMD")[0]
        print("  decision:", latest.get("action_state"), "| blockers:", latest.get("blocker_codes"))
        print("  AMD position:", a.position("AMD"), "| AMD orders:",
              [o for o in a.orders() if o.get("instrument_id") == "AMD"])
        a.ai.no_quote.clear()

        report = a.service.report()
        valuation = self.store.paper_ledger.project_valuation()
        print("\n--- Report ---")
        print("  fills:", report["fills"]["count"], "| realized:", money(report["outcomes"]["realized_pnl_minor"]),
              "| costs:", money(report["fills"]["costs_minor"]))
        print("  decisions by origin:", report["decisions"]["by_origin"])
        print("  evidence class:", report["evidence_class"])
        print("  equity:", money(valuation.get("equity_minor")), "| return_bps:", valuation.get("return_bps"),
              "(whole basis points, truncated toward zero)")
        for t in self.store.paper_ledger.project_trades():
            print("  trade:", {k: t.get(k) for k in ("instrument_id", "side", "filled_quantity", "fill_price_display", "position_effect",
                                                    "fill_kind", "realized_pnl_delta_minor") if k in t})


if __name__ == "__main__":
    unittest.main(argv=["ex06"], verbosity=1)
