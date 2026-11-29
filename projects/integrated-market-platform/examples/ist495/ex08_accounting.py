"""Example 8 - financial accounting.

Code: src/market_platform_foundation/portfolio/accounting.py -> exact_decimal, notional, realized_pnl_on_close
      src/market_platform_foundation/paper/ledger.py -> return_bps rule (project_valuation)
Shows: exact decimal arithmetic for the three recorded round trips, the +$8 total, and why the
portfolio page shows 0.00% return: the stored metric is whole basis points truncated toward zero.
"""
from decimal import Decimal

from _common import title

from market_platform_foundation.portfolio.accounting import (
    AccountingError, exact_decimal, notional, realized_pnl_on_close,
)

title("Example 8 - exact accounting for the recorded round trips")
trips = [("AAPL", 6, "150", "153"), ("NVDA", 10, "100", "99"), ("MSFT", 5, "200", "200")]
total = Decimal(0)
print(f"{'Symbol':<6} {'Qty':>4} {'Buy':>7} {'Sell':>7} {'Cost':>10} {'Proceeds':>10} {'Realized':>9}")
for symbol, qty, buy, sell in trips:
    pnl = realized_pnl_on_close(instrument_kind="TRADABLE_SECURITY", entry_price=buy, exit_price=sell, quantity=qty)
    total += pnl
    print(f"{symbol:<6} {qty:>4} {buy:>7} {sell:>7} {notional(qty, buy):>10} {notional(qty, sell):>10} {pnl:>9}")
print(f"{'Total realized':<48} {total:>9}")

initial_minor, pnl_minor = 10_000_000, int(total * 100)   # $100,000.00 and the P&L, in cents
magnitude = (abs(pnl_minor) * 10_000) // initial_minor     # same rule as PaperExecutionLedger.project_valuation
return_bps = magnitude if pnl_minor >= 0 else -magnitude
print(f"\nEquity: ${(initial_minor + pnl_minor) / 100:,.2f}")
print(f"Exact return: {Decimal(pnl_minor) / initial_minor * 100:.3f}%  ->  stored return_bps = {return_bps}"
      f"  ->  displayed {return_bps / 100:.2f}%")

print("\nFloats are refused at the accounting boundary (money is never binary floating point):")
try:
    exact_decimal(0.1 + 0.2, field_name="price")
except AccountingError as exc:
    print(f"  exact_decimal(0.1 + 0.2) -> {exc.code}: {exc}")
print(f"  exact_decimal('0.30')     -> {exact_decimal('0.30')}")
