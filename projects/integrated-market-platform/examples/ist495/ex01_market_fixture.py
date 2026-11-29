"""Example 1 - market-data processing with the controlled demo fixture.

Code: tools/demo_session12/controlled_market.py -> ControlledSource, ControlledBarsService
Shows: the screener rows and deterministic OHLCV bars the recorded demo is built on,
and the CONTROLLED_FIXTURE label that keeps them from being shown as market truth.
"""
from _common import show, title

from controlled_market import ControlledBarsService, ControlledSource
from market_platform_foundation.ui_api.screener_projections import SCREENER_COLUMNS

title("Example 1 - controlled market fixture")
export = ControlledSource().fetch_export(filter_expr="", columns=SCREENER_COLUMNS)
print(f"Screener export: success={export['success']}, rows={len(export['rows'])}")
print(f"{'Symbol':<6} {'Price':>9} {'Chg %':>6} {'Short float %':>14} {'Rel vol':>8}")
for row in export["rows"]:
    print(f"{row.ticker:<6} {row.price:>9.2f} {row.change_pct:>6.2f} {row.short_float_pct:>14.2f} {row.rel_volume:>8.1f}")

# A screen is just a rule over these rows. Same rule shape as the Screener's sort/filter.
movers = sorted((r for r in export["rows"] if r.change_pct > 1.0), key=lambda r: r.change_pct, reverse=True)
print(f"\nFilter change > 1%, sorted by change: {[r.ticker for r in movers]}")

series = ControlledBarsService().read("NVDA", timeframe="5m", scope="EXTENDED")
bars = series.bars
print(f"\nNVDA 5-minute bars: {len(bars)} (state={series.state})")
for bar in bars[-3:]:
    print(f"  O {bar.open:>7.2f}  H {bar.high:>7.2f}  L {bar.low:>7.2f}  C {bar.close:>7.2f}  "
          f"V {int(bar.volume):>7}  session={bar.session}")
missing = ControlledBarsService().read("ZZZZ")
show("Unknown symbol", {"state": missing.state, "reason": missing.reason, "bars": len(missing.bars)})
