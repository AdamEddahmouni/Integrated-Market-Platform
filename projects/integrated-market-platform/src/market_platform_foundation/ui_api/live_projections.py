"""UI API projections for live observational mode (P2 / P2.1)."""

from __future__ import annotations

import time
from typing import Any

from ..market_data.live_config import live_observational_enabled, live_internal_simulation_enabled, moomoo_live_enabled
from ..market_data.live_runtime import get_live_runtime
from ..market_data.provider_lifecycle import ProviderConnectionState
from .store import ReplayStore

_UNHEALTHY_LIVE_STATES = frozenset(
    {
        ProviderConnectionState.DISABLED,
        ProviderConnectionState.DISCONNECTED,
        ProviderConnectionState.ERROR,
        ProviderConnectionState.RECONNECTING,
    }
)
# Same 5 s bound live_mark_for uses to call a quote STALE.
_LIVE_FLOW_STALE_MS = 5000
_LIVE_BOOK_DISCLAIMER = "LIVE OBSERVATIONAL · MOOMOO MBP (not MBO)"
_LIVE_FLOW_DISCLAIMER = "LIVE OBSERVATIONAL · MOOMOO"


def _runtime_or_none():
    if not live_observational_enabled():
        return None
    return get_live_runtime(create=True)


def _live_feed_unhealthy(runtime: Any) -> bool:
    state = getattr(getattr(runtime, "lifecycle", None), "connection_state", None)
    return str(getattr(state, "value", state) or "").upper() in _UNHEALTHY_LIVE_STATES


def _live_unavailable_payload(symbol: str, *, reason: str, disclaimer: str, state: str) -> dict[str, Any]:
    return {
        "available": False,
        "disclaimer": disclaimer,
        "instrument_id": symbol,
        "provider_id": "MOOMOO",
        "reason": reason,
        "source": "LIVE_OBSERVATIONAL",
        "state": state,
        "symbol": symbol,
    }


def _book_block_reason(book: dict[str, Any], runtime: Any) -> str | None:
    if _live_feed_unhealthy(runtime):
        return "LIVE_FEED_UNHEALTHY"
    flags = {str(book.get(key) or "").upper() for key in ("quality", "freshness_status", "book_status")}
    if "STALE" in flags:
        return "STALE_BOOK"
    if book.get("book_state_valid") is False:
        return "INVALID_BOOK"
    return None


def _order_flow_block_reason(runtime: Any, symbol: str) -> str | None:
    if _live_feed_unhealthy(runtime):
        return "LIVE_FEED_UNHEALTHY"
    freshness_ms = runtime.state.freshness_ms(symbol)
    if freshness_ms is not None and freshness_ms > _LIVE_FLOW_STALE_MS:
        return "STALE_TRADES"
    return None


def build_provider_health_payload(store: ReplayStore) -> dict[str, Any]:
    if store.data_mode not in {"LIVE_OBSERVATIONAL", "BROKER_DELAYED"}:
        return {"available": False, "status": "NOT_APPLICABLE", "data_mode": store.data_mode,
                "reason": "Replay does not probe live providers"}
    runtime = _runtime_or_none()
    if runtime is None:
        return {
            "available": False,
            "reason": "IMP_LIVE_OBSERVATIONAL not enabled",
        }
    from . import paper_projections

    health = runtime.health_payload()
    health["available"] = True
    health["data_mode"] = store.data_mode
    provider_id = str(getattr(runtime, "provider_name", "") or "MOOMOO").upper()
    controlled = provider_id == "CONTROLLED_FIXTURE"
    if controlled:
        health["controlled_projection"] = True
        if isinstance(health.get("lifecycle"), dict):
            health["lifecycle"]["provider_id"] = provider_id
            health["lifecycle"]["provider_role"] = "CONTROLLED_FIXTURE"
        if isinstance(health.get("service_liveness"), dict):
            health["service_liveness"]["provider_id"] = provider_id
            health["service_liveness"]["provider_role"] = "CONTROLLED_FIXTURE"
    lifecycle = health.get("lifecycle") if isinstance(health.get("lifecycle"), dict) else {}
    quote_symbol = paper_projections._live_focus_instrument_id(store) or store.instrument_id
    quote = runtime.state.quote_for(quote_symbol)
    trades = runtime.state.trades_for(quote_symbol)
    book = runtime.state.book_for(quote_symbol)
    from .discovery_projections import build_finviz_diagnostics_payload

    health["finviz"] = build_finviz_diagnostics_payload()
    # service_liveness comes from runtime.health_payload() only — one OpenD
    # reachability observation per composition. Do not re-call
    # observational_liveness_view() here (would double-probe without a TTL).
    health["provider_summary"] = {
        "provider": provider_id,
        "provider_role": "CONTROLLED_FIXTURE" if controlled else "MARKET_DATA",
        "sdk": lifecycle.get("sdk_version"),
        "opend": "CONTROLLED_FIXTURE" if controlled else lifecycle.get("connection_state"),
        "opend_version": lifecycle.get("opend_version"),
        "provider_generation": lifecycle.get("provider_generation_id"),
        "quote_entitlement": runtime.capability_registry.dimensions.entitled,
        "execution_use": lifecycle.get("execution_use"),
        "execution_eligibility": (
            "INTERNAL PAPER ELIGIBLE"
            if lifecycle.get("execution_use") == "INTERNAL_PAPER_ELIGIBLE"
            else "DISPLAY ONLY"
        ),
        "last_quote": None if quote is None else quote.to_dict(),
        "last_trade": trades[-1] if trades else None,
        "last_book_depth": None if book is None else book.get("returned_depth"),
        "event_lag_ms_p50": (runtime.feed_metrics or {}).get("callback_lag_ms_p50"),
        "event_lag_ms_p95": (runtime.feed_metrics or {}).get("callback_lag_ms_p95"),
        "quote_lag_ms_p50": (runtime.feed_metrics or {}).get("quote_lag_ms_p50"),
        "quote_lag_ms_p95": (runtime.feed_metrics or {}).get("quote_lag_ms_p95"),
        "trade_lag_ms_p50": (runtime.feed_metrics or {}).get("trade_lag_ms_p50"),
        "trade_lag_ms_p95": (runtime.feed_metrics or {}).get("trade_lag_ms_p95"),
        "book_lag_ms_p50": (runtime.feed_metrics or {}).get("book_lag_ms_p50"),
        "book_lag_ms_p95": (runtime.feed_metrics or {}).get("book_lag_ms_p95"),
        "queue_depth": (runtime.feed_metrics or {}).get("queue_depth"),
        "queue_high_water": (runtime.feed_metrics or {}).get("max_depth_observed"),
        "dropped": (runtime.feed_metrics or {}).get("events_dropped"),
        "duplicates": (runtime.feed_metrics or {}).get("duplicate_callbacks"),
        "sequence_anomalies": (runtime.feed_metrics or {}).get("sequence_anomalies"),
        "reconnects": lifecycle.get("reconnect_count"),
        "trade_api_counters": (runtime.feed_metrics or {}).get("trade_api_counters"),
    }
    return health


def build_symbol_search_payload(query: str) -> dict[str, Any]:
    runtime = _runtime_or_none()
    if runtime is None:
        return {"query": query, "results": []}
    return {"query": query, "results": runtime.search_symbols(query)}


def build_instrument_capabilities_payload(instrument_id: str) -> dict[str, Any]:
    runtime = _runtime_or_none()
    if runtime is None:
        return {
            "capabilities": [],
            "instrument_id": instrument_id.upper(),
            "reason": "LIVE_OBSERVATIONAL_DISABLED",
        }
    dimensions = runtime.capability_registry.dimensions
    return {
        "capabilities": runtime.instrument_capabilities(instrument_id),
        "dimensions": {
            "configured": bool(getattr(dimensions, "configured", False)),
            "connected": bool(getattr(dimensions, "connected", False)),
            "entitled": bool(getattr(dimensions, "entitled", False)),
            "healthy": bool(getattr(dimensions, "healthy", False)),
            "receiving": bool(getattr(dimensions, "receiving", False)),
            "subscribed": bool(getattr(dimensions, "subscribed", False)),
        },
        "instrument_id": instrument_id.upper(),
        "probe_stale": runtime.capability_registry.is_stale,
        "verified_at": runtime.capability_registry.verified_at,
    }


def build_market_state_payload(instrument_id: str) -> dict[str, Any]:
    runtime = _runtime_or_none()
    symbol = instrument_id.upper()
    if runtime is None:
        return {"available": False, "instrument_id": symbol}
    quote = runtime.state.quote_for(symbol)
    trades = runtime.state.trades_for(symbol)
    book = runtime.state.book_for(symbol)
    freshness = runtime.state.freshness_ms(symbol)
    return {
        "available": quote is not None or bool(trades) or book is not None,
        "book": book,
        "freshness_ms": freshness,
        "instrument_id": symbol,
        "live_mark": runtime.live_mark_for(symbol),
        "quote": None if quote is None else quote.to_dict(),
        "trade_count": len(trades),
        "trades_tail": trades[-20:],
    }


def build_live_context_overrides(store: ReplayStore) -> dict[str, Any] | None:
    from .operator_instrument import resolve_active_operator_instrument

    runtime = _runtime_or_none()
    if runtime is None:
        return None
    focus, _source = resolve_active_operator_instrument(store)
    quote_symbol = focus or store.instrument_id
    quote = runtime.state.quote_for(quote_symbol) if focus else None
    freshness = runtime.state.freshness_ms(quote_symbol) if focus else None
    quality_state = "PASS"
    if focus is None:
        quality_state = "UNAVAILABLE"
    elif freshness is None:
        quality_state = "UNAVAILABLE"
    elif freshness > 5000:
        quality_state = "STALE"
    elif runtime.lifecycle.connection_state.value in {"DISCONNECTED", "RECONNECTING", "ERROR"}:
        quality_state = "DEGRADED"
    detail_parts = [runtime.lifecycle.connection_state.value]
    if freshness is not None:
        detail_parts.append(f"{freshness} ms since last quote")
    if runtime.capability_registry.is_stale:
        detail_parts.append("probe stale")
    if focus is None:
        detail_parts.append("SELECT AN INSTRUMENT")
    scope_symbols = list(runtime.scope_symbols)
    if not scope_symbols and focus:
        scope_symbols = [focus]
    return {
        "quality_summary": {
            "affected_symbols": scope_symbols,
            "detail": " · ".join(detail_parts),
            "state": quality_state,
        },
        "scope_symbols": scope_symbols,
    }


def build_live_order_flow_payload(instrument_id: str) -> dict[str, Any] | None:
    from ..order_flow.cvd import compute_cvd_series, compute_cvd_state
    from ..order_flow.contracts import cvd_state_to_dict

    runtime = _runtime_or_none()
    if runtime is None:
        return None
    symbol = instrument_id.upper()
    block = _order_flow_block_reason(runtime, symbol)
    if block is not None:
        return _live_unavailable_payload(
            symbol,
            reason=block,
            disclaimer=_LIVE_FLOW_DISCLAIMER,
            state="STALE" if block == "STALE_TRADES" else "UNAVAILABLE",
        )
    trades = runtime.state.trades_for(symbol)
    book = runtime.state.book_for(symbol)
    metrics = runtime.state.metrics_report()
    if not trades:
        reason = "NO_LIVE_TRADES"
        if book is None and runtime.capability_registry.get("US_EQUITY_DEPTH") and not runtime.capability_registry.get("US_EQUITY_DEPTH").account_entitled:
            reason = "ENTITLEMENT_MISSING"
        return _live_unavailable_payload(
            symbol, reason=reason, disclaimer=_LIVE_FLOW_DISCLAIMER, state="UNAVAILABLE"
        )
    cvd_input: list[dict[str, Any]] = []
    for trade in trades:
        signed = 0.0
        side = str(trade.get("aggressor_side") or "").upper()
        if side == "SELL":
            signed = -abs(float(trade["quantity"]))
        elif side == "BUY":
            signed = abs(float(trade["quantity"]))
        provenance = str(trade.get("aggressor_provenance") or "")
        quality_label = "mixed" if provenance in {"PROVIDER_NATIVE", "EXCHANGE_NATIVE"} else "neutral"
        cvd_input.append(
            {
                "bar_time": str(trade.get("event_time_ns") or ""),
                "delta": signed,
                "volume": float(trade.get("quantity") or 0),
                "quality": quality_label,
                "source": provenance,
            }
        )
    series = compute_cvd_series([float(row["delta"]) for row in cvd_input])
    cvd_state = compute_cvd_state(cvd_input)
    bars: list[dict[str, Any]] = []
    for idx, trade in enumerate(trades):
        bars.append(
            {
                "aggressor_provenance": trade.get("aggressor_provenance"),
                "available_time_ns": trade.get("available_time_ns"),
                "cumulative_delta": series[idx] if idx < len(series) else 0.0,
                "delta": cvd_input[idx]["delta"],
                "index": idx,
                "price": trade.get("price"),
                "quality": trade.get("quality"),
                "volume": trade.get("quantity"),
            }
        )
    stream_quality = "DEGRADED" if any(trade.get("quality") == "DEGRADED" for trade in trades) else "PASS"
    providers = sorted({str(trade.get("provider") or "").upper() for trade in trades if trade.get("provider")})
    provider_id = providers[0] if len(providers) == 1 else "MIXED"
    controlled = provider_id == "CONTROLLED_FIXTURE"
    return {
        "available": True,
        "bar_count": len(bars),
        "bars": bars,
        "classified_count": metrics.get("classified_trades", 0),
        "cvd": None if cvd_state is None else cvd_state_to_dict(cvd_state),
        "disclaimer": "CONTROLLED FIXTURE · order flow / CVD" if controlled else "LIVE OBSERVATIONAL · MOOMOO order flow / CVD",
        "duplicates": metrics.get("duplicates", 0),
        "event_count": len(trades),
        "inferred": metrics.get("inferred", 0),
        "instrument_id": symbol,
        "provider_directed": metrics.get("provider_directed", 0),
        "provider_id": provider_id,
        "quality": stream_quality,
        "quality_rejected": metrics.get("quality_rejected", 0),
        "source": "CONTROLLED_FIXTURE" if controlled else "LIVE_OBSERVATIONAL",
        "symbol": symbol,
        "unknown_aggressor": metrics.get("unknown_aggressor", 0),
    }


def build_live_order_book_payload(instrument_id: str) -> dict[str, Any] | None:
    runtime = _runtime_or_none()
    if runtime is None:
        return None
    symbol = instrument_id.upper()
    book = runtime.state.book_for(symbol)
    if not book:
        return _live_unavailable_payload(
            symbol, reason="NO_LIVE_BOOK", disclaimer=_LIVE_BOOK_DISCLAIMER, state="UNAVAILABLE"
        )
    block = _book_block_reason(book, runtime)
    if block is not None:
        return _live_unavailable_payload(
            symbol,
            reason=block,
            disclaimer=_LIVE_BOOK_DISCLAIMER,
            state="STALE" if block == "STALE_BOOK" else "UNAVAILABLE",
        )
    bids = list(book.get("bids") or [])
    asks = list(book.get("asks") or [])
    best_bid = bids[0] if bids else None
    best_ask = asks[0] if asks else None
    snapshot = {
        "ask_size": None if best_ask is None else best_ask.get("size"),
        "available_time": book.get("available_time_ns"),
        "best_ask": None if best_ask is None else best_ask.get("price"),
        "best_bid": None if best_bid is None else best_bid.get("price"),
        "bid_size": None if best_bid is None else best_bid.get("size"),
        # Derived truth (ARCH-009): the canonical engine flags validity; fall
        # back to structural presence only when flags are absent.
        "book_state_valid": bool(book.get("book_state_valid", bool(bids and asks))),
        "epistemic_class": "CONTROLLED_SYNTHETIC" if str(book.get("provider") or "").upper() == "CONTROLLED_FIXTURE" else "OBSERVATIONAL",
        "event_time": str(book.get("event_time_ns")),
        "level_count": max(len(bids), len(asks)),
        "quality": book.get("quality"),
    }
    provider_id = str(book.get("provider") or "MOOMOO").upper()
    controlled = provider_id == "CONTROLLED_FIXTURE"
    return {
        "available": True,
        "disclaimer": "CONTROLLED FIXTURE · displayed order book" if controlled else _LIVE_BOOK_DISCLAIMER,
        "provider_id": provider_id,
        "snapshot_count": 1,
        "snapshots": [snapshot],
        "source": "CONTROLLED_FIXTURE" if controlled else "LIVE_OBSERVATIONAL",
        "symbol": symbol,
    }


def resolve_workspace_order_book_payload(
    symbol: str,
    *,
    as_of_context: dict[str, Any],
    prediction_cutoff: int,
) -> dict[str, Any]:
    """Live book while observational mode is on; the fixture ledger only when it is off."""
    live_book = build_live_order_book_payload(symbol)
    if live_book is not None:
        return live_book
    from ..providers.projections import build_workspace_order_book_payload

    return build_workspace_order_book_payload(
        symbol, as_of_context=as_of_context, prediction_cutoff=prediction_cutoff
    )


def resolve_workspace_order_flow_payload(
    symbol: str,
    *,
    as_of_context: dict[str, Any],
    prediction_cutoff: int,
) -> dict[str, Any]:
    """Live order flow while observational mode is on; the fixture ledger only when it is off."""
    live_flow = build_live_order_flow_payload(symbol)
    if live_flow is not None:
        return live_flow
    from ..providers.projections import build_workspace_order_flow_payload

    return build_workspace_order_flow_payload(
        symbol, as_of_context=as_of_context, prediction_cutoff=prediction_cutoff
    )


def resolve_live_operating_modes(store: ReplayStore) -> tuple[str, str, str, str]:
    if not live_observational_enabled():
        return store.data_mode, store.execution_mode, store.data_provider, store.execution_authority
    data_mode = "LIVE_OBSERVATIONAL"
    data_provider = "MOOMOO" if moomoo_live_enabled() else store.data_provider
    execution_mode = store.execution_mode
    execution_authority = store.execution_authority
    if live_internal_simulation_enabled() and not getattr(store, "execution_deferred", False):
        execution_mode = "INTERNAL_SIMULATION"
        execution_authority = "PAPER_ONLY"
    elif getattr(store, "execution_deferred", False):
        execution_mode = store.paper_ledger.execution_mode
        execution_authority = "BLOCKED"
    elif execution_mode != "NONE":
        execution_mode = "NONE"
        execution_authority = "BLOCKED"
    return data_mode, execution_mode, data_provider, execution_authority


PORTFOLIO_MARK_CONSUMER = "paper-portfolio-marks"


def _apply_portfolio_marks(store: ReplayStore, runtime: Any, *, market=None, clock=time.time) -> None:
    """Mark each held instrument from its own live quote.

    An instrument whose quote cannot be read keeps its last price but is
    downgraded to STALE, so an old mark never reads as current equity.
    """
    ledger = store.paper_ledger
    if ledger.data_mode != "LIVE_OBSERVATIONAL":
        return
    changed = False
    from .paper_risk_control import held_instrument, held_quote, read_held_market

    for position in ledger.project_positions():
        instrument_id = str(position["instrument_id"])
        universe, instrument = held_instrument(ledger, instrument_id, position)
        mark = None
        if position.get("instrument_kind") == "CRYPTO_PAIR":
            # Observe the already-owned crypto stream at the instrument's native
            # scale. This read creates no runtime, subscription or provider fetch.
            from .paper_market_evidence import PaperMarketEvidence
            instrument = ledger.instrument_for(instrument_id)
            evidence = PaperMarketEvidence()
            quote = evidence.quote(instrument_id, universe="CRYPTO", instrument=instrument)
            if quote.get("admissible"):
                mark = dict(mark_minor=quote["last_price_minor"], mark_provider=quote["source"],
                    mark_as_of_ns=quote["as_of_time_ns"], mark_quality="PASS", freshness_ms=0)
            else:
                # The stream's book/trade evidence is what execution needs; a mark only needs
                # the venue's current price. Without this the pair keeps a restored mark and
                # degrades the whole account, which blocks entries in every universe, not just
                # this one. ``mark_eligible`` is separate from ``admissible`` on purpose: this
                # price can revalue the position but can never price an order.
                ticker = evidence.ticker_mark(instrument_id, instrument=instrument)
                if ticker.get("mark_eligible"):
                    mark = dict(mark_minor=ticker["last_price_minor"], mark_provider=ticker["source"],
                        mark_as_of_ns=ticker["as_of_time_ns"], mark_quality="PASS",
                        freshness_ms=int(ticker["age_ns"] // 1_000_000))
            if mark is None and market is not None:
                # A replay/test market can supply the checked held quote even when the
                # live stream has no current book. This only marks; it never prices an order.
                try:
                    observation = read_held_market(ledger, instrument_id, market=market, clock=clock)
                    scale = int(instrument.get('price_scale', ledger.policy.get('price_scale', 100)))
                    quote = held_quote(observation, price_scale=scale, cutoff_ns=int(clock() * 1e9))
                    if quote['admissible']:
                        mark = dict(mark_minor=quote['price_minor'], mark_provider=quote['source'],
                                    mark_as_of_ns=quote['as_of_ns'], mark_quality='PASS',
                                    freshness_ms=(int(clock() * 1e9) - quote['as_of_ns']) // 1_000_000)
                except Exception:  # noqa: BLE001 - failed evidence cannot mark a held asset current
                    pass
        elif universe not in ('US_EQUITIES', 'US_ETFS') and store.data_mode == 'LIVE_OBSERVATIONAL':
            try:
                observation = read_held_market(ledger, instrument_id, market=market, clock=clock)
                scale = int(instrument.get('price_scale', ledger.policy.get('price_scale', 100)))
                quote = held_quote(observation, price_scale=scale, cutoff_ns=int(clock() * 1e9))
                if quote['admissible']:
                    mark = dict(mark_minor=quote['price_minor'], mark_provider=quote['source'],
                                mark_as_of_ns=quote['as_of_ns'], mark_quality='PASS',
                                freshness_ms=(int(clock() * 1e9) - quote['as_of_ns']) // 1_000_000)
            except Exception:  # noqa: BLE001 - failed provider evidence cannot mark a held asset current.
                pass
        elif runtime is not None and store.data_mode == "LIVE_OBSERVATIONAL":
            # Hold our own reference on every pass, cached mark or not: a quote cached from
            # another consumer's released subscription would otherwise leave the position with
            # no new events, and its exits fill only against post-intent events. Idempotent.
            try:
                runtime.subscribe(
                    instrument_id=instrument_id,
                    capabilities=["BASIC_QUOTE"],
                    consumer_id=PORTFOLIO_MARK_CONSUMER,
                )
            except Exception:  # noqa: BLE001 — a failed subscribe leaves the mark unavailable
                pass
            mark = runtime.live_mark_for(instrument_id)
        existing = ledger.mark_for(instrument_id)
        if mark is not None and int(mark["mark_minor"]) > 0:
            ledger.apply_live_mark(
                mark_minor=int(mark["mark_minor"]),
                mark_provider=str(mark["mark_provider"]),
                mark_as_of_ns=int(mark["mark_as_of_ns"]),
                mark_quality=str(mark["mark_quality"]),
                instrument_id=instrument_id,
                freshness_ms=mark.get("freshness_ms"),
                mark_event_time_ns=mark.get("mark_event_time_ns"),
                mark_receive_time_ns=mark.get("mark_receive_time_ns"),
            )
            changed = True
        elif existing is not None and existing["mark_quality"] not in {"STALE", "RESTORED"}:
            ledger.apply_live_mark(
                mark_minor=int(existing["mark_minor"]),
                mark_provider=str(existing["mark_provider"]),
                mark_as_of_ns=int(existing["mark_as_of_ns"]),
                mark_quality="STALE",
                instrument_id=instrument_id,
                freshness_ms=existing.get("freshness_ms"),
            )
            changed = True
    if changed:
        from ..local_state.startup import persist_ledger

        persist_ledger(ledger)


def keep_portfolio_marks_current(store: ReplayStore) -> None:
    """Marks and quote subscriptions for held instruments only.

    For callers with no page behind them (the reevaluation loop): it never
    creates the live runtime and never touches the execution gate.
    """
    if store.paper_ledger.is_portfolio_scoped():
        _apply_portfolio_marks(store, get_live_runtime(create=False) if live_observational_enabled() else None)


def apply_live_marks_to_ledger(store: ReplayStore) -> None:
    from . import paper_projections

    paper_projections.maybe_release_execution_gate(store)
    runtime = _runtime_or_none()
    if store.paper_ledger.is_portfolio_scoped():
        _apply_portfolio_marks(store, runtime)
        return
    if runtime is None:
        return
    focus = paper_projections._live_focus_instrument_id(store)
    if not focus:
        return
    mark = runtime.live_mark_for(focus)
    if mark is None:
        return
    store.paper_ledger.apply_live_mark(
        mark_minor=int(mark["mark_minor"]),
        mark_provider=str(mark["mark_provider"]),
        mark_as_of_ns=int(mark["mark_as_of_ns"]),
        mark_quality=str(mark["mark_quality"]),
    )
    from ..local_state.startup import persist_ledger

    persist_ledger(store.paper_ledger)
