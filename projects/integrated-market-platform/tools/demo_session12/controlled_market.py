"""Controlled market inputs for the product demonstration.

Production services are used unchanged: Finviz row admission/projection in
``ScreenerService`` and the live observational admission/CVD/order-book pipeline
inside ``ScreenerSpecialistService``. Only the *inputs* are controlled: a fixed
export fixture, an in-process runtime fed deterministic ticks and book snapshots,
and a heartbeat that keeps those observations current during the walkthrough.

Every payload carries provider/entitlement ``CONTROLLED_FIXTURE`` so the UI can
never present it as a live provider or as market truth.
"""
from __future__ import annotations

import threading
import time
import math
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

from market_platform_foundation.finviz.redaction import FinvizHTTPError
from market_platform_foundation.finviz.screener import FinvizScreenerRow
from market_platform_foundation.market_data.capabilities import CapabilityState, MarketCapability
from market_platform_foundation.market_data.live_admission import ADMISSION_DISPLAY
from market_platform_foundation.market_data.live_runtime import LiveObservationalRuntime
from market_platform_foundation.ui_api import screener_projections, screener_specialist
from market_platform_foundation.ui_api.screener_projections import SCREENER_COLUMNS, ScreenerService
from market_platform_foundation.ui_api.screener_specialist import ScreenerSpecialistService

# Controlled US-equity discovery fixture. Reference fields are illustrative;
# they are not a live vendor export and are labelled as such in every payload.
ROWS = [
    ("AAPL", "Apple Inc.", 224.18, 2.31, 52_100_000, 0.68, 3_380_000_000_000),
    ("NVDA", "NVIDIA Corporation", 187.52, 4.12, 268_400_000, 1.04, 4_590_000_000_000),
    ("MSFT", "Microsoft Corporation", 438.07, 0.84, 18_900_000, 0.51, 3_260_000_000_000),
    ("TSLA", "Tesla, Inc.", 342.89, -1.76, 91_700_000, 3.21, 1_090_000_000_000),
    ("AMD", "Advanced Micro Devices, Inc.", 162.40, 3.05, 61_300_000, 2.07, 262_000_000_000),
    ("INTC", "Intel Corporation", 25.71, -0.62, 48_200_000, 4.13, 111_000_000_000),
    ("META", "Meta Platforms, Inc.", 612.35, 1.19, 14_600_000, 0.74, 1_550_000_000_000),
    ("AMZN", "Amazon.com, Inc.", 219.83, 0.57, 39_800_000, 0.89, 2_310_000_000_000),
]
SYMBOLS = tuple(row[0] for row in ROWS)


class ControlledSource:
    def __init__(self) -> None:
        self.calls = 0

    def fetch_export(self, *, filter_expr: str, columns: str) -> dict[str, Any]:
        self.calls += 1
        if columns != SCREENER_COLUMNS:
            raise ValueError("UNEXPECTED_COLUMN_CONTRACT")
        return {
            "success": True,
            "error": None,
            "received_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "rows": [
                FinvizScreenerRow(ticker=symbol, company=company, price=price,
                                  change_pct=change, volume=volume, short_float_pct=short_float,
                                  market_cap=cap, rel_volume=2.0 + index / 10,
                                  float_shares=cap / price / 10)
                for index, (symbol, company, price, change, volume, short_float, cap) in enumerate(ROWS)
            ],
        }


class Registry:
    """Every capability is admitted; its label remains a controlled fixture."""

    is_stale = False
    verified_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    dimensions = SimpleNamespace(configured=True, connected=True, entitled=True, healthy=True,
                                 receiving=True, subscribed=True)

    def get(self, capability: str):
        try:
            market = MarketCapability(capability)
        except ValueError:
            return None
        return CapabilityState(capability=market, provider_supports=True, account_entitled=True,
                               adapter_implemented=True, runtime_tested=True,
                               data_currently_fresh=True, reason_code=None)

    def to_dict(self) -> dict[str, Any]:
        return {
            "capabilities": {cap.value: self.get(cap.value).to_dict() for cap in MarketCapability},
            "connection": "CONTROLLED_FIXTURE",
            "dimensions": vars(self.dimensions),
            "is_stale": self.is_stale,
            "load_error": None,
            "opend_version": None,
            "probe_path": "CONTROLLED_FIXTURE",
            "sdk_version": None,
            "staleness_seconds": 0,
            "subscription_quota": None,
            "verified_at": self.verified_at,
        }


class Runtime(LiveObservationalRuntime):
    provider_name = "CONTROLLED_FIXTURE"

    def entitlement_for(self, capability: str) -> str:
        # A controlled registry is not a real provider probe. Report the honest
        # contract value UNVERIFIED while the provider stays CONTROLLED_FIXTURE.
        return "UNVERIFIED"

    def depth_completeness(self) -> dict[str, Any]:
        return {"basis_label": "CONTROLLED_FIXTURE", "venue_scope": "CONTROLLED_FIXTURE"}


class ControlledBarSeries:
    """BarSeries-compatible controlled fixture for the production chart path."""

    def __init__(self, instrument_id: str, timeframe: str, session_scope: str, bars: list[Any],
                 *, state: str = "CURRENT", reason: str | None = None):
        self.instrument_id = instrument_id
        self.timeframe = timeframe
        self.session_scope = session_scope
        self.state = state
        self.reason = reason
        self.bars = tuple(bars)
        self.forming = None
        self.received_ns = time.time_ns()
        self.latest_end_ns = self.bars[-1].end_ns if self.bars else None

    def to_dict(self) -> dict[str, Any]:
        from market_platform_foundation.market_data.current_bars import _iso

        return {
            "instrument_id": self.instrument_id,
            "timeframe": self.timeframe,
            "session_scope": self.session_scope,
            "provider": "CONTROLLED_FIXTURE",
            "source_id": "CONTROLLED_BARS_SESSION14",
            "state": self.state,
            "reason": self.reason,
            "provider_reason": self.reason,
            "received_at": _iso(self.received_ns),
            "latest_complete_bar_end": _iso(self.latest_end_ns) if self.latest_end_ns else None,
            "bar_count": len(self.bars),
            "bars": [bar.to_dict() for bar in self.bars],
            "forming": None,
        }


class ControlledBarsService:
    """Deterministic OHLC/volume bars injected at the preview-service seam."""

    def read(self, instrument_id: str, *, timeframe: str = "5m", scope: str = "EXTENDED") -> ControlledBarSeries:
        from market_platform_foundation.market_data.current_bars import Bar

        row = next((row for row in ROWS if row[0] == instrument_id), None)
        if row is None:
            return ControlledBarSeries(instrument_id, timeframe, scope, [], state="UNAVAILABLE",
                                       reason="CONTROLLED_FIXTURE_SYMBOL_UNAVAILABLE")
        base = float(row[2])
        minutes = 5 if timeframe == "5m" else 1 if timeframe == "1m" else 15
        interval = minutes * 60 * 1_000_000_000
        if scope == "RTH":
            from datetime import UTC, datetime, time as time_of_day, timedelta
            from zoneinfo import ZoneInfo

            from market_platform_foundation.nyse_calendar import (
                close_minutes,
                is_trading_day,
                previous_trading_day,
            )

            eastern = ZoneInfo("America/New_York")
            now = datetime.fromtimestamp(time.time_ns() / 1_000_000_000, UTC).astimezone(eastern)
            day = now.date()
            cursor = None
            while cursor is None:
                if is_trading_day(day):
                    close = close_minutes(day)
                    session_close = datetime.combine(day, time_of_day(close // 60, close % 60), eastern)
                    opening = datetime.combine(day, time_of_day(9, 30), eastern)
                    if session_close <= now:
                        cursor = session_close
                    elif now >= opening:
                        elapsed = int((now - opening).total_seconds() // (minutes * 60))
                        cursor = opening + timedelta(minutes=elapsed * minutes)
                day -= timedelta(days=1)
                if cursor is None and is_trading_day(day):
                    close = close_minutes(day)
                    cursor = datetime.combine(day, time_of_day(close // 60, close % 60), eastern)
            ends: list[int] = []
            while len(ends) < 120:
                if not is_trading_day(cursor.date()):
                    # Skip holidays/weekends: the day before a session is not
                    # necessarily a trading day (e.g. the day after Thanksgiving).
                    day = previous_trading_day(cursor.date())
                    close = close_minutes(day)
                    cursor = datetime.combine(day, time_of_day(close // 60, close % 60), eastern)
                    continue
                opening = datetime.combine(cursor.date(), time_of_day(9, 30), eastern)
                while cursor > opening and len(ends) < 120:
                    ends.append(int(cursor.timestamp() * 1_000_000_000))
                    cursor -= timedelta(minutes=minutes)
                day = previous_trading_day(cursor.date())
                close = close_minutes(day)
                cursor = datetime.combine(day, time_of_day(close // 60, close % 60), eastern)
            ends.reverse()
        else:
            end = (time.time_ns() // interval) * interval
            ends = [end - (120 - index) * interval for index in range(120)]
        bars: list[Bar] = []
        for index, end_ns in enumerate(ends):
            start_ns = end_ns - interval
            close = round(base * (1 + 0.012 * math.sin(index / 9.0) + 0.003 * math.cos(index / 3.7)), 2)
            open_ = round(base * (1 + 0.012 * math.sin((index - 1) / 9.0) + 0.003 * math.cos((index - 1) / 3.7)), 2)
            high = round(max(open_, close) + 0.08 + (index % 4) * 0.02, 2)
            low = round(min(open_, close) - 0.07 - (index % 3) * 0.02, 2)
            volume = float(120_000 + (index % 11) * 18_500)
            bars.append(Bar(start_ns=start_ns, end_ns=start_ns + interval,
                            open=open_, high=high, low=low, close=close,
                            volume=volume, session="CONTROLLED_FIXTURE"))
        return ControlledBarSeries(instrument_id, timeframe, scope, bars)


_state: dict[str, Any] = {}


def _ingest(runtime: Runtime, capability: str, instrument: str, payload: dict[str, Any],
            *, event_ns: int, received_ns: int) -> None:
    runtime.state.apply_admitted({
        "admission": {"display": ADMISSION_DISPLAY},
        "envelope": {"instrument_id": instrument, "event_time": event_ns, "available_time": received_ns},
        "record": {"capability": capability, "raw_payload": payload, "provider": "CONTROLLED_FIXTURE",
                   "clocks": {"received_time_ns": received_ns}},
    })


def _emit(runtime: Runtime, instrument: str, sequence: int, price: float) -> None:
    now = time.time_ns()
    _ingest(runtime, "US_EQUITY_TICKS", instrument, {
        "code": f"US.{instrument}", "sequence": sequence, "price": price,
        "volume": 100 if sequence % 3 else 250,
        "ticker_direction": None if sequence % 7 == 0 else ("BUY" if sequence % 3 else "SELL"),
        "time": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(now / 1e9)),
    }, event_ns=now - 2_000_000, received_ns=now)
    _ingest(runtime, "US_EQUITY_L1", instrument, {
        "code": f"US.{instrument}", "last_price": price, "price": price,
        "bid_price": round(price - 0.02, 2), "ask_price": round(price + 0.02, 2),
        "bid_vol": 500, "ask_vol": 450, "volume": 100 if sequence % 3 else 250,
        "time": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(now / 1e9)),
    }, event_ns=now - 1_500_000, received_ns=now)
    spread = 0.05
    _ingest(runtime, "US_EQUITY_DEPTH", instrument, {
        "code": f"US.{instrument}",
        "Bid": [[round(price - spread * level, 2), 400 + level * 125, 0, {}] for level in range(1, 7)],
        "Ask": [[round(price + spread * level, 2), 350 + level * 110, 0, {}] for level in range(1, 7)],
    }, event_ns=now - 1_000_000, received_ns=now)


def install() -> dict[str, Any]:
    """Install controlled services and start the bounded heartbeat. Idempotent."""
    if _state:
        return _state["summary"]

    source = ControlledSource()
    screener = ScreenerService(source_factory=lambda: source, runtime_getter=lambda **_: None)
    screener_projections._SERVICE = screener

    runtime = Runtime()
    runtime.capability_registry = Registry()          # type: ignore[assignment]
    runtime.feed = SimpleNamespace(                    # provider identity and refusal channel
        subscription_errors={}, entitlement_for=lambda cap: "CONTROLLED_FIXTURE")
    runtime.lifecycle.mark_connected()
    runtime.lifecycle.connected_ns = time.time_ns() - 3600 * 1_000_000_000
    runtime.lifecycle.last_received_ns = time.time_ns()
    runtime.lifecycle.last_successful_event_ns = runtime.lifecycle.last_received_ns

    # The current-projection context and market-state routes read the canonical
    # runtime singleton. Install this isolated runtime at the same seam as the
    # specialist service so context timestamps and scope come from the fixture.
    from market_platform_foundation.market_data import live_runtime as live_runtime_module

    with live_runtime_module._RUNTIME_LOCK:
        live_runtime_module._RUNTIME = runtime

    # Do not expire a panel's subscriptions during a walkthrough.
    screener_specialist.CLIENT_TTL_SECONDS = 3600
    specialist = ScreenerSpecialistService(
        runtime_getter=lambda: runtime, known_instrument=lambda symbol: symbol in SYMBOLS,
        session_label=lambda: "REGULAR", now_ns=time.time_ns, monotonic=time.monotonic,
        schedule_expiry=False, provider_hold_seconds=0)
    screener_specialist._SERVICE = specialist
    for symbol in SYMBOLS:
        specialist.demand(f"demo-{symbol}", symbol, ["cvd", "order_flow", "level2"])
    for index, (symbol, _company, price, *_rest) in enumerate(ROWS):
        _emit(runtime, symbol, index + 1, float(price))

    stop = threading.Event()
    sequence = {symbol: 100 + index for index, symbol in enumerate(SYMBOLS)}
    prices = {symbol: float(price) for symbol, _c, price, *_r in ROWS}

    def heartbeat() -> None:
        while not stop.wait(3):
            for index, symbol in enumerate(SYMBOLS):
                sequence[symbol] += 1
                prices[symbol] = round(prices[symbol] + (0.01 if (sequence[symbol] + index) % 2 else -0.01), 2)
                try:
                    _emit(runtime, symbol, sequence[symbol], prices[symbol])
                except Exception:  # a demo feed must never take down the serving process
                    pass
            runtime.lifecycle.last_received_ns = time.time_ns()
            runtime.lifecycle.last_successful_event_ns = runtime.lifecycle.last_received_ns

    thread = threading.Thread(target=heartbeat, name="product-demo-controlled-feed", daemon=True)
    thread.start()
    _state.update(runtime=runtime, screener=screener, specialist=specialist, stop=stop, thread=thread)
    # Use the real ScreenerPreviewService.chart() path with controlled bars at
    # the CurrentBarsService seam. The UI renders ordinary OHLC/volume data;
    # payload labels identify the fixture source.
    try:
        from market_platform_foundation.ui_api.screener_preview import preview_service

        preview_service()._bars = ControlledBarsService()
    except Exception as exc:  # chart demo must not take down the other panels
        print(json.dumps({"status": "CONTROLLED_BARS_UNAVAILABLE", "reason": str(exc)}, default=str), flush=True)
    _state["summary"] = {
        "evidence_class": "CONTROLLED_FIXTURE",
        "provider": "CONTROLLED_FIXTURE",
        "entitlement": "UNVERIFIED (controlled registry, no provider probe)",
        "symbols": list(SYMBOLS),
        "discovery_rows": len(ROWS),
        "feed_thread": thread.name,
        "statement": "Production admission/projection services with controlled inputs; not market truth.",
    }
    return _state["summary"]


def snapshot(symbol: str = "AAPL") -> dict[str, Any]:
    specialist = _state["specialist"]
    return {
        "evidence_class": "CONTROLLED_FIXTURE",
        "symbol": symbol,
        "cvd": specialist.cvd(symbol),
        "order_flow": specialist.order_flow(symbol),
        "level2": specialist.depth(symbol),
    }


def stop() -> None:
    if _state:
        _state["stop"].set()
