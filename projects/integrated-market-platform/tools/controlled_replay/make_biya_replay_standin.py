"""Write the synthetic stand-in for the admitted BIYA 1-minute replay fixture.

The public repository does not redistribute the recorded third-party bars. This script writes a
deterministic synthetic file with the same record schema, session calendar and path, so the replay
store, the UI and the examples run without vendor data. Prices and volumes are a seeded random walk
and are not market observations. Every record says so (provider ``synthetic-replay``,
``fixture_origin`` ``SYNTHETIC_GENERATED``).

Bring your own data: a licensed copy of the original recorded file placed at the same path replaces
the stand-in. The adapter accepts either pin (``PINNED_SHA256`` or ``SYNTHETIC_SHA256``), and tests
that compare against values from the recorded bars run only when the original is present.

usage: python tools/controlled_replay/make_biya_replay_standin.py [--check]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import uuid
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from market_platform_foundation.adapters.equity_intraday_jsonl import (  # noqa: E402
    COLLECTION_RELATIVE_PATH,
    SYNTHETIC_SHA256,
)

OUTPUT = PROJECT_ROOT.parent / COLLECTION_RELATIVE_PATH
SEED = 495
SYMBOL = "BIYA"
EXCHANGE = "NCM"
PROVIDER = "synthetic-replay"
NAMESPACE = uuid.UUID("6f1c2a52-4e0b-5d7a-9a51-1b2c3d4e5f60")
RECEIVED = "2026-07-21T21:00:34.865603Z"
ACQUISITION_ID = str(uuid.uuid5(NAMESPACE, "acquisition"))
# (session date, first bar start, last bar start exclusive) per session, UTC, matching the recorded calendar.
CALENDAR = [
    (day, session, label, start, end)
    for day in ("2026-07-16", "2026-07-17", "2026-07-20", "2026-07-21")
    for session, label, start, end in (
        ("PRE_MARKET", "PREMARKET", "08:00", "13:30"),
        ("REGULAR", "REGULAR", "13:30", "20:00"),
        ("AFTER_HOURS", "AFTER_HOURS", "20:00", "21:00" if day == "2026-07-21" else "24:00"),
    )
]
# Share of minutes that print a bar, per session (extended hours are thinner).
DENSITY = {"PRE_MARKET": 0.85, "REGULAR": 0.95, "AFTER_HOURS": 0.8}
TICK = Decimal("0.0001")


def _iso(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _at(day: str, hhmm: str) -> datetime:
    base = datetime.fromisoformat(f"{day}T00:00:00+00:00")
    hours, minutes = (int(part) for part in hhmm.split(":"))
    return base + timedelta(hours=hours, minutes=minutes)


def _price(value: float) -> str:
    return str(Decimal(repr(value)).quantize(TICK, rounding=ROUND_HALF_EVEN))


def build_records() -> list[dict]:
    rng = random.Random(SEED)
    last = 10.0
    records = []
    for day, session, label, start, end in CALENDAR:
        moment, stop = _at(day, start), _at(day, end)
        while moment < stop:
            bar_start, moment = moment, moment + timedelta(minutes=1)
            if rng.random() > DENSITY[session]:
                continue
            open_ = last
            close = max(0.5, open_ * (1.0 + rng.gauss(0.0, 0.004)))
            high = max(open_, close) * (1.0 + abs(rng.gauss(0.0, 0.002)))
            low = min(open_, close) * (1.0 - abs(rng.gauss(0.0, 0.002)))
            last = close
            volume = int(rng.lognormvariate(7.0 if session == "REGULAR" else 5.5, 1.0))
            payload = {
                "close": _price(close),
                "high": _price(high),
                "low": _price(low),
                "open": _price(open_),
                "timeframe": "1_MINUTE",
                "trade_count": None,
                "volume": volume,
                "vwap": None,
            }
            epoch = int(bar_start.timestamp())
            record_id = f"{SYMBOL}-1_MINUTE-{epoch}"
            raw_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
            records.append(
                {
                    "asset_class": "EQUITY",
                    "correlation_id": None,
                    "currency": None,
                    "data_freshness": "HISTORICAL",
                    "effective_timestamp": RECEIVED,
                    "event_type": "BAR",
                    "exchange": EXCHANGE,
                    "market_session": session,
                    "normalization_version": "market-bar-v1",
                    "notes": "SYNTHETIC stand-in; not a market observation",
                    "observation_id": str(uuid.uuid5(NAMESPACE, record_id)),
                    "observation_kind": "SYNTHETIC",
                    "parent_observation_ids": [],
                    "payload": payload,
                    "payload_type": "bar",
                    "provenance": {
                        "completeness": "COMPLETE",
                        "entitlement_state": "NOT_APPLICABLE",
                        "ingestion_method": "CALCULATED",
                        "naming_modified": False,
                        "normalization_version": "market-bar-v1",
                        "normalized": True,
                        "origin_kind": "SYNTHETIC",
                        "provider": PROVIDER,
                        "provider_metadata": {
                            "adapter_version": "synthetic-replay-standin.v1",
                            "bar_end": _iso(moment),
                            "bar_end_exclusive": True,
                            "bar_start": _iso(bar_start),
                            "capture_timestamp": RECEIVED,
                            "capture_timestamp_representation": RECEIVED.replace("Z", "+00:00"),
                            "fixture_origin": "SYNTHETIC_GENERATED",
                            "fixture_source_record_id": record_id,
                            "interval": "1_MINUTE",
                            "interval_kind": "FIXED",
                            "interval_magnitude": 1,
                            "interval_unit": "MINUTE",
                            "normalization_version": "market-bar-v1",
                            "provider": PROVIDER.upper(),
                            "provider_metadata": {
                                "adjustment_policy": "NOT_APPLICABLE",
                                "price_hint": 4,
                                "raw_acquisition_id": ACQUISITION_ID,
                                "raw_sha256": f"sha256:{raw_hash}",
                                "session_scope": "REGULAR_AND_EXTENDED",
                            },
                            "provider_record_id": record_id,
                            "provider_timestamp": bar_start.isoformat(),
                            "publication_timestamp": RECEIVED,
                            "publication_timestamp_representation": RECEIVED.replace("Z", "+00:00"),
                            "revision_number": None,
                            "session": label,
                            "session_date": day,
                            "source_endpoint_name": f"synthetic:{ACQUISITION_ID}",
                            "status": "COMPLETED",
                            "supersedes_provider_record_id": None,
                            "timestamp_meaning": "START",
                            "volume_unit": "SHARES",
                        },
                        "source_timestamp_representation": RECEIVED.replace("Z", "+00:00"),
                        "source_timezone": "America/New_York",
                        "units_modified": False,
                        "upstream_observation_ids": [],
                    },
                    "quality": {
                        "age_ms": None,
                        "completeness": "COMPLETE",
                        "confidence": None,
                        "evaluated_at": RECEIVED,
                        "expected_delay_ms": None,
                        "reasons": [],
                        "source_health": None,
                        "state": "KNOWN_VALUE",
                    },
                    "raw_payload_hash": raw_hash,
                    "received_timestamp": RECEIVED,
                    "schema_version": "1.0.0",
                    "sequence_number": None,
                    "source": f"offline-market-bars:{PROVIDER}",
                    "source_record_id": record_id,
                    "source_timestamp": RECEIVED,
                    "symbol": SYMBOL,
                    "timezone": "America/New_York",
                }
            )
    return records


def render() -> bytes:
    lines = [json.dumps(record, sort_keys=True, separators=(",", ":")) for record in build_records()]
    return ("\n".join(lines) + "\n").encode("utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="verify the committed file instead of writing it")
    args = parser.parse_args()
    data = render()
    digest = hashlib.sha256(data).hexdigest().upper()
    if args.check:
        on_disk = OUTPUT.read_bytes() if OUTPUT.is_file() else b""
        ok = on_disk == data and digest == SYNTHETIC_SHA256
        print(f"{'OK' if ok else 'MISMATCH'} {OUTPUT} sha256={digest}")
        return 0 if ok else 1
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_bytes(data)
    print(f"wrote {OUTPUT} ({len(data)} bytes) sha256={digest}")
    if digest != SYNTHETIC_SHA256:
        print("SYNTHETIC_SHA256 in adapters/equity_intraday_jsonl.py does not match; update it", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
