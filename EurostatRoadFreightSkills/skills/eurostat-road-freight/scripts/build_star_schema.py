#!/usr/bin/env python3
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from decode_jsonstat import decode


EUROSTAT_URL = (
    "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
    "road_go_ta_dctg"
)


def fetch_eurostat(geos):
    query = urlencode([( "geo", geo) for geo in geos], doseq=True)
    url = f"{EUROSTAT_URL}?{query}"
    request = Request(url, headers={"Accept": "application/json"})
    with urlopen(request, timeout=120) as response:
        return json.loads(response.read().decode("utf-8"))


def find_dimension(source, aliases):
    for alias in aliases:
        if alias in source["id"]:
            return alias
    for dimension_id in source["id"]:
        lowered = dimension_id.lower()
        if any(alias in lowered for alias in aliases):
            return dimension_id
    raise ValueError(
        f"Could not identify a dimension with aliases {aliases}; "
        f"available dimensions: {source['id']}"
    )


def write_csv(path, fieldnames, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def create_sql(output_dir):
    sql = """CREATE TABLE DimCountry (
    CountryKey INTEGER PRIMARY KEY,
    CountryCode VARCHAR(20) NOT NULL UNIQUE,
    CountryDescription VARCHAR(255) NOT NULL
);

CREATE TABLE DimGoods (
    GoodsKey INTEGER PRIMARY KEY,
    GoodsCode VARCHAR(20) NOT NULL UNIQUE,
    GoodsDescription VARCHAR(255) NOT NULL
);

CREATE TABLE DimDistance (
    DistanceKey INTEGER PRIMARY KEY,
    DistanceCode VARCHAR(20) NOT NULL UNIQUE,
    DistanceDescription VARCHAR(255) NOT NULL
);

CREATE TABLE DimUnit (
    UnitKey INTEGER PRIMARY KEY,
    UnitCode VARCHAR(20) NOT NULL UNIQUE,
    UnitDescription VARCHAR(255) NOT NULL
);

CREATE TABLE DimYear (
    YearKey INTEGER PRIMARY KEY,
    Year INTEGER NOT NULL UNIQUE,
    YearDescription VARCHAR(255)
);

CREATE TABLE FactRoadFreight (
    CountryKey INTEGER NOT NULL,
    GoodsKey INTEGER NOT NULL,
    DistanceKey INTEGER NOT NULL,
    UnitKey INTEGER NOT NULL,
    YearKey INTEGER NOT NULL,
    ObservationValue NUMERIC(38,12),
    ObservationStatus VARCHAR(20),
    PRIMARY KEY (CountryKey, GoodsKey, DistanceKey, UnitKey, YearKey),
    FOREIGN KEY (CountryKey) REFERENCES DimCountry(CountryKey),
    FOREIGN KEY (GoodsKey) REFERENCES DimGoods(GoodsKey),
    FOREIGN KEY (DistanceKey) REFERENCES DimDistance(DistanceKey),
    FOREIGN KEY (UnitKey) REFERENCES DimUnit(UnitKey),
    FOREIGN KEY (YearKey) REFERENCES DimYear(YearKey)
);
"""
    (output_dir / "create_star_schema.sql").write_text(sql, encoding="utf-8")


def fail(message):
    print(f"Validation failed: {message}", file=sys.stderr)
    raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input")
    parser.add_argument("--geos", nargs="+", default=["DK", "SE", "DE"])
    parser.add_argument("--start-year", type=int, default=2015)
    parser.add_argument("--end-year", type=int, default=2024)
    parser.add_argument("--output-dir", default="./road_freight_output")
    args = parser.parse_args()

    started_at = datetime.now(timezone.utc)
    started = perf_counter()
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.input:
        source_path = Path(args.input)
        source = json.loads(source_path.read_text(encoding="utf-8"))
        source_type = "cached"
    else:
        source = fetch_eurostat(args.geos)
        source_path = output_dir / "source.json"
        source_path.write_text(
            json.dumps(source, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        source_type = "downloaded"

    try:
        geo_id = find_dimension(source, ["geo"])
        goods_id = find_dimension(source, ["goods", "nst07", "nstr", "typofg"])
        distance_id = find_dimension(source, ["dist", "dctg", "distance"])
        unit_id = find_dimension(source, ["unit"])
        year_id = find_dimension(source, ["time"])
    except ValueError as error:
        fail(str(error))

    selected_ids = {geo_id, goods_id, distance_id, unit_id, year_id}
    for dimension_id, size in zip(source["id"], source["size"]):
        if dimension_id not in selected_ids and size != 1:
            fail(f"unmapped dimension {dimension_id!r} has {size} categories")

    decoded = decode(source)
    filtered = []
    geos = set(args.geos)

    for observation in decoded["observations"]:
        codes = observation["codes"]
        country = codes.get(geo_id)
        year = codes.get(year_id)
        if country not in geos:
            continue
        try:
            year_number = int(year)
        except (TypeError, ValueError):
            continue
        if args.start_year <= year_number <= args.end_year:
            filtered.append(observation)

    dimension_specs = [
        ("Country", geo_id, "CountryKey", "CountryCode", "CountryDescription", "DimCountry.csv"),
        ("Goods", goods_id, "GoodsKey", "GoodsCode", "GoodsDescription", "DimGoods.csv"),
        ("Distance", distance_id, "DistanceKey", "DistanceCode", "DistanceDescription", "DimDistance.csv"),
        ("Unit", unit_id, "UnitKey", "UnitCode", "UnitDescription", "DimUnit.csv"),
    ]

    dimension_maps = {}
    for label, dimension_id, key_name, code_name, desc_name, filename in dimension_specs:
        entries = sorted(
            decoded["dimensions"][dimension_id],
            key=lambda item: item["code"],
        )
        if dimension_id == geo_id:
            entries = [entry for entry in entries if entry["code"] in geos]
        if not entries:
            fail(f"{label} dimension is empty")

        used_codes = [entry["code"] for entry in entries]
        if len(set(used_codes)) != len(used_codes):
            fail(f"duplicate codes in {label} dimension")

        key_map = {
            entry["code"]: index
            for index, entry in enumerate(entries, start=1)
        }
        dimension_maps[dimension_id] = key_map

        rows = [
            {
                key_name: index,
                code_name: entry["code"],
                desc_name: entry["description"],
            }
            for index, entry in enumerate(entries, start=1)
        ]
        write_csv(output_dir / filename, [key_name, code_name, desc_name], rows)

    year_entries = sorted([
        entry for entry in decoded["dimensions"][year_id]
        if entry["code"].isdigit()
        and args.start_year <= int(entry["code"]) <= args.end_year
    ], key=lambda item: item["code"])
    year_map = {
        entry["code"]: index
        for index, entry in enumerate(year_entries, start=1)
    }
    write_csv(
        output_dir / "DimYear.csv",
        ["YearKey", "Year", "YearDescription"],
        [
            {
                "YearKey": index,
                "Year": int(entry["code"]),
                "YearDescription": entry["description"],
            }
            for index, entry in enumerate(year_entries, start=1)
        ],
    )

    facts = []
    seen = set()
    source_signatures = Counter()
    for observation in filtered:
        codes = observation["codes"]
        key_tuple = (
            dimension_maps[geo_id][codes[geo_id]],
            dimension_maps[goods_id][codes[goods_id]],
            dimension_maps[distance_id][codes[distance_id]],
            dimension_maps[unit_id][codes[unit_id]],
            year_map[codes[year_id]],
        )
        source_signatures[(key_tuple, observation["value"], observation["status"])] += 1
        if key_tuple in seen:
            fail("duplicate fact key combination")
        seen.add(key_tuple)
        facts.append({
            "CountryKey": key_tuple[0],
            "GoodsKey": key_tuple[1],
            "DistanceKey": key_tuple[2],
            "UnitKey": key_tuple[3],
            "YearKey": key_tuple[4],
            "ObservationValue": "" if observation["value"] is None else observation["value"],
            "ObservationStatus": observation["status"],
        })

    if len(facts) != len(filtered):
        fail("generated fact count does not reconcile with filtered source observations")

    write_csv(
        output_dir / "FactRoadFreight.csv",
        [
            "CountryKey",
            "GoodsKey",
            "DistanceKey",
            "UnitKey",
            "YearKey",
            "ObservationValue",
            "ObservationStatus",
        ],
        facts,
    )
    create_sql(output_dir)

    fact_signatures = Counter(
        (
            (
                fact["CountryKey"],
                fact["GoodsKey"],
                fact["DistanceKey"],
                fact["UnitKey"],
                fact["YearKey"],
            ),
            None if fact["ObservationValue"] == "" else fact["ObservationValue"],
            fact["ObservationStatus"],
        )
        for fact in facts
    )
    reconciled = source_signatures == fact_signatures
    missing_count = sum(
        1 for fact in facts if fact["ObservationValue"] == ""
    )
    status_counts = Counter(
        fact["ObservationStatus"] or "<none>"
        for fact in facts
    )
    report = {
        "dataset": "road_go_ta_dctg",
        "countries": args.geos,
        "year_range": [args.start_year, args.end_year],
        "source_observation_count": len(filtered),
        "fact_row_count": len(facts),
        "missing_observation_count": missing_count,
        "status_counts": dict(sorted(status_counts.items())),
        "duplicate_fact_keys": 0,
        "referential_integrity": True,
        "reconciled": reconciled,
    }
    (output_dir / "validation_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    if not report["reconciled"]:
        fail("source observations do not reconcile with facts")

    output_files = [
        output_dir / filename
        for filename in (
            "DimCountry.csv",
            "DimGoods.csv",
            "DimDistance.csv",
            "DimUnit.csv",
            "DimYear.csv",
            "FactRoadFreight.csv",
            "create_star_schema.sql",
            "validation_report.json",
        )
    ]
    if source_type == "downloaded":
        output_files.append(source_path)
    metrics = {
        "started_at_utc": started_at.isoformat(),
        "source_type": source_type,
        "source_snapshot_bytes": source_path.stat().st_size,
        "source_snapshot_sha256": hashlib.sha256(source_path.read_bytes()).hexdigest(),
        "script_runtime_seconds": round(perf_counter() - started, 6),
        "outputs": {
            path.name: {
                "bytes": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            for path in output_files
        },
    }
    (output_dir / "run_metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    fact_keys_missing = sum((source_signatures - fact_signatures).values())
    fact_keys_extra = sum((fact_signatures - source_signatures).values())
    flags = [f"none={status_counts['<none>']}"] + [
        f"{flag}={count}"
        for flag, count in sorted(status_counts.items())
        if flag != "<none>"
    ]
    print("\n".join([
        "Road freight run summary",
        "Skill: deterministic-first",
        "Status: completed",
        f"Snapshot: {source_path.resolve()}",
        f"SHA-256: {metrics['source_snapshot_sha256']}",
        f"Source observations: {len(filtered)}",
        f"Fact rows: {len(facts)}",
        f"Missing facts: {fact_keys_missing}",
        f"Extra facts: {fact_keys_extra}",
        f"Observations without numeric value: {missing_count}",
        f"Status flags: {', '.join(flags)}",
        "Duplicate fact keys: 0",
        "Referential integrity: pass",
        "Validation: pass",
        "Surrogate keys: ascending original code, starting at 1",
        f"Output folder: {output_dir.resolve()}",
    ]))


if __name__ == "__main__":
    main()
