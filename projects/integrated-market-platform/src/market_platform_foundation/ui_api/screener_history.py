"""Read-only historical Screener projection for admitted replay bars.

The current-market ``/screener`` route is refused in replay. This separate
projection exposes only recorded bars that are visible at the replay cursor,
with explicit observation dates and derivation bases. It performs no provider
work and never grants execution authority.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo

from .screener_universes import US_EQUITIES, universe_spec

SCHEMA_VERSION = "screener-history/1.0.0"
HISTORY_ROUTE = "/screener/history"
MAX_SEARCH_LENGTH = 80
REPLAY_DATA_MODES = frozenset({"FIXTURE_REPLAY", "HISTORICAL_CAPTURE"})
_MARKET_TIMEZONE = ZoneInfo("America/New_York")


def _epoch_ns_to_iso(value: int) -> str:
    return datetime.fromtimestamp(value / 1e9, UTC).isoformat().replace("+00:00", "Z")


def _number(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return float(number) if number.is_finite() else None


def _bar_payload(bar: dict[str, Any]) -> dict[str, Any]:
    payload = bar.get("bar_payload")
    return payload if isinstance(payload, dict) else {}


def _bar_as_of_ns(bar: dict[str, Any]) -> int:
    return int(bar["available_time"])


def _session_date(bar: dict[str, Any]) -> str:
    # event_time is the bar's source timestamp. available_time is its
    # availability clock and may be one minute later; use the source timestamp
    # for the trading-session date so a bar is never assigned to the next day.
    timestamp_ns = int(bar.get("event_time") or _bar_as_of_ns(bar))
    return datetime.fromtimestamp(timestamp_ns / 1e9, UTC).astimezone(_MARKET_TIMEZONE).date().isoformat()


def _visible_bars(store: Any) -> list[dict[str, Any]]:
    mode = str(getattr(store, "data_mode", "")).upper()
    if not (bool(getattr(store, "controlled_replay", False)) or mode in REPLAY_DATA_MODES):
        raise PermissionError("SCREENER_HISTORY_REPLAY_ONLY")
    cutoff = int(store.prediction_cutoff())
    as_of_ns = getattr(store, "as_of_time_ns", None)
    if as_of_ns is not None:
        cutoff = min(cutoff, int(as_of_ns))
    bars = [bar for bar in store.bars if _bar_as_of_ns(bar) <= cutoff]
    return sorted(bars, key=lambda bar: (_bar_as_of_ns(bar), str(bar.get("normalized_event_id") or "")))


def _source_of(bar: dict[str, Any]) -> dict[str, str]:
    return {
        "id": str(bar.get("source_instance_id") or "UNKNOWN"),
        "provider": str(bar.get("publisher_id") or "UNKNOWN"),
        "kind": "ADMITTED_REPLAY_BARS",
    }


def _empty_payload(store: Any, *, universe: str, reason: str, visible_event_count: int = 0) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "mode": "HISTORICAL_REPLAY",
        "universe": universe,
        "replay_session_id": str(store.session_id),
        "as_of": str(store.as_of_time()),
        "event_index": int(store.cursor_index),
        "event_count": len(store.bars),
        "visible_event_count": visible_event_count,
        "row_count": 0,
        "source": None,
        "rows": [],
        "unavailable_reason": reason,
        "execution_authority": "BLOCKED",
        "not_current_market": True,
    }


def build_screener_history(store: Any, *, universe: str = US_EQUITIES,
                           search: str = "") -> dict[str, Any]:
    """Project recorded rows at the replay cursor without look-ahead.

    Only the admitted instrument in the replay collection is represented. The
    row is a projection of one recorded one-minute bar, not a reconstructed
    market-wide screen. Unsupported universes and searches return an explicit
    empty projection rather than borrowing current-market rows.
    """

    if not isinstance(search, str) or len(search) > MAX_SEARCH_LENGTH:
        raise ValueError("INVALID_SEARCH")
    spec = universe_spec(universe)  # raises ValueError for an unknown universe
    visible = _visible_bars(store)
    if not visible:
        return _empty_payload(store, universe=spec.id, reason="NO_BARS_AT_REPLAY_CURSOR")
    instrument_id = str(store.instrument_id)
    needle = search.strip().casefold()
    if spec.id != US_EQUITIES:
        return _empty_payload(store, universe=spec.id, reason="REPLAY_UNIVERSE_NOT_ADMITTED",
                              visible_event_count=len(visible))
    if needle and needle not in instrument_id.casefold():
        return _empty_payload(store, universe=spec.id, reason="NO_MATCHING_REPLAY_INSTRUMENT",
                              visible_event_count=len(visible))

    current = visible[-1]
    session_date = _session_date(current)
    same_session = [bar for bar in visible if _session_date(bar) == session_date]
    prior = [bar for bar in visible if _session_date(bar) < session_date]
    payload = _bar_payload(current)
    last = _number(payload.get("close"))
    prior_close = _number(_bar_payload(prior[-1]).get("close")) if prior else None
    change_pct = ((last - prior_close) / prior_close * 100
                  if last is not None and prior_close not in (None, 0) else None)
    volumes = [_number(_bar_payload(bar).get("volume")) for bar in same_session]
    volume = int(sum(value for value in volumes if value is not None)) if any(
        value is not None for value in volumes
    ) else None
    source = _source_of(current)
    row = {
        "instrument": {
            "instrument_id": instrument_id,
            "venue_id": str(current.get("venue_id") or "UNKNOWN"),
            "asset_class": "EQUITY",
            "instrument_kind": "TRADABLE_SECURITY",
        },
        "symbol": instrument_id,
        "company": None,
        "last": last,
        "change_pct": change_pct,
        "volume": volume,
        "market_session": str(current.get("market_session") or "UNKNOWN"),
        "session_date": session_date,
        "as_of": _epoch_ns_to_iso(_bar_as_of_ns(current)),
        "source": source,
        "row_basis": "RECORDED_1M_BAR",
        "change_basis": "PRIOR_SESSION_CLOSE",
        "volume_basis": "CURRENT_SESSION_CUMULATIVE",
        "provenance": {
            "event_id": str(current.get("normalized_event_id") or ""),
            "source_record_id": str(current.get("source_record_id") or ""),
        },
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "mode": "HISTORICAL_REPLAY",
        "universe": spec.id,
        "replay_session_id": str(store.session_id),
        "as_of": row["as_of"],
        "event_index": int(store.cursor_index),
        "event_count": len(store.bars),
        "visible_event_count": len(visible),
        "row_count": 1,
        "source": source,
        "rows": [row],
        "unavailable_reason": None,
        "execution_authority": "BLOCKED",
        "not_current_market": True,
    }


__all__ = ["HISTORY_ROUTE", "SCHEMA_VERSION", "build_screener_history"]