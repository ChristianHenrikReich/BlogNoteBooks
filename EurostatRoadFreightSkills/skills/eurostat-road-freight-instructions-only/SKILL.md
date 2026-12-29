---
name: eurostat-road-freight-instructions-only
description: Retrieve Eurostat road freight data and build a fully documented relational star schema from instructions alone, without provided scripts. Use for the road_go_ta_dctg dataset, 2015-2024, Denmark, Sweden, and Germany.
---

# Instructions-only Eurostat road freight skill

## Goal

Retrieve `road_go_ta_dctg` for Denmark, Sweden, and Germany for 2015 through 2024. Include every available goods category, distance class, and unit of measurement.

Produce:

- `DimCountry.csv`
- `DimGoods.csv`
- `DimDistance.csv`
- `DimUnit.csv`
- `DimYear.csv`
- `FactRoadFreight.csv`
- `create_star_schema.sql`

No scripts are provided for this variant. Decide how to do the work from these
instructions; you may write and run your own code for decoding, keys,
transformation, DDL and validation. Write it from scratch in this run. Do not
read or run the scripts in `skills/eurostat-road-freight/`, or code left over
from earlier runs. If you cannot complete and validate the work, report the run
as incomplete.

## 1. Select the source

If the user supplies a cached JSON-stat file, use that exact file and do not
download another copy. If it is unavailable or inaccessible, stop and report
the error; do not silently substitute a download. For benchmarks, use the same
snapshot as the other variants, record its SHA-256, and write outputs to the
requested run folder. If no snapshot is supplied, retrieve the data below.

Use the Eurostat dissemination API:

```text
https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/road_go_ta_dctg?geo=DK&geo=SE&geo=DE
```

Request JSON. Filter locally to `2015 <= year <= 2024`. If the API response is not JSON-stat 2.0, inspect the response format and normalize it before processing.

## 2. Understand the JSON-stat structure

JSON-stat 2.0 commonly contains:

- `id`: dimension names in row-major order
- `size`: the size of each dimension
- `dimension.<name>.category.index`: code-to-position mapping or an ordered code array
- `dimension.<name>.category.label`: original code descriptions
- `value`: a flat value array or sparse object
- `status`: observation status flags, if present

Decode the flat position for each observation as:

```text
flat_index = ... row-major combination of dimension positions
```

Map returned dimension IDs to the requested tables:

- `geo` -> `DimCountry`
- `nst07` -> `DimGoods`
- `distance` -> `DimDistance`
- `unit` -> `DimUnit`
- `time` -> `DimYear`

`freq` may be omitted from the star only when it has one category. If another
unmapped dimension has multiple categories, stop rather than collapsing data.

## 3. Generate dimensions

Assign integer surrogate keys starting at 1, by ascending original code.

Each dimension must retain:

- surrogate key
- original code
- original description

Dimension schemas:

```text
CountryKey, CountryCode, CountryDescription
GoodsKey, GoodsCode, GoodsDescription
DistanceKey, DistanceCode, DistanceDescription
UnitKey, UnitCode, UnitDescription
YearKey, Year, YearDescription
```

For `DimYear`, retain the original year code and description if the JSON-stat category provides a description. Use `Year` as the requested relational integer.

## 4. Build facts

Fact columns:

```text
CountryKey, GoodsKey, DistanceKey, UnitKey, YearKey,
ObservationValue, ObservationStatus
```

Include a source cell only when its value is not null or it has a non-empty
status. Include zero values and status-only cells; exclude cells with neither
value nor status, including absent sparse indexes. Filter to DK, SE, DE and
2015-2024. Preserve numeric `ObservationValue` exactly where possible and the
original status flag exactly. Use an empty value for a status-only cell and
an empty status if none is supplied.

Do not silently collapse categories or observations.

## 5. Generate SQL

Create all five dimensions and the fact table. Define integer primary keys and fact foreign keys. Use `INTEGER`, `NUMERIC(38,12)`, and `VARCHAR`-sized fields appropriate to the source descriptions.

Include:

- primary key constraints
- foreign key constraints
- `ON UPDATE NO ACTION`
- `ON DELETE NO ACTION` behavior is optional where unsupported

## 6. Validate

Before finishing:

- verify each fact key exists in its dimension
- verify no duplicate dimension codes
- verify no duplicate fact key combinations
- verify source-filtered non-null-value or non-empty-status observations equal fact rows
- verify each fact's value and status reconcile with the source
- report:
  - source observation count
  - fact row count
  - missing or extra fact count
  - count of observations without a numeric value
  - status flag counts

If counts differ, stop and diagnose the mismatch. Do not normalize away the problem.

## 7. Communicate

You have permission to overwrite output files from earlier runs without asking.
Regenerate them in this run; never reuse their contents or report them as new
results.

End the run with exactly this summary, in this order, with no other lines
added. Use plain integers without thousands separators. Write `n/a` for
anything not verified in this run.

```text
Road freight run summary
Skill: instructions-only
Status: completed | incomplete
Snapshot: <absolute path>
SHA-256: <hash>
Source observations: <n>
Fact rows: <n>
Missing facts: <n>
Extra facts: <n>
Observations without numeric value: <n>
Status flags: none=<n>, <flag>=<n>, ... (flags in alphabetical order)
Duplicate fact keys: <n>
Referential integrity: pass | fail | n/a
Validation: pass | fail | n/a
Surrogate keys: ascending original code, starting at 1
Output folder: <absolute path>
```

## 8. Measure the Copilot run

For benchmark runs, start from the same saved Eurostat response and prompt used
for the other skill variants. Record one `benchmark.json` entry per run:

```json
{
  "skill": "instructions-only",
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

Use elapsed time measured around the complete Copilot task. Fill usage fields
only from Copilot/provider telemetry available for that run; use `null` when
not exposed. Do not infer token counts or dollar cost from text length. Keep
the same model, source snapshot, and prompt for each variant, and compare
multiple runs using median and p95 latency plus validation success rate.
If the dataset exceeds the agent's practical capacity, report the run as
incomplete instead of claiming validation passed.
An independent validator runs separately after the Copilot session; leave
`independent_validation_pass` null until its result is available.
