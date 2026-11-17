"""Read-only reconciliation of durable order ownership; never invent a fill or repair history."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, InvalidOperation
from typing import Any

from .contracts import ORDER_LIFECYCLE_STATES, build_semantic_intent_digest


class IdempotencyRecoveryError(ValueError):
    """The durable evidence cannot safely authorize another submission for this key."""


def recover_order_ownership(events: list[dict[str, Any]], protection: dict[str, str],
                            *, internal_simulation: bool) -> tuple[dict[str, str], dict[str, list[str]]]:
    owners: dict[str, set[str]] = defaultdict(set)
    problems: dict[str, set[str]] = defaultdict(set)
    intents: dict[str, dict[str, Any]] = {}
    orders: dict[str, tuple[str, dict[str, Any], str]] = {}
    states: dict[str, str] = {}
    fills: dict[str, Decimal] = defaultdict(Decimal)
    fill_ids: set[str] = set()

    def issue(key: str, code: str) -> None:
        problems[key or "*"].add(code)

    def identity(value: Any) -> str:
        return value if isinstance(value, str) and value.strip() else ""

    # Sequence defines lifecycle semantics. A caller's incidental read order does not.
    try:
        ordered = sorted(events, key=lambda event: int(event["sequence"]))
    except (KeyError, TypeError, ValueError):
        return dict(protection), {"*": ["MALFORMED_EVENT_SEQUENCE"]}
    sequences: set[int] = set()
    for event in ordered:
        seq = int(event["sequence"])
        kind, payload = event.get("event_type"), event.get("payload")
        if kind not in {"OrderIntentCreated", "OrderSubmitted", "OrderStateChanged", "FillRecorded"}:
            continue
        if seq in sequences:
            issue("*", f"DUPLICATE_EVENT_SEQUENCE:{seq}")
        sequences.add(seq)
        if not isinstance(payload, dict):
            issue("*", f"MALFORMED_EVENT:{seq}")
            continue
        if kind == "OrderIntentCreated":
            intent = payload.get("intent")
            if not isinstance(intent, dict) or not identity(intent.get("intent_id")):
                issue("*", f"MALFORMED_INTENT:{seq}")
                continue
            iid = intent["intent_id"]
            if iid in intents and build_semantic_intent_digest(intents[iid]) != build_semantic_intent_digest(intent):
                issue(identity(intent.get("idempotency_key")), f"INTENT_CONFLICT:{iid}")
                issue(identity(intents[iid].get("idempotency_key")), f"INTENT_CONFLICT:{iid}")
            intents[iid] = intent
        elif kind == "OrderSubmitted":
            order = payload.get("order")
            key = identity(payload.get("idempotency_key"))
            if not isinstance(order, dict) or not identity(order.get("order_id")):
                issue(key, f"MALFORMED_ORDER:{seq}")
                continue
            oid = order["order_id"]
            if not key:
                # Unattributable submission evidence must never become permission for a retry.
                issue("*", f"ORDER_KEY_MISSING:{oid}")
            owners[key].add(oid)
            if oid in orders and orders[oid] != (key, order, identity(payload.get("intent_id"))):
                issue(key, f"ORDER_CONFLICT:{oid}")
                issue(orders[oid][0], f"ORDER_CONFLICT:{oid}")
            orders[oid] = key, order, identity(payload.get("intent_id"))
            states[oid] = str(order.get("state") or "")
        elif kind == "OrderStateChanged":
            oid = identity(payload.get("order_id"))
            if oid not in orders:
                issue("*", f"STATE_ORDER_MISSING:{oid or seq}")
            states[oid] = str(payload.get("state") or "")
        elif kind == "FillRecorded":
            fill = payload.get("fill")
            oid = identity(payload.get("order_id"))
            key = orders[oid][0] if oid in orders else "*"
            if not isinstance(fill, dict) or not identity(fill.get("fill_id")):
                issue(key, f"MALFORMED_FILL:{oid or seq}")
                continue
            fid = fill["fill_id"]
            if fid in fill_ids:
                issue(key, f"DUPLICATE_FILL:{fid}")
            fill_ids.add(fid)
            if oid not in orders or identity(fill.get("order_id")) != oid:
                issue(key, f"FILL_ORDER_MISMATCH:{fid}")
            try:
                quantity = Decimal(str(fill["fill_quantity"]))
                if not quantity.is_finite() or quantity <= 0:
                    raise ValueError("invalid quantity")
                fills[oid] += quantity
            except (KeyError, ValueError, InvalidOperation):
                issue(key, f"MALFORMED_FILL_QUANTITY:{fid}")

    for oid, (key, order, iid) in sorted(orders.items()):
        intent = intents.get(iid)
        if intent is None:
            issue(key, f"INTENT_MISSING:{oid}:{iid}")
        elif identity(intent.get("idempotency_key")) != key:
            issue(key, f"INTENT_KEY_MISMATCH:{oid}:{iid}")
            issue(identity(intent.get("idempotency_key")), f"INTENT_KEY_MISMATCH:{oid}:{iid}")
        if states.get(oid) not in ORDER_LIFECYCLE_STATES:
            issue(key, f"ORDER_STATE_UNKNOWN:{oid}:{states.get(oid)}")
        if internal_simulation:
            # The synchronous simulator declares its fill in OrderSubmitted before
            # committing FillRecorded. A crash between them is uncertain, not a new order.
            try:
                if "filled_quantity" not in order and order.get("state") != "REJECTED":
                    issue(key, f"ORDER_OUTCOME_MISSING:{oid}")
                reported = Decimal(str(order.get("filled_quantity", 0)))
                total = Decimal(str(order["quantity"]))
                if not reported.is_finite() or not total.is_finite() or reported < 0 or total < 0:
                    issue(key, f"ORDER_OUTCOME_INCONSISTENT:{oid}")
                elif ((order.get("state") == "FILLED" and not (reported == total and reported > 0))
                      or (order.get("state") == "PARTIALLY_FILLED" and not (0 < reported < total))
                      or (order.get("state") == "REJECTED" and reported != 0)
                      or (states.get(oid) == "FILLED" and fills[oid] <= 0)):
                    issue(key, f"ORDER_OUTCOME_INCONSISTENT:{oid}")
                if not reported.is_finite() or reported != fills[oid]:
                    issue(key, f"FILL_QUANTITY_MISMATCH:{oid}")
            except (KeyError, ValueError, InvalidOperation):
                issue(key, f"MALFORMED_ORDER_QUANTITY:{oid}")
    for key, oid in sorted(protection.items()):
        owners[key].add(oid)
        if oid not in orders:
            issue(key, f"PROTECTION_ORDER_MISSING:{oid}")
        elif orders[oid][0] != key:
            issue(key, f"PROTECTION_KEY_MISMATCH:{oid}")
            issue(orders[oid][0], f"PROTECTION_KEY_MISMATCH:{oid}")
    index = {}
    for key, ids in sorted(owners.items()):
        if len(ids) != 1:
            issue(key, "MULTIPLE_ORDERS:" + ",".join(sorted(ids)))
        if key and ids:
            index[key] = min(ids)  # diagnostics guard lookup; never silently choose a conflicting owner
    return index, {key: sorted(codes) for key, codes in sorted(problems.items())}
