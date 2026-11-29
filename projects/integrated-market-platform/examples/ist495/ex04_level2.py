"""Example 4 - Level 2 order book.

Code: src/market_platform_foundation/order_flow/order_book/engine.py -> IncrementalOrderBook
Shows: building a book from depth updates, best bid/ask and spread, and the fail-closed rule:
a missing sequence number invalidates the book until it is explicitly reset.
"""
from _common import title

from market_platform_foundation.order_flow.order_book.contracts import (
    DepthOperation, DepthSide, build_depth_update,
)
from market_platform_foundation.order_flow.order_book.engine import IncrementalOrderBook

title("Example 4 - Level 2 order book with sequence checking")
book = IncrementalOrderBook("NVDA")


def apply(op, side=None, price=None, size=None, seq=None):
    r = book.apply(build_depth_update(instrument_id="NVDA", operation=op, side=side, price=price,
                                      size=size, sequence=seq))
    label = f"{op.value:<7} {side.value if side else '':<4} {price or '':>7} x {size or '':<4} seq={seq}"
    print(f"{label:<42} -> {r.outcome.value:<22} valid={r.book_valid} seq_state={r.sequence_state.value}")
    return r


apply(DepthOperation.RESET)
seq = 100
for side, price, size in [(DepthSide.BID, "187.50", "300"), (DepthSide.BID, "187.49", "500"),
                          (DepthSide.BID, "187.48", "800"), (DepthSide.ASK, "187.52", "200"),
                          (DepthSide.ASK, "187.53", "450"), (DepthSide.ASK, "187.54", "900")]:
    apply(DepthOperation.INSERT, side, price, size, seq)
    seq += 1

print(f"\nBest bid {book.best_bid_price} x {book.best_bid_size} | best ask {book.best_ask_price} x "
      f"{book.best_ask_size} | spread {book.spread} | levels (bids, asks) {book.level_counts}")
print("\nNow a gap: the next update arrives as sequence 109 instead of 106.")
apply(DepthOperation.INSERT, DepthSide.BID, "187.47", "100", 109)
apply(DepthOperation.INSERT, DepthSide.BID, "187.46", "100", 110)
print(f"Book valid after gap: {book.book_state_valid}  (stays invalid until reset and reseeded)")
apply(DepthOperation.RESET)
print(f"After explicit reset: levels {book.level_counts}, valid={book.book_state_valid}")
