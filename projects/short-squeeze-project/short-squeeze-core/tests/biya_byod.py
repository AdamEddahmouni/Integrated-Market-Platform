"""Skip marker for tests that need the recorded BIYA news and bars the public repository does not redistribute.

See docs/reproducibility/BRING_YOUR_OWN_DATA.md at the repository root. The public tree ships a synthetic stand-in
for ``biya_market_bars_intraday.jsonl`` and no ``biya_news.jsonl``. Tests marked here compare against values, or
regenerate committed anchors, computed from the recorded Yahoo bars and news. Their assertions are unchanged: put the
licensed files back at their original paths and they run in full.

Skipping the anchor generators also matters for the working tree: they rewrite the committed fixtures under
``tests/fixtures`` and would replace recorded expectations with values computed from synthetic prices.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pytest

OUTCOME_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "validation" / "outcome_amendment"
RECORDED_NEWS = OUTCOME_FIXTURES / "biya_news.jsonl"
INTRADAY_BARS = OUTCOME_FIXTURES / "biya_market_bars_intraday.jsonl"


@lru_cache(maxsize=1)
def recorded_biya_inputs_present() -> bool:
    if not (RECORDED_NEWS.is_file() and INTRADAY_BARS.is_file()):
        return False
    with INTRADAY_BARS.open(encoding="utf-8") as handle:
        first = handle.readline()
    return '"SYNTHETIC' not in first


requires_recorded_biya_inputs = pytest.mark.skipif(
    not recorded_biya_inputs_present(),
    reason=(
        "bring-your-own-data: tests/fixtures/validation/outcome_amendment/biya_news.jsonl and the recorded "
        "biya_market_bars_intraday.jsonl are not redistributed (docs/reproducibility/BRING_YOUR_OWN_DATA.md); "
        "the synthetic stand-in does not reproduce their recorded values"
    ),
)
