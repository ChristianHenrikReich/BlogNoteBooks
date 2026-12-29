#!/usr/bin/env python3
"""Independently reconcile a generated star schema with a JSON-stat snapshot."""

import argparse
import csv
import hashlib
import json
import sqlite3
import sys
from decimal import Decimal
from pathlib import Path


DIMENSIONS = (
    ("DimCountry", "CountryKey", "CountryCode", "geo", "CountryDescription"),
    ("DimGoods", "GoodsKey", "GoodsCode", "nst07", "GoodsDescription"),
    ("DimDistance", "DistanceKey", "DistanceCode", "distance", "DistanceDescription"),
    ("DimUnit", "UnitKey", "UnitCode", "unit", "UnitDescription"),
    ("DimYear", "YearKey", "Year", "time", "YearDescription"),
)


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def indexed_values(values):
    if isinstance(values, dict):
        return {int(index): value for index, value in values.items()}
    if isinstance(values, list):
        return dict(enumerate(values))
    raise ValueError("JSON-stat values and statuses must be arrays or objects")


def source_observations(source):
    ids, sizes = source["id"], source["size"]
    if len(ids) != len(sizes) or len(set(ids)) != len(ids):
        raise ValueError("Invalid source dimensions")
    required = {item[3] for item in DIMENSIONS}
    if not required.issubset(ids):
        raise ValueError(f"Missing source dimensions: {sorted(required - set(ids))}")
    categories = {}
    total = 1
    for name, size in zip(ids, sizes):
        if name not in required and size != 1:
            raise ValueError(f"Unmapped dimension {name!r} has {size} categories")
        index = source["dimension"][name]["category"]["index"]
        codes = sorted(index, key=index.get) if isinstance(index, dict) else index
        if len(codes) != size:
            raise ValueError(f"Invalid category count for {name}")
        categories[name] = codes
        total *= size

    values = indexed_values(source.get("value", {}))
    statuses = indexed_values(source.get("status", {}))
    observations = {}
    for flat_index in values.keys() | statuses.keys():
        if not 0 <= flat_index < total:
            raise ValueError(f"Source index {flat_index} is out of range")
        value = values.get(flat_index)
        status = statuses.get(flat_index)
        if value is None and (status is None or status == ""):
            continue
        positions = {}
        remainder = flat_index
        for name, size in reversed(list(zip(ids, sizes))):
            remainder, position = divmod(remainder, size)
            positions[name] = categories[name][position]
        if positions["geo"] not in {"DK", "SE", "DE"}:
            continue
        if not positions["time"].isdigit() or not 2015 <= int(positions["time"]) <= 2024:
            continue
        key = tuple(positions[item[3]] for item in DIMENSIONS)
        observations[key] = (None if value is None else Decimal(str(value)),
                             "" if status is None else str(status))
    return observations


def validate(source_path, output_dir):
    source = json.loads(source_path.read_text(encoding="utf-8"), parse_float=Decimal)
    expected = source_observations(source)
    key_maps = []
    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript((output_dir / "create_star_schema.sql").read_text(encoding="utf-8"))
    for table, key_column, code_column, dimension_id, description_column in DIMENSIONS:
        rows = read_csv(output_dir / f"{table}.csv")
        keys = {}
        codes = set()
        category = source["dimension"][dimension_id]["category"]
        expected_codes = set(category["index"])
        if dimension_id == "geo":
            expected_codes &= {"DK", "SE", "DE"}
        elif dimension_id == "time":
            expected_codes = {code for code in expected_codes
                              if code.isdigit() and 2015 <= int(code) <= 2024}
        for row in rows:
            key, code = row[key_column], row[code_column]
            if not key.isdigit() or int(key) < 1:
                raise ValueError(f"Invalid surrogate key in {table}: {key!r}")
            if key in keys or code in codes:
                raise ValueError(f"Duplicate key or code in {table}")
            if row[description_column] != category.get("label", {}).get(code, code):
                raise ValueError(f"Incorrect description in {table} for {code}")
            keys[key] = code
            codes.add(code)
        if codes != expected_codes:
            raise ValueError(f"Source category mismatch in {table}")
        key_maps.append(keys)
        insert_rows(connection, table, rows)

    foreign_keys = {
        (row[3], row[2], row[4])
        for row in connection.execute("PRAGMA foreign_key_list(FactRoadFreight)")
    }
    for table, key_column, _, _, _ in DIMENSIONS:
        if (key_column, table, key_column) not in foreign_keys:
            raise ValueError(f"Missing foreign key to {table}")
    for table in [item[0] for item in DIMENSIONS] + ["FactRoadFreight"]:
        if not any(row[5] for row in connection.execute(f"PRAGMA table_info({table})")):
            raise ValueError(f"Missing primary key in {table}")

    facts = read_csv(output_dir / "FactRoadFreight.csv")
    actual = {}
    for row in facts:
        try:
            key = tuple(keys[row[key_column]] for keys, (_, key_column, _, _, _) in zip(key_maps, DIMENSIONS))
        except KeyError as error:
            raise ValueError(f"Unresolved fact key: {error}") from error
        if key in actual:
            raise ValueError(f"Duplicate fact key: {key}")
        raw_value = row["ObservationValue"]
        actual[key] = (Decimal(raw_value) if raw_value else None, row["ObservationStatus"])
    insert_rows(connection, "FactRoadFreight", facts)

    missing = expected.keys() - actual.keys()
    extra = actual.keys() - expected.keys()
    different = sum(expected[key] != actual[key] for key in expected.keys() & actual.keys())
    report = {
        "source_sha256": hashlib.sha256(source_path.read_bytes()).hexdigest(),
        "expected_fact_rows": len(expected),
        "actual_fact_rows": len(actual),
        "missing_facts": len(missing),
        "extra_facts": len(extra),
        "value_or_status_mismatches": different,
    }
    print(json.dumps(report, indent=2))
    return not (missing or extra or different)


def insert_rows(connection, table, rows):
    if not rows:
        return
    columns = list(rows[0])
    quoted = ", ".join(f'"{column}"' for column in columns)
    placeholders = ", ".join("?" for _ in columns)
    connection.executemany(
        f"INSERT INTO {table} ({quoted}) VALUES ({placeholders})",
        [[value if value != "" else None for value in row.values()] for row in rows],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        return 0 if validate(args.input, args.output_dir) else 1
    except (OSError, ValueError, KeyError, sqlite3.Error) as error:
        print(f"Validation failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
