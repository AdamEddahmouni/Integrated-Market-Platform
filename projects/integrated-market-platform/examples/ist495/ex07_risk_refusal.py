"""Example 7 - pre-trade risk admission, the simulator and the ledger.

Code: src/market_platform_foundation/paper/execution.py -> submit_interactive_order
      (_enforce_pretrade_admission, then execute_order_intent)
      src/market_platform_foundation/execution/simulator.py -> BarConservativeSimulator
      src/market_platform_foundation/paper/ledger.py -> PaperExecutionLedger (in memory here)
Shows: the same submit path the Paper UI uses, on an in-memory ledger with no database. A normal
buy fills against a completed bar and is stamped as simulated; a sell larger than the position
(an uncovered short), a buy larger than policy allows, and LIVE execution are refused.
"""
from _common import title

from market_platform_foundation.execution.fill_model import FillModelLiveForbidden
from market_platform_foundation.paper.execution import submit_interactive_order
from market_platform_foundation.paper.ledger import PaperExecutionLedger
from market_platform_foundation.risk.policy import DEFAULT_RISK_POLICY

BARS = [{"available_time": 1000, "normalized_event_id": "bar-1",
         "bar_payload": {"open": "100.0000", "high": "101.0000", "low": "99.0000", "close": "100.0000",
                         "volume": 10000}}]


def ledger(mode="INTERNAL_SIMULATION", authority="PAPER_ONLY"):
    # Portfolio-scoped like the demo account (an experiment id), $100,000 starting cash, shorts off.
    policy = dict(DEFAULT_RISK_POLICY, initial_cash_minor=10_000_000)
    return PaperExecutionLedger.open_session(replay_session_id=f"ist495-{mode}", instrument_id="NVDA", policy=policy,
                                             experiment_id="PPE-IST495-EXAMPLE",
                                             symbol="NVDA", execution_mode=mode, execution_authority=authority)


def attempt(label, book, side, qty):
    try:
        result = submit_interactive_order(ledger=book, bars=BARS, symbol="NVDA", instrument_id="NVDA", side=side,
                                          quantity=qty, observation_time=500, client_order_id=label,
                                          idempotency_key=label)
    except FillModelLiveForbidden as exc:
        print(f"{label:<36} -> REFUSED {exc}")
        return
    except ValueError as exc:
        print(f"{label:<36} -> REFUSED by pre-trade admission: {exc}")
        return
    order = result.get("order") or {}
    fill = result.get("fill") or {}
    print(f"{label:<36} -> order {order.get('state')}")
    if fill:
        print(f"{'':<39}fill {fill.get('fill_quantity')} @ {fill.get('fill_price_minor')} minor units, "
              f"mode={fill.get('execution_mode')}, is_market_truth={fill.get('is_market_truth')}, "
              f"model={fill.get('fill_model_registry_id')}")
    print(f"{'':<39}position now {book.position_shares_for('NVDA')} shares")


title("Example 7 - pre-trade risk admission and simulated fills")
paper = ledger()
print(f"Account: cash {paper.project_account()['cash_minor'] / 100:,.2f}, mode {paper.execution_mode}\n")
attempt("1) buy 10 NVDA", paper, "BUY", 10)
attempt("2) sell 15 NVDA (only 10 held)", paper, "SELL", 15)
attempt("3) buy 5,000 NVDA (over the limits)", paper, "BUY", 5000)
attempt("4) sell 10 NVDA (close the position)", paper, "SELL", 10)
attempt("5) buy 1 NVDA on a LIVE ledger", ledger("LIVE", "BLOCKED"), "BUY", 1)
