"""Universe-wide ETF market snapshot for server-side filtering and sorting (S6).

A market filter such as ``Price > 100`` is truthful only when every candidate
row was evaluated by the same source. This module asks OpenD for a bounded
``get_market_snapshot`` of every catalog ETF (400 codes per call) and records,
per row, whether the provider returned it or refused it by name (an OTC
listing without quote entitlement). The snapshot is ``complete`` only when every
catalog row is accounted for; anything else (disconnect, protocol error, call
budget) makes it unusable and snapshot fields are refused rather than evaluated
on a partial set. Visible-row streaming quotes never feed this snapshot.
"""

from __future__ import annotations

import math
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Callable
from zoneinfo import ZoneInfo

from ..market_data.observational_state import _overnight_snapshot

ET = ZoneInfo("America/New_York")
SOURCE = "MOOMOO_OPEND_SNAPSHOT"
SNAPSHOT_TTL_SECONDS = 60          # a new result chain re-snapshots after this age
SNAPSHOT_MIN_REFRESH_SECONDS = 15  # explicit refresh cannot re-snapshot faster
SNAPSHOT_FAILURE_TTL_SECONDS = 30  # a failed build is not retried on every keystroke
SNAPSHOT_BATCH = 400               # vendor maximum codes per request
SNAPSHOT_MAX_CALLS = 50            # below the vendor's 60 snapshot requests / 30 s
#: The one refusal that is about the batch's contents, so narrowing it can find the code at fault.
BATCH_REFUSAL_REASON = "MOOMOO_PROTOCOL_ERROR"
SNAPSHOT_RETAINED = 3              # pinned page chains keep their snapshot
SNAPSHOT_STALE_AFTER = timedelta(days=7)  # a quote untouched this long is not current
QUOTE_REFUSAL_TTL_SECONDS = 300


def _finite(raw: Any) -> float | None:
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _provider_time(raw: Any) -> datetime | None:
    text = str(raw or "")[:19]
    try:
        return datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=ET).astimezone(UTC)
    except ValueError:
        return None


def snapshot_values(source: dict[str, Any], taken_at: datetime) -> tuple[dict[str, float | None], str | None]:
    """Canonical fields from one vendor snapshot row plus the row's provider clock."""

    updated = _provider_time(source.get("update_time"))
    if updated is None or taken_at - updated > SNAPSHOT_STALE_AFTER:
        return dict.fromkeys(("price", "change_pct", "volume", "turnover", "bid", "ask", "spread_pct", "suspended", "delayed")), None
    price = _finite(source.get("last_price"))
    price = price if price is not None and price > 0 else None
    previous = _finite(source.get("prev_close_price"))
    bid, ask = _finite(source.get("bid_price")), _finite(source.get("ask_price"))
    if _overnight_snapshot(source):
        # Overnight the vendor book is the frozen after-hours close, not a current market.
        bid = ask = None
    bid = bid if bid is not None and bid > 0 else None
    ask = ask if ask is not None and ask > 0 else None
    spread = (ask - bid) / ((ask + bid) / 2) * 100 if bid is not None and ask is not None and ask >= bid else None
    volume = _finite(source.get("volume"))
    turnover = _finite(source.get("turnover"))
    status = str(source.get("sec_status") or "").upper()
    return ({"price": price,
             "change_pct": (price - previous) / previous * 100 if price is not None and previous and previous > 0 else None,
             "volume": volume if volume is not None and volume >= 0 else None,
             "turnover": turnover if turnover is not None and turnover >= 0 else None,
             "bid": bid, "ask": ask, "spread_pct": spread,
             "suspended": source.get("suspension") is True,
             "delayed": any(token in status for token in ("DELAY", "NON_REALTIME"))},
            updated.isoformat().replace("+00:00", "Z"))


@dataclass(slots=True)
class MarketSnapshot:
    id: str
    as_of: str
    total: int
    values: dict[str, dict[str, float | None]]
    row_as_of: dict[str, str | None]
    refused: frozenset[str]
    calls: int
    duration_ms: float
    taken_monotonic: float
    catalog_as_of: str
    priced: int = field(init=False)

    def __post_init__(self) -> None:
        self.priced = sum(1 for item in self.values.values() if item.get("price") is not None)

    def value(self, instrument_id: str, name: str) -> float | None:
        return self.values.get(instrument_id, {}).get(name)

    def summary(self) -> dict[str, Any]:
        return {"id": self.id, "as_of": self.as_of, "source": SOURCE, "complete": True,
                "total": self.total, "returned": len(self.values), "priced": self.priced,
                "refused": len(self.refused), "refused_reason": "MOOMOO_QUOTE_NOT_ENTITLED" if self.refused else None,
                "calls": self.calls, "duration_ms": round(self.duration_ms, 1)}


class EtfSnapshotSource:
    """Builds, caches, and retains complete ETF snapshots; one build at a time."""

    def __init__(self, *, transport_getter: Callable[[], Any | None],
                 clock: Callable[[], float] = time.monotonic,
                 wall: Callable[[], datetime] = lambda: datetime.now(UTC),
                 prefix: str = "etf", require_complete: bool = True) -> None:
        self._transport_getter = transport_getter
        self._prefix = prefix
        # The ETF catalog is the vendor's own list, so a code it does not return is a failed
        # snapshot. An equity list from another source may name codes the vendor does not carry;
        # those rows simply have no value.
        self._require_complete = require_complete
        self._clock = clock
        self._wall = wall
        self._build_lock = threading.Lock()
        self._lock = threading.RLock()
        self._retained: OrderedDict[str, MarketSnapshot] = OrderedDict()
        self._known_refused: dict[str, float] = {}
        self._failure: tuple[float, str] | None = None
        self._sequence = 0

    def retained(self, snapshot_id: str) -> MarketSnapshot | None:
        with self._lock:
            return self._retained.get(snapshot_id)

    def latest(self) -> MarketSnapshot | None:
        with self._lock:
            return next(reversed(self._retained.values()), None)

    def current(self, rows: list[dict[str, Any]], *, catalog_as_of: str,
                force: bool = False) -> tuple[MarketSnapshot | None, str | None]:
        """A complete snapshot no older than the TTL for this catalog, or the reason there is none."""

        with self._build_lock:
            latest = self.latest()
            age = self._clock() - latest.taken_monotonic if latest else math.inf
            fresh_enough = age < (SNAPSHOT_MIN_REFRESH_SECONDS if force else SNAPSHOT_TTL_SECONDS)
            if latest and latest.catalog_as_of == catalog_as_of and fresh_enough:
                return latest, None
            failure = self._failure
            if failure and not force and self._clock() - failure[0] < SNAPSHOT_FAILURE_TTL_SECONDS:
                return None, failure[1]
            snapshot, reason = self._build(rows, catalog_as_of=catalog_as_of)
            with self._lock:
                if snapshot is None:
                    self._failure = (self._clock(), reason or "MARKET_SNAPSHOT_UNAVAILABLE")
                    return None, self._failure[1]
                self._failure = None
                self._retained[snapshot.id] = snapshot
                while len(self._retained) > SNAPSHOT_RETAINED:
                    self._retained.popitem(last=False)
            return snapshot, None

    def _build(self, rows: list[dict[str, Any]], *, catalog_as_of: str) -> tuple[MarketSnapshot | None, str | None]:
        transport = self._transport_getter()
        fetch = getattr(transport, "fetch_market_snapshot", None) if transport is not None else None
        if not callable(fetch):
            return None, "MARKET_SNAPSHOT_UNAVAILABLE"
        if not rows:
            return None, "MARKET_SNAPSHOT_UNAVAILABLE"
        by_code = {row["provider_symbol"]: row["instrument"]["instrument_id"] for row in rows}
        started = self._clock()
        with self._lock:
            self._known_refused = {code: at for code, at in self._known_refused.items()
                                   if self._require_complete or started - at < QUOTE_REFUSAL_TTL_SECONDS}
            refused = set(self._known_refused).intersection(by_code)
        pending = [code for code in by_code if code not in refused]
        calls = 0
        vendor: dict[str, dict[str, Any]] = {}
        queue = [pending[index:index + SNAPSHOT_BATCH] for index in range(0, len(pending), SNAPSHOT_BATCH)]
        retried: set[tuple[str, ...]] = set()
        failure_reason: str | None = None
        while queue:
            batch = queue.pop(0)
            if calls >= SNAPSHOT_MAX_CALLS:
                return None, "MARKET_SNAPSHOT_CALL_BUDGET"
            calls += 1
            try:
                result = fetch(batch)
            except Exception:  # noqa: BLE001 — provider boundary fails closed
                return None, "MARKET_SNAPSHOT_UNAVAILABLE"
            named = [code for code in result.get("refused_codes") or [] if code in batch]
            if named:
                refused.update(named)
                with self._lock:
                    self._known_refused.update(dict.fromkeys(named, self._clock()))
                rest = [code for code in batch if code not in named]
                if rest:
                    queue.insert(0, rest)
                continue
            if result.get("reason_code"):
                failure_reason = failure_reason or str(result["reason_code"])
                if self._require_complete:
                    # A complete catalog snapshot (ETF price filters) is all-or-nothing by contract.
                    return None, str(result["reason_code"])
                if str(result["reason_code"]) != BATCH_REFUSAL_REASON:
                    # The vendor refused the call itself rather than its contents: narrowing it would only
                    # spend the call budget and report that instead of the provider's own reason.
                    return None, str(result["reason_code"])
                key = tuple(batch)
                if key not in retried:
                    # The vendor can refuse a whole batch transiently; one immediate retry is a new
                    # request, not a re-read of the refusal, and costs the same one call.
                    retried.add(key)
                    queue.insert(0, batch)
                    continue
                if len(batch) > 1:
                    # A batch the vendor keeps refusing without naming a code (an unquoted OTC
                    # listing is the usual one). Narrow it instead of discarding every row built
                    # so far: the offender is isolated and the rest keep their quotes.
                    middle = len(batch) // 2
                    queue.insert(0, batch[middle:])
                    queue.insert(0, batch[:middle])
                    continue
                # A single code the vendor will not quote: that row has no value in this snapshot
                # and is retried on the next build, never remembered as permanently refused.
                continue
            for item in result.get("rows") or []:
                vendor[str(item.get("code"))] = item
        if not vendor and (self._require_complete or len(refused) != len(by_code)):
            # All named refusals are attributable to the rows. Other empty results have no such proof.
            return None, failure_reason or "MARKET_SNAPSHOT_UNAVAILABLE"
        # Complete means every catalog code was returned or refused by name.
        missing = [code for code in pending if code not in vendor and code not in refused]
        if missing and self._require_complete:
            return None, "MARKET_SNAPSHOT_INCOMPLETE"
        taken = self._wall()
        values: dict[str, dict[str, float | None]] = {}
        row_as_of: dict[str, str | None] = {}
        for code, item in vendor.items():
            canonical = by_code[code]
            values[canonical], row_as_of[canonical] = snapshot_values(item, taken)
        with self._lock:
            self._sequence += 1
            sequence = self._sequence
        as_of = taken.isoformat().replace("+00:00", "Z")
        return MarketSnapshot(id=f"{self._prefix}-{sequence}-{int(taken.timestamp())}", as_of=as_of, total=len(by_code),
                              values=values, row_as_of=row_as_of,
                              refused=frozenset(by_code[code] for code in refused),
                              calls=calls, duration_ms=(self._clock() - started) * 1000,
                              taken_monotonic=self._clock(), catalog_as_of=catalog_as_of), None
