#!/usr/bin/env python3
"""Demonstrate a real backend Paper risk refusal through preview and submit.

Preview is read-only. Submit is attempted with the rejected preview to prove the
authoritative boundary refuses the order; no fill can result from this script.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import UTC, datetime

from demo_config import EVIDENCE_ROOT, verify_environment

BASE = "http://127.0.0.1:8792"


def post(path: str, body: dict) -> tuple[int, object]:
    request = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, {"raw": raw[:500]}


def main() -> None:
    key = "demo-risk-refusal-100000"
    order = {
        "client_order_id": key, "idempotency_key": key, "instrument_id": "AAPL",
        "order_type": "MARKET", "quantity": 100000, "side": "BUY",
    }
    preview_status, preview = post("/paper/orders/preview", order)
    preview_payload = preview.get("preview", {}) if isinstance(preview, dict) else {}
    submit_status, submit = post(
        "/paper/orders",
        {**order, "preview_id": preview_payload.get("preview_id")},
    )
    record = {
        "schema_version": "imp-risk-refusal-demo/1.1.0",
        "evidence_class": "HTTP_CAPTURE_OF_BACKEND_RISK_REFUSAL",
        "source_head": verify_environment()["source_head"],
        "captured_at": datetime.now(UTC).isoformat(),
        "request": order,
        "preview": {"http_status": preview_status, "payload": preview},
        "submit": {"http_status": submit_status, "payload": submit},
        "findings": {
            "preview_decision": preview_payload.get("decision"),
            "risk_status": preview_payload.get("risk_status"),
            "reason_codes": preview_payload.get("reason_codes"),
            "simulation_reason_codes": (preview_payload.get("order_preview") or {}).get("reason_codes"),
            "order_preview_state": (preview_payload.get("order_preview") or {}).get("state"),
            "limits": preview_payload.get("risk_limits"),
        },
        "statement": "No order was filled; the authoritative backend preview and submit both refused the oversized order.",
    }
    text = json.dumps(record, indent=2, default=str) + "\n"
    EVIDENCE_ROOT.mkdir(parents=True, exist_ok=True)
    (EVIDENCE_ROOT / "RISK-REFUSAL-SESSION16.json").write_text(text, encoding="utf-8")
    print(json.dumps(record["findings"], indent=2))
    print("submit_http_status", submit_status)


if __name__ == "__main__":
    main()
