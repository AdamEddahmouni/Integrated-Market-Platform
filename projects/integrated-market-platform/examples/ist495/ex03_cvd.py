"""Example 3 - trade-side classification and CVD.

Code: src/market_platform_foundation/order_flow/aggressor.py -> classify_trade
      src/market_platform_foundation/order_flow/cvd.py -> compute_cvd_series, compute_cvd_state
Shows: how a trade is labelled buyer- or seller-initiated, with a source and confidence, and how
signed volume accumulates into cumulative volume delta with a "how much was classified" figure.
"""
from _common import title

from market_platform_foundation.order_flow.aggressor import classify_trade
from market_platform_foundation.order_flow.cvd import compute_cvd_series, compute_cvd_state

title("Example 3 - aggressor classification and CVD")
T = "2026-11-27T15:00:00Z"
trades = [
    dict(trade_id="t1", price=100.05, quantity=200, bid=100.00, ask=100.05),   # at the ask
    dict(trade_id="t2", price=100.00, quantity=150, bid=100.00, ask=100.05),   # at the bid
    dict(trade_id="t3", price=100.06, quantity=300, prev_price=100.00),        # no quote, uptick
    dict(trade_id="t4", price=100.06, quantity=100),                           # no quote, no history
]
print(f"{'Trade':<5} {'Price':>7} {'Qty':>5} {'Side':<8} {'Signed':>7} {'Method':<10} Confidence")
signed = []
for t in trades:
    c = classify_trade(trade_timestamp=T, **t)
    signed.append(c.signed_volume)
    print(f"{c.trade_id:<5} {c.price:>7.2f} {int(c.quantity):>5} {c.aggressor_side.value:<8} "
          f"{c.signed_volume:>7.0f} {c.classification_method:<10} {c.classification_confidence}")
print(f"\nCVD series from those trades: {compute_cvd_series(signed)}")

bars = [
    {"bar_time": "2026-11-27T14:30:00Z", "delta": 400, "volume": 1000, "quality": "tick"},
    {"bar_time": "2026-11-27T14:31:00Z", "delta": -150, "volume": 800, "quality": "bvc"},
    {"bar_time": "2026-11-27T14:32:00Z", "delta": 250, "volume": 900, "quality": "tick"},
    {"bar_time": "2026-11-27T14:33:00Z", "delta": 0, "volume": 500, "quality": "neutral"},
]
state = compute_cvd_state(bars, rolling_window=2)
print("\nBar-level CVD state:")
for field in ("session_cvd", "rolling_cvd", "cvd_slope", "native_classification_fraction",
              "inferred_classification_fraction", "unknown_fraction", "cvd_confidence",
              "aggressive_buy_volume", "aggressive_sell_volume", "session_anchor"):
    print(f"  {field:<34} {getattr(state, field)}")
