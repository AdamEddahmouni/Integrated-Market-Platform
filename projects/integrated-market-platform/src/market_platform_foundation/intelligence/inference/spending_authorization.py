"""Server-side dollar authorization for unattended paid inference.

This module is an *authorization* ledger, never the provider's billing ledger. It refuses a paid request when the
spend the owner authorized for the UTC day is already committed, and it charges the most expensive outcome it can
justify when a call's real usage cannot be established. It cannot reconcile against an invoice and does not claim to.

Two rules hold throughout:

* An unknown price is never treated as a free price. Anything that cannot be established from a verified, unexpired
  schedule is refused rather than estimated optimistically.
* A ceiling must be an upper bound, so no cache discount, output-token shortcut or tier benefit is ever applied when
  reserving. Reservations are released only by reported usage that comes in lower.
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable

from ...market_data.freshness_contract import timestamp

# Versioned so a schedule can never be reinterpreted by a later release as if it meant something else.
SPENDING_SCHEDULE_VERSION = "ai-price-schedule/1.0.0"
SPENDING_STATE_UNREADABLE = "SPENDING_STATE_UNREADABLE"
SPENDING_PRICE_UNKNOWN = "SPENDING_PRICE_UNKNOWN"
SPENDING_DAILY_CEILING = "SPENDING_DAILY_CEILING"
HOLD_IDLE_SECONDS = 3600.0
# Dollars are held as integer micro-dollars so repeated reservation and settlement cannot drift.
MICRO = 1_000_000

_LEDGER_LOCKS_LOCK = threading.Lock()
_LEDGER_LOCKS: dict[str, threading.RLock] = {}


def _micro(dollars: float) -> int:
    """Round a dollar amount up to whole micro-dollars: a reservation must never be rounded down."""

    return int(math.ceil(float(dollars) * MICRO))


def _rates(entry: dict[str, Any], *, input_tokens: int) -> tuple[float, float, str] | None:
    """The input/output rates a provider would bill for a prompt of this length, or None if unestablishable.

    A schedule that declares a long-context tier must supply that tier's rates: falling back to the short-context
    rate would understate a long prompt, which is exactly the failure a ceiling exists to prevent.
    """

    input_tokens = max(0, int(input_tokens))
    threshold = entry.get("long_context_threshold_tokens")
    if threshold is not None:
        if type(threshold) is not int or threshold <= 0:
            return None
        if input_tokens > threshold:
            rates = (entry.get("long_input_per_million"), entry.get("long_output_per_million"))
            if any(type(rate) not in (int, float) or not math.isfinite(rate) or rate < 0 for rate in rates):
                return None
            return float(rates[0]), float(rates[1]), "LONG_CONTEXT_TIER"
    rates = (entry.get("input_per_million"), entry.get("output_per_million"))
    if any(type(rate) not in (int, float) or not math.isfinite(rate) or rate < 0 for rate in rates):
        return None
    return float(rates[0]), float(rates[1]), "STANDARD_TIER"


def _entry(schedule: Any, model_id: str) -> dict[str, Any] | None:
    """The price entry for one model, from either the versioned schedule or a single-model legacy price dict.

    The legacy shape is the one ``token_cost.estimated_cost`` already accepts: one dict naming one model. It stays
    supported so an existing operator price does not silently stop applying, but it can only price the model it names.
    """

    if not isinstance(schedule, dict) or not isinstance(model_id, str) or not model_id:
        return None
    if "models" in schedule:
        if schedule.get("schema") != SPENDING_SCHEDULE_VERSION:
            return None
        models = schedule.get("models")
        if not isinstance(models, dict):
            return None
        found = models.get(model_id)
        if not isinstance(found, dict):
            return None
        entry = dict(found)
        # The schedule's identity is what was verified; a per-model entry cannot loosen it.
        for key in ("currency", "source", "verified_at", "valid_until"):
            if key in schedule:
                entry.setdefault(key, schedule[key])
        return entry
    if schedule.get("model_id") != model_id:
        return None
    return schedule


def max_call_cost(schedule: Any, *, model_id: str, input_tokens: int, output_tokens: int, now: Any) -> dict[str, Any] | None:
    """The conservative maximum dollar charge for one call, or None when it cannot be established.

    ``input_tokens`` must be the request's own prompt length because that is what selects the provider's price tier.
    ``output_tokens`` must already include reasoning headroom. A None result is a refusal signal, not a zero cost.
    """

    entry = _entry(schedule, model_id)
    if entry is None:
        return None
    if not entry.get("source") or entry.get("currency") != "USD":
        return None
    try:
        cutoff, verified, expiry = (timestamp(value) for value in (now, entry.get("verified_at"), entry.get("valid_until")))
    except (TypeError, ValueError, OSError):
        return None
    if not cutoff or not verified or not expiry or not verified <= cutoff < expiry:
        return None
    if any(type(value) is not int or value < 0 for value in (input_tokens, output_tokens)):
        return None
    chosen = _rates(entry, input_tokens=input_tokens)
    if chosen is None:
        return None
    input_rate, output_rate, tier = chosen
    dollars = (int(input_tokens) * input_rate + int(output_tokens) * output_rate) / 1_000_000
    return {"estimated_dollars": round(dollars, 6), "basis": "WORST_CASE_TOKEN_CEILING_WITH_VERIFIED_PRICE",
            "is_ceiling": True, "tier": tier, "input_tokens": int(input_tokens), "output_tokens": int(output_tokens),
            "price_source": entry["source"], "verified_at": entry["verified_at"], "valid_until": entry["valid_until"],
            "actual_charges": None}


class DailySpendAuthorization:
    """Persisted per-UTC-day dollar ceiling for paid provider spend.

    A ledger constructed without ``max_dollars`` is *inactive*: it authorizes nothing and blocks nothing, which keeps
    every existing request/token-only configuration behaving exactly as it did. Once a ceiling is supplied the ledger
    refuses any request whose conservative cost would take the day past it, and refuses any request it cannot price.
    """

    def __init__(self, path: Path | None, *, max_dollars: float | None = None,
                 clock: Callable[[], float] = time.time) -> None:
        self._path = path
        self._clock = clock
        if max_dollars is not None and (type(max_dollars) not in (int, float) or not math.isfinite(max_dollars)
                                        or max_dollars < 0):
            raise ValueError("SPENDING_CEILING_INVALID")
        self.max_micro = None if max_dollars is None else _micro(max_dollars)
        with _LEDGER_LOCKS_LOCK:
            self._lock = (_LEDGER_LOCKS.setdefault(str(path.resolve()), threading.RLock())
                          if path is not None else threading.RLock())
        with self._locked():
            self._state = self._load()

    @property
    def active(self) -> bool:
        return self.max_micro is not None

    @contextmanager
    def _locked(self):
        """Serialize account mutations across processes as well as engine instances."""

        with self._lock:
            connection = None
            try:
                if self._path is not None:
                    self._path.parent.mkdir(parents=True, exist_ok=True)
                    connection = sqlite3.connect(str(self._path) + ".lock.sqlite", timeout=10)
                    connection.execute("BEGIN IMMEDIATE")
                yield
            except sqlite3.Error as exc:
                raise ValueError("SPENDING_LEDGER_LOCK_UNAVAILABLE") from exc
            finally:
                if connection is not None:
                    connection.rollback()
                    connection.close()

    def _today(self) -> str:
        return datetime.fromtimestamp(self._clock(), tz=UTC).date().isoformat()

    def _load(self) -> dict[str, Any]:
        if self._path is None:
            return {}
        try:
            loaded = json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError, TypeError) as exc:
            raise ValueError(SPENDING_STATE_UNREADABLE) from exc
        try:
            if not isinstance(loaded, dict) or not loaded:
                raise ValueError(SPENDING_STATE_UNREADABLE)
            if not isinstance(loaded.get("day"), str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", loaded["day"]):
                raise ValueError(SPENDING_STATE_UNREADABLE)
            datetime.fromisoformat(loaded["day"])
            if type(loaded.get("charged_micro")) is not int or loaded["charged_micro"] < 0:
                raise ValueError(SPENDING_STATE_UNREADABLE)
            if type(loaded.get("overrun", False)) is not bool:
                raise ValueError(SPENDING_STATE_UNREADABLE)
            holds = loaded.get("holds", {})
            if not isinstance(holds, dict):
                raise ValueError(SPENDING_STATE_UNREADABLE)
            for item in holds.values():
                if not isinstance(item, dict) or type(item.get("micro")) is not int or item["micro"] < 0:
                    raise ValueError(SPENDING_STATE_UNREADABLE)
                if not isinstance(item.get("touched"), (int, float)) or not math.isfinite(item["touched"]):
                    raise ValueError(SPENDING_STATE_UNREADABLE)
            if loaded.get("max_micro") not in (None, self.max_micro):
                # A persisted ledger for a different ceiling must not be reinterpreted under this one: the recorded
                # spend belongs to the ceiling that authorized it.
                raise ValueError(SPENDING_STATE_UNREADABLE)
        except (TypeError, KeyError, ValueError) as exc:
            # Unknown committed spend cannot become fresh authorization. Preserve the file and stop.
            raise ValueError(SPENDING_STATE_UNREADABLE) from exc
        return loaded

    def _rolled(self) -> dict[str, Any]:
        if self._path is not None:
            self._state = self._load()
        today = self._today()
        if self._state.get("day") != today:
            # A hold belongs to the day it was placed on: a run crossing midnight finds none and stops.
            self._state = {"day": today, "charged_micro": 0, "holds": {}, "overrun": False,
                           "max_micro": self.max_micro}
        return self._state

    def _holds(self, state: dict[str, Any]) -> dict[str, dict[str, Any]]:
        holds = state.get("holds")
        if not isinstance(holds, dict):
            holds = state["holds"] = {}
        now = self._clock()
        for run_id in [key for key, item in holds.items() if now - float(item.get("touched", now)) > HOLD_IDLE_SECONDS]:
            del holds[run_id]
        return holds

    def _held_micro(self, state: dict[str, Any]) -> int:
        return sum(int(item.get("micro", 0)) for item in self._holds(state).values())

    def _save(self) -> None:
        if self._path is None:
            return
        from ...local_state.external_cache import write_json_atomic

        # A reservation that cannot be persisted must not permit a paid call.
        write_json_atomic(self._path, {**self._state, "max_micro": self.max_micro})

    def authorize(self, run_id: str, quote: dict[str, Any] | None) -> dict[str, Any]:
        """Reserve one call's conservative dollar cost, or state exactly why it is refused. Spends nothing itself."""

        with self._locked():
            if not self.active:
                return {"active": False, "allowed": True, "reason": None, "reserved_dollars": 0.0,
                        "ceiling_dollars": None, "committed_dollars": None, "remaining_dollars": None}
            state = self._rolled()
            held = self._held_micro(state)
            committed = int(state.get("charged_micro", 0)) + held
            ceiling = float(self.max_micro) / MICRO
            opening = {"active": True, "ceiling_dollars": ceiling, "committed_dollars": committed / MICRO,
                       "remaining_dollars": max(0, int(self.max_micro) - committed) / MICRO, "reserved_dollars": 0.0}
            if state.get("overrun"):
                return {**opening, "allowed": False, "reason": "SPENDING_USAGE_EXCEEDED_RESERVATION"}
            if not isinstance(quote, dict) or type(quote.get("estimated_dollars")) not in (int, float):
                return {**opening, "allowed": False, "reason": SPENDING_PRICE_UNKNOWN}
            cost = max(0.0, float(quote["estimated_dollars"]))
            cost_micro = _micro(cost)
            if committed + cost_micro > int(self.max_micro):
                return {**opening, "allowed": False, "reason": SPENDING_DAILY_CEILING}
            self._holds(state)[run_id] = {"micro": cost_micro, "touched": self._clock()}
            self._save()
            # Remaining is reported after this reservation, so a caller can plan the next one from it directly.
            return {**opening, "allowed": True, "reason": None, "reserved_dollars": cost_micro / MICRO,
                    "committed_dollars": (committed + cost_micro) / MICRO,
                    "remaining_dollars": max(0, int(self.max_micro) - committed - cost_micro) / MICRO}

    def settle(self, run_id: str, *, actual_dollars: float | None = None) -> dict[str, Any]:
        """Replace a reservation with reported cost; with no reported cost the worst case stays charged."""

        with self._locked():
            if not self.active:
                return {"active": False, "settled_dollars": 0.0, "charged_dollars": None}
            state = self._rolled()
            item = self._holds(state).pop(run_id, None)
            reserved_micro = int((item or {}).get("micro", 0))
            if actual_dollars is not None and (type(actual_dollars) not in (int, float)
                                               or not math.isfinite(actual_dollars) or actual_dollars < 0):
                actual_dollars = None
            if actual_dollars is None:
                settled_micro = reserved_micro
            else:
                settled_micro = _micro(actual_dollars)
                if settled_micro > reserved_micro:
                    # A real cost above the reservation is recorded, never hidden nor silently absorbed.
                    state["overrun"] = True
            state["charged_micro"] = int(state.get("charged_micro", 0)) + settled_micro
            self._save()
            return {"active": True, "settled_dollars": settled_micro / MICRO, "was_reserved_dollars": reserved_micro / MICRO,
                    "charged_dollars": int(state["charged_micro"]) / MICRO, "overrun": bool(state.get("overrun"))}

    def release(self, run_id: str) -> dict[str, Any]:
        """Drop a hold for a run that never made its paid call. Already charged spend is untouched."""

        with self._locked():
            if not self.active:
                return {"active": False, "released_dollars": 0.0}
            state = self._rolled()
            item = self._holds(state).pop(run_id, None)
            if item is not None:
                self._save()
            return {"active": True, "released_dollars": int((item or {}).get("micro", 0)) / MICRO}

    def status(self) -> dict[str, Any]:
        with self._locked():
            state = self._rolled()
            charged = int(state.get("charged_micro", 0))
            held = self._held_micro(state)
            committed = charged + held
            return {"day": state["day"], "active": self.active, "max_dollars": None if self.max_micro is None else self.max_micro / MICRO,
                    "spent_dollars": charged / MICRO, "held_dollars": held / MICRO, "committed_dollars": committed / MICRO,
                    "remaining_dollars": None if self.max_micro is None else max(0, int(self.max_micro) - committed) / MICRO,
                    "overrun": bool(state.get("overrun"))}
