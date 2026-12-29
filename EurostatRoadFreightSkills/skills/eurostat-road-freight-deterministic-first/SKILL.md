---
name: eurostat-road-freight-deterministic-first
description: Deterministically retrieve Eurostat road_go_ta_dctg data and generate the complete star schema CSV and SQL outputs with Python.
---

# Deterministic-first Eurostat road freight skill

## Responsibility split

- LLM: understand the request and communicate results.
- Python: decode JSON-stat, generate surrogate keys, transform data, generate SQL DDL, and validate results.

## Execute

If the user supplies a cached JSON-stat file, use that exact file with
`--input`; do not download another copy. Stop if it is unavailable or
inaccessible. For benchmarks all variants must use the same snapshot.

If no snapshot is supplied, run the deterministic builder:

```bash
python3 skills/eurostat-road-freight/scripts/build_star_schema.py \
  --geos DK SE DE \
  --start-year 2015 \
  --end-year 2024 \
  --output-dir ./road_freight_output
```

The script retrieves all available goods categories, distance classes, and units for the requested countries and years. It does not require manual CSV or SQL editing.

To process a cached Eurostat JSON-stat response:

```bash
python3 skills/eurostat-road-freight/scripts/build_star_schema.py \
  --input road_go_ta_dctg.json \
  --geos DK SE DE \
  --start-year 2015 \
  --end-year 2024 \
  --output-dir ./road_freight_output
```

## Outputs

The script writes:

- `DimCountry.csv`
- `DimGoods.csv`
- `DimDistance.csv`
- `DimUnit.csv`
- `DimYear.csv`
- `FactRoadFreight.csv`
- `create_star_schema.sql`
- `validation_report.json`
- `run_metrics.json` (script runtime, source size, and output hashes)
- `source.json` when a remote response was downloaded

## Data contract

Dimensions preserve original source codes and descriptions:

```text
DimCountry: CountryKey, CountryCode, CountryDescription
DimGoods: GoodsKey, GoodsCode, GoodsDescription
DimDistance: DistanceKey, DistanceCode, DistanceDescription
DimUnit: UnitKey, UnitCode, UnitDescription
DimYear: YearKey, Year, YearDescription
```

Integer surrogate keys are assigned starting at 1 in sorted original-code order.
The source dimensions are `geo`, `nst07`, `distance`, `unit`, and `time`.
An additional source dimension such as `freq` must have only one category.

The fact table contains:

```text
CountryKey, GoodsKey, DistanceKey, UnitKey, YearKey,
ObservationValue, ObservationStatus
```

Include only source cells with a non-null value or a non-empty status. Include
zero and status-only observations; exclude cells with neither. Restrict facts
to DK, SE, DE and 2015-2024.

## Validation

The script must fail with a non-zero exit code if:

- required dimensions cannot be identified
- generated facts do not match decoded source observations
- fact dimension keys do not resolve
- duplicate fact key combinations exist
- duplicate dimension codes exist

The validation report includes source row count, fact row count, missing value count, status counts, and reconciliation status.

## Communicate results

The builder prints a `Road freight run summary` block. End the run by repeating
that block exactly, with no other lines added. If the builder fails, report
`Status: incomplete` and its error; never report files from an earlier run.

## Benchmarking with Copilot

Use the same cached `road_go_ta_dctg.json`, prompt, Copilot model, and
environment as the other variants. Record one `benchmark.json` entry per
Copilot run:

```json
{
  "skill": "deterministic-first",
  "run_id": "1",
  "model": "actual Copilot model, if shown",
  "source_sha256": null,
  "wall_seconds": null,
  "premium_requests": null,
  "input_tokens": null,
  "output_tokens": null,
  "tool_calls": null,
  "retries": null,
  "script_seconds": null,
  "fact_rows": null,
  "validation_pass": null,
  "independent_validation_pass": null
}
```

Use `run_metrics.json` for measured script runtime and output hashes. Measure
Copilot wall time around the whole task. Fill premium-request and token fields
only from available Copilot/provider telemetry; otherwise leave them `null`.
Do not present estimates as actual token usage or dollar cost. Run each
variant multiple times and compare median/p95 latency and validation success.
An independent validator runs separately after the Copilot session; leave
`independent_validation_pass` null until its result is available.
