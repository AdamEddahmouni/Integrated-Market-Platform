"""Pre-inference tradability for autonomous US equity intake. Reads no new vendor data."""
from __future__ import annotations

import os
from decimal import Decimal, InvalidOperation

from ..intelligence.inference.coverage_plan import (
    EVIDENCE_STALE, EVIDENCE_UNAVAILABLE, INELIGIBLE, PROVIDER_UNAVAILABLE, UNSUPPORTED,
)
from ..intelligence.inference.paper_automation import size_entry
from ..market_data.freshness_contract import timestamp
from ..market_sessions import ET, us_equity_session_label
from .paper_market_evidence import PAPER_QUOTE_MAX_AGE_SECONDS
from .screener_snapshot import QUOTE_REFUSAL_TTL_SECONDS, SOURCE

POLICY = "AUTOMATION_STOCK_LIQUIDITY_V1"
# Universe intake only. Order-time quote freshness stays PAPER_QUOTE_MAX_AGE_SECONDS (paper_market_evidence).
INTAKE_QUOTE_MAX_AGE_SECONDS = 60
INTAKE_QUOTE_MAX_AGE_BOUNDS = (PAPER_QUOTE_MAX_AGE_SECONDS, 120)


def intake_quote_max_age_seconds():
    """Screening freshness limit; IMP_UNIVERSE_INTAKE_QUOTE_MAX_AGE_SECONDS overrides it within bounds."""
    try:
        value = int(os.environ.get("IMP_UNIVERSE_INTAKE_QUOTE_MAX_AGE_SECONDS", ""))
    except ValueError:
        return INTAKE_QUOTE_MAX_AGE_SECONDS
    low, high = INTAKE_QUOTE_MAX_AGE_BOUNDS
    return value if low <= value <= high else INTAKE_QUOTE_MAX_AGE_SECONDS


def _positive(value):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return number if number.is_finite() and number > 0 else None


class StockLiquidity:
    """One cutoff for a universe pass or a batch. Snapshot checks reserve no subscriptions."""

    def __init__(self, order_bounds, now, *, check_stream=True):
        from .paper_automation import market_session

        self.now = timestamp(now)
        self.epoch = self.now.timestamp()
        session = market_session(self.epoch)
        self.session_reason = None if session["label"] == "REGULAR" else f"STOCK_SESSION_{session['label']}"
        self.session_date = self.now.astimezone(ET).date()
        self.risk = order_bounds["risk"]
        self.account = order_bounds["paper_account"]
        self.released = order_bounds.get("quote_released_at") or {}
        self.subscriptions = None
        self.remaining = None
        self.provider_refusals = {}
        self.provider_reason = None
        self.subscription_required = order_bounds["stock_liquidity"].get("subscription_required", False)
        if check_stream and self.subscription_required and not self.session_reason:
            self._read_subscription_state()

    def _read_subscription_state(self):
        from ..market_data.live_runtime import get_live_runtime
        from .screener_specialist import DISCONNECTED_STATES

        runtime = get_live_runtime(create=False)
        if runtime is None or getattr(runtime, "feed", None) is None:
            self.provider_reason = "OPEND_QUOTE_STREAM_UNAVAILABLE"
            return
        state = runtime.lifecycle.connection_state
        if state in DISCONNECTED_STATES or state == "ENTITLEMENT_MISSING":
            self.provider_reason = f"OPEND_QUOTE_STREAM_{state}"
            return
        self.subscriptions = runtime.subscriptions
        self.remaining = self.subscriptions.quota_report()["remaining"]
        self.provider_refusals = dict(getattr(runtime.feed, "subscription_errors", {}) or {})

    def refusal(self, instrument, market, market_reason):
        from ..market_data.live_runtime import provider_symbol_for
        from .screener_projections import quote_subscription_refusal_reason

        if self.session_reason:
            return EVIDENCE_UNAVAILABLE, [self.session_reason]
        if instrument.get("instrument_kind") != "TRADABLE_SECURITY":
            return UNSUPPORTED, ["STOCK_INSTRUMENT_KIND_UNSUPPORTED"]
        if self.provider_reason:
            return PROVIDER_UNAVAILABLE, [self.provider_reason]
        if market is None:
            return PROVIDER_UNAVAILABLE, [market_reason or "MARKET_SNAPSHOT_UNAVAILABLE"]
        iid = instrument["instrument_id"]
        if iid in market.refused:
            return UNSUPPORTED, ["MOOMOO_QUOTE_NOT_ENTITLED"]
        if self.subscriptions is not None:
            error = self.provider_refusals.get((provider_symbol_for(iid), "QUOTE"))
            if error is not None:
                reason = quote_subscription_refusal_reason(error)
                return (UNSUPPORTED if reason == "ENTITLEMENT_MISSING" else EVIDENCE_UNAVAILABLE), [reason]
            if not self.remaining and not self.subscriptions.ref_count(instrument_id=iid, capability="BASIC_QUOTE"):
                return EVIDENCE_UNAVAILABLE, ["QUOTA_EXHAUSTED"]

        quote = market.values.get(iid)
        if not quote:
            return EVIDENCE_UNAVAILABLE, ["STOCK_QUOTE_MISSING"]
        if quote.get("suspended"):
            return EVIDENCE_UNAVAILABLE, ["STOCK_TRADING_SUSPENDED"]
        if quote.get("delayed"):
            return EVIDENCE_UNAVAILABLE, ["STOCK_QUOTE_DELAYED"]
        observed = timestamp(market.row_as_of.get(iid))
        received = timestamp(market.as_of)
        if observed is None or received is None:
            return EVIDENCE_UNAVAILABLE, ["STOCK_QUOTE_CLOCK_MISSING"]
        if observed > received or received > self.now:
            return EVIDENCE_UNAVAILABLE, ["STOCK_QUOTE_FUTURE_CLOCK"]
        if (self.now - observed).total_seconds() > intake_quote_max_age_seconds():
            return EVIDENCE_STALE, ["STOCK_QUOTE_STALE"]
        if observed.astimezone(ET).date() != self.session_date or us_equity_session_label(observed) != "REGULAR":
            return EVIDENCE_STALE, ["STOCK_QUOTE_BEFORE_REGULAR_OPEN"]
        release = self.released.get(iid)
        if release is not None and 0 <= self.epoch - release < QUOTE_REFUSAL_TTL_SECONDS and observed.timestamp() <= release:
            return EVIDENCE_STALE, ["STOCK_QUOTE_NOT_RECOVERED_SINCE_RELEASE"]

        price, bid, ask = (_positive(quote.get(field)) for field in ("price", "bid", "ask"))
        if price is None:
            return EVIDENCE_UNAVAILABLE, ["STOCK_PRICE_MISSING"]
        if bid is None or ask is None:
            return EVIDENCE_UNAVAILABLE, ["STOCK_BBO_MISSING"]
        if bid >= ask:
            return EVIDENCE_UNAVAILABLE, ["STOCK_BBO_LOCKED_OR_CROSSED"]
        spread_bps = (ask - bid) * 20_000 / (ask + bid)
        if spread_bps >= self.risk["assumed_adverse_move_bps"]:
            return INELIGIBLE, ["STOCK_SPREAD_EXCEEDS_ASSUMED_MOVE"]

        volume, turnover = (_positive(quote.get(field)) for field in ("volume", "turnover"))
        if volume is None:
            return EVIDENCE_UNAVAILABLE, ["STOCK_SHARE_VOLUME_MISSING" if quote.get("volume") != 0 else "STOCK_NO_SHARE_VOLUME"]
        if turnover is None:
            return EVIDENCE_UNAVAILABLE, ["STOCK_DOLLAR_VOLUME_MISSING" if quote.get("turnover") != 0 else "STOCK_NO_DOLLAR_VOLUME"]

        scale = self.account["price_scale"]
        sizing = size_entry({"risk": self.risk}, price_minor=int(price * scale), positions=[],
                            buying_power_minor=self.risk["max_aggregate_exposure_minor"], ledger_policy=self.account)
        shares = sizing["quantity"]
        if not shares:
            return INELIGIBLE, ["BELOW_ORDER_MINIMUM", sizing["binding"]]
        # Session totals are an upper bound on any constituent bar. They can rule out an order
        # size at the frozen participation fraction but cannot prove the next bar could fill it.
        numerator = self.account["participation_cap_numerator"]
        denominator = self.account["participation_cap_denominator"]
        if shares * denominator > volume * numerator:
            return INELIGIBLE, ["STOCK_SHARE_VOLUME_INSUFFICIENT"]
        if shares * price * denominator > turnover * numerator:
            return INELIGIBLE, ["STOCK_DOLLAR_VOLUME_INSUFFICIENT"]
        return None

    def metadata(self):
        return {"policy": POLICY, "source": SOURCE, "quote_max_age_seconds": intake_quote_max_age_seconds(),
                "spread_limit_bps": self.risk["assumed_adverse_move_bps"],
                "participation_numerator": self.account["participation_cap_numerator"],
                "participation_denominator": self.account["participation_cap_denominator"],
                "order_size_basis": "FLAT_ACCOUNT_POLICY_BOUND",
                "quote_release_lookback_seconds": QUOTE_REFUSAL_TTL_SECONDS,
                "subscription_required": self.subscription_required}
