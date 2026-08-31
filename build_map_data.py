#!/usr/bin/env python3
"""Create privacy-minimized Google My Maps import data from PoR reservations."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


API_URL = "http://operations-node-red.captain.hart.local/reservations/{start}/{end}"
OUTPUT_COLUMNS = [
    "contract_number",
    "service_type",
    "activity_date",
    "address",
    "city",
    "state",
    "zip",
    "location",
]
PO_BOX_PATTERN = re.compile(r"\bP(?:\.|\s)*O(?:\.|\s)*BOX\b", re.IGNORECASE)
COORDINATES_PATTERN = re.compile(
    r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$"
)


def clean(value: object) -> str:
    return str(value or "").strip()


def parse_city_state(value: object) -> tuple[str, str]:
    city, _, state = clean(value).partition(",")
    return city.strip().title(), state.strip().upper()


def address_from_record(record: dict[str, object]) -> tuple[str, str, str, str, str]:
    """Choose delivery location if present, otherwise customer location."""
    is_delivery = bool(record.get("is_delivery"))
    prefix = "delivery" if is_delivery else "customer"
    address = clean(record.get(f"{prefix}_address_1"))
    city, state = parse_city_state(record.get(f"{prefix}_city"))
    postal_code = clean(record.get(f"{prefix}_zip"))

    if is_delivery and not address:
        return "", "", "", "", "missing_delivery_address"
    if not address:
        return "", "", "", "", "missing_address"
    if PO_BOX_PATTERN.search(address):
        return "", "", "", "", "po_box"

    coordinates = COORDINATES_PATTERN.match(address)
    if coordinates:
        return "", city, state, postal_code, f"{coordinates.group(1)},{coordinates.group(2)}"

    if not city:
        return "", "", "", "", "missing_city"
    location = ", ".join(part for part in (address, city, state, postal_code) if part)
    return address, city, state, postal_code, location


def fetch_reservations(url: str) -> list[dict[str, object]]:
    try:
        with urlopen(url, timeout=60) as response:
            payload = json.load(response)
    except (HTTPError, URLError, TimeoutError) as error:
        raise RuntimeError(f"Could not retrieve PoR data: {error}") from error
    if not isinstance(payload, list):
        raise RuntimeError("PoR response was not a JSON array.")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="2025-01-01", help="Inclusive start date (YYYY-MM-DD).")
    parser.add_argument("--end", default="2025-12-31", help="Inclusive end date (YYYY-MM-DD).")
    parser.add_argument("--source", type=Path, help="Existing PoR JSON response, used instead of fetching.")
    parser.add_argument("--output-dir", type=Path, default=Path("output"))
    arguments = parser.parse_args()

    try:
        date.fromisoformat(arguments.start)
        date.fromisoformat(arguments.end)
    except ValueError as error:
        parser.error(f"Dates must use YYYY-MM-DD: {error}")

    if arguments.source:
        records = json.loads(arguments.source.read_text(encoding="utf-8"))
    else:
        records = fetch_reservations(API_URL.format(start=arguments.start, end=arguments.end))

    if not isinstance(records, list):
        raise RuntimeError("The input JSON must be an array of reservations.")

    arguments.output_dir.mkdir(parents=True, exist_ok=True)
    map_file = arguments.output_dir / f"rental_service_locations_{arguments.start}_{arguments.end}.csv"
    report_file = arguments.output_dir / f"rental_service_locations_{arguments.start}_{arguments.end}_report.json"
    exclusions: Counter[str] = Counter()
    included = 0

    with map_file.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        for record in records:
            if not isinstance(record, dict):
                exclusions["invalid_record"] += 1
                continue
            customer_name = clean(record.get("customer_name"))
            if "TEST (NO RENTAL)" in customer_name.upper():
                exclusions["test_record"] += 1
                continue
            address, city, state, postal_code, location = address_from_record(record)
            if not location:
                exclusions[postal_code] += 1
                continue
            writer.writerow(
                {
                    "contract_number": clean(record.get("contract_number")),
                    "service_type": "Delivery" if record.get("is_delivery") else "Rental pickup",
                    "activity_date": clean(record.get("delivery_date_promised"))[:10],
                    "address": address,
                    "city": city,
                    "state": state,
                    "zip": postal_code,
                    "location": location,
                }
            )
            included += 1

    report = {
        "source_records": len(records),
        "map_ready_records": included,
        "excluded_records": sum(exclusions.values()),
        "exclusions_by_reason": dict(sorted(exclusions.items())),
        "map_file": str(map_file),
    }
    report_file.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())