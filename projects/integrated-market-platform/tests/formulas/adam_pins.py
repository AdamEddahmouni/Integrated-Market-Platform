"""Recovered ADAM v1 weight pins for the legacy formula-drift test.

The source package (``apps.research_screener``) is not part of this install.
These are the exact weights from
``short-squeeze-core/apps/research_screener/methodologies/adam_v1.py`` at
commit 32b9a152; the legacy test only needs the weight column.
"""

from __future__ import annotations

# component -> (weight, ...); only the weight is pinned by the drift test.
PRESSURE: dict[str, tuple[int, ...]] = {
    "published_short_interest_pct": (30,),
    "days_to_cover": (25,),
    "cost_to_borrow": (20,),
    "borrow_availability_pct_float": (15,),
    "float_shares": (10,),
}

IGNITION: dict[str, tuple[int, ...]] = {
    "current_percentage_change": (35,),
    "relative_volume": (30,),
    "completed_bar_acceleration": (20,),
    "catalyst_age_hours": (15,),
}
