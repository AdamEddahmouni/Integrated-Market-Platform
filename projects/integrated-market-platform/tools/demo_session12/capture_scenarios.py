#!/usr/bin/env python3
"""Capture the six demonstration scenarios from the running isolated backends.

Every payload is fetched from the real HTTP API. Evidence is written both to the
repository's demo-assets folder and to the durable E: presentation package.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from demo_config import EVIDENCE_ROOT, REPO_EVIDENCE

REPLAY = "http://127.0.0.1:8791"
PAPER = "http://127.0.0.1:8792"

SCENARIOS = {
    "01-market-discovery": (REPLAY, [
        ("/context", "context"),
        ("/screener?universe=US_EQUITIES&limit=50", "discovery"),
        ("/provider/health", "provider-health"),
    ]),
    "02-squeeze-research": (REPLAY, [
        ("/workspace/BIYA/squeeze", "workspace-squeeze"),
        ("/workspace/NVDA/evidence", "workspace-evidence"),
        ("/research/analytics", "research-analytics"),
    ]),
    "03-cvd-level2": (REPLAY, [
        ("/screener/order-flow?instrument=AAPL&universe=US_EQUITIES", "order-flow"),
        ("/screener/cvd?instrument=AAPL&universe=US_EQUITIES", "cvd"),
        ("/screener/depth?instrument=AAPL&universe=US_EQUITIES", "level2"),
        ("/screener/order-flow-series?instrument=AAPL&universe=US_EQUITIES&range=5m", "flow-series"),
    ]),
    "04-autonomous-controller": (PAPER, [
        ("/paper/automation/status", "controller-status"),
        ("/paper/automation/history?limit=100", "controller-history"),
        ("/paper/automation/report", "controller-report"),
    ]),
    "05-portfolio-performance": (PAPER, [
        ("/paper/portfolio?view_mode=PAPER", "portfolio"),
        ("/paper/experiments/current", "experiment"),
        ("/paper/trades?limit=25", "trades"),
        ("/paper/order-history?limit=25", "order-history"),
        ("/paper/equity-history?limit=25", "equity-history"),
        ("/paper/strategy-profitability?limit=25", "strategy-profitability"),
    ]),
    "06-risk-and-authority": (PAPER, [
        ("/auth/status", "auth-status"),
        ("/paper/portfolio?view_mode=DEMO", "demo-view"),
    ]),
    # Expected refusal: with the isolated current-projection flag on, the
    # historical-only replay surface is correctly blocked (fail closed).
    "07-gate-behavior": (REPLAY, [
        ("/screener/history?universe=US_EQUITIES", "history-blocked-in-current-projection"),
    ]),
}


def fetch(base: str, path: str) -> tuple[int, object]:
    request = urllib.request.Request(base + path, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(body)
        except json.JSONDecodeError:
            return exc.code, {"raw": body[:500]}


def main() -> None:
    for target in (REPO_EVIDENCE, EVIDENCE_ROOT):
        target.mkdir(parents=True, exist_ok=True)
    index: dict[str, object] = {
        "schema_version": "imp-product-demo-scenarios/1.0.0",
        "evidence_class": "HTTP_CAPTURE_OF_ISOLATED_DEMONSTRATION",
        "captured_at": datetime.now(UTC).isoformat(),
        "backends": {"replay": REPLAY, "paper": PAPER},
        "scenarios": {},
    }
    for name, (base, endpoints) in SCENARIOS.items():
        bundle: dict[str, object] = {"backend": base, "endpoints": {}}
        for path, label in endpoints:
            status, payload = fetch(base, path)
            bundle["endpoints"][label] = {"request": path, "http_status": status, "payload": payload}
        text = json.dumps(bundle, indent=2, default=str) + "\n"
        for target in (REPO_EVIDENCE, EVIDENCE_ROOT):
            (target / f"SCENARIO-{name}.json").write_text(text, encoding="utf-8")
        index["scenarios"][name] = {
            "file": f"SCENARIO-{name}.json",
            "checks": {label: value["http_status"] for label, value in bundle["endpoints"].items()},
        }
        print(name, index["scenarios"][name]["checks"])
    for target in (REPO_EVIDENCE, EVIDENCE_ROOT):
        (target / "SCENARIO-INDEX-SESSION12.json").write_text(
            json.dumps(index, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
