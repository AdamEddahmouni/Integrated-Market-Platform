"""Build the public Phase 3A boundary fixtures from privately retained originals."""

import argparse
import json
from datetime import date, datetime, timedelta
from pathlib import Path


FIXTURE_DIR = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "evaluation"
FIXTURES = ("biya_earliest_evidence.jsonl", "biya_latest_evidence.jsonl")
PROVIDER = "synthetic-boundary-fixture"
REPLACEMENT_TYPES = {"bar", "corporate_action", "news_item"}


def synthetic_timestamp(value: str) -> str:
    # Preserve the scenario clock and relative order while replacing source timestamps.
    stamp = datetime.fromisoformat(value) - timedelta(microseconds=1)
    return stamp.isoformat(timespec="microseconds").replace("+00:00", "Z")


def make_standin(content: bytes) -> bytes:
    records = [json.loads(line) for line in content.splitlines()]
    for index, record in enumerate(records, start=1):
        data = record["data"]
        if record["record_type"] != "observation" or data["payload_type"] not in REPLACEMENT_TYPES:
            continue
        if data["source"] == PROVIDER:
            continue

        payload = data["payload"]
        if data["payload_type"] == "bar":
            payload.update(open="8.10", high="8.30", low="8.05", close="8.22",
                           volume=12345, trade_count=None, vwap=None)
        elif data["payload_type"] == "corporate_action":
            payload.update(
                description="Synthetic 1-for-4 reverse split for the boundary test.",
                effective_date=(date.fromisoformat(payload["effective_date"]) - timedelta(days=7)).isoformat(),
            )
        else:
            payload.update(headline=f"Synthetic BIYA bulletin {index}", publisher="IST 495 test fixture",
                           published_at=synthetic_timestamp(payload["published_at"]), summary=None, url=None)

        for field in ("source_timestamp", "received_timestamp", "effective_timestamp"):
            data[field] = synthetic_timestamp(data[field])
        if data["quality"]["evaluated_at"]:
            data["quality"]["evaluated_at"] = synthetic_timestamp(data["quality"]["evaluated_at"])
        # The frozen readiness and research artifacts use this as a cross-reference.
        data.update(source=PROVIDER, source_record_id=f"synthetic-biya-{index}",
                    observation_kind="SYNTHETIC", raw_payload_hash=None,
                    notes="Synthetic boundary fixture. No provider observation.")
        data["provenance"].update(
            provider=PROVIDER, origin_kind="SYNTHETIC", ingestion_method="CALCULATED",
            entitlement_state="UNKNOWN", source_timestamp_representation=None,
            provider_metadata={"fixture_origin": "SYNTHETIC_GENERATED"},
        )

    counts = {
        kind: sum(
            record["record_type"] == "observation"
            and record["data"]["payload_type"] == kind
            and record["data"]["source"] == PROVIDER
            for record in records
        )
        for kind in REPLACEMENT_TYPES
    }
    if counts != {"bar": 1, "corporate_action": 1, "news_item": 5}:
        raise ValueError(f"Unexpected synthetic boundary record counts: {counts}")
    return b"".join(
        json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n"
        for record in records
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=FIXTURE_DIR)
    parser.add_argument("--output-dir", type=Path, default=FIXTURE_DIR)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for name in FIXTURES:
        expected = make_standin((args.source_dir / name).read_bytes())
        destination = args.output_dir / name
        if args.check:
            if expected != destination.read_bytes():
                raise SystemExit(f"Synthetic boundary fixture differs: {name}")
        else:
            destination.write_bytes(expected)
        print(f"OK {name}")


if __name__ == "__main__":
    main()
