---
name: eurostat-road-freight-script-assisted
description: Decode Eurostat JSON-stat with Python, then let the agent generate dimensions, keys, transformation logic, SQL, and validation for road_go_ta_dctg.
---

# Script-assisted Eurostat road freight skill

## Responsibility split

- LLM: understand the request and communicate results.
- Python: decode JSON-stat.
- Agent: generate surrogate keys, transform data, generate SQL DDL, and validate results.

## 1. Select the source and decode

If the user supplies a cached JSON-stat file, use it exactly; do not download
another copy. Stop and report an unavailable or inaccessible snapshot rather
than substituting a download. For benchmarks, use the same snapshot as the
other variants and record its SHA-256. If none is supplied, retrieve it below.

If no snapshot was supplied, download JSON-stat for Denmark, Sweden, and Germany:

```text
https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/road_go_ta_dctg?geo=DK&geo=SE&geo=DE
```

Run the shared decoder with the downloaded or input JSON, substituting the
exact supplied snapshot path for `road_go_ta_dctg.json`:

```bash
python3 skills/eurostat-road-freight/scripts/decode_jsonstat.py \
  --input road_go_ta_dctg.json \
  --output ./decoded
```

The decoder must emit:

- `dimensions.json`: dimension codes and descriptions
- `observations.json`: flattened code tuples plus values and statuses for cells
  with a non-null value or non-empty status
- `decoder_metrics.json`: decoder runtime, input size, and decoded-output hashes

Do not have the agent decode flat JSON-stat indices.

### Tool boundary

The provided decoder is the only ready-made script for this variant. After
decoding, you may write and run your own code to assign keys, filter, join,
transform, generate DDL, and validate.

- Write that code from scratch in this run. Do not reuse code left over from
  earlier runs.
- Do not read or run `build_star_schema.py` or `validate_outputs.py`.
- If you cannot complete and validate the work, report the run as incomplete.

An independent validator may be run by the benchmark operator after the
Copilot run has ended. Its execution is outside the skill run and its timing.

## 2. Generate keys and dimensions

Read `decoded/dimensions.json`. Assign keys starting at 1 by ascending original
code. The source dimensions are `geo`, `nst07`, `distance`, `unit`, and
`time`. The additional `freq` dimension must have exactly one category;
stop if any unmapped dimension has multiple categories.

Required dimensions:

```text
DimCountry(CountryKey, CountryCode, CountryDescription)
DimGoods(GoodsKey, GoodsCode, GoodsDescription)
DimDistance(DistanceKey, DistanceCode, DistanceDescription)
DimUnit(UnitKey, UnitCode, UnitDescription)
DimYear(YearKey, Year, YearDescription)
```

Filter observations to 2015-2024 and the three requested countries.

## 3. Transform observations

Join decoded code values to integer surrogate keys. Preserve:

- original dimension codes
- source descriptions
- observation values
- observation status flags

Write one fact row for each filtered cell with a non-null value or a
non-empty status. Preserve zero and status-only observations. Do not create
facts for cells lacking both a value and a status.

Fact:

```text
CountryKey, GoodsKey, DistanceKey, UnitKey, YearKey,
ObservationValue, ObservationStatus
```

## 4. Generate CSV and SQL

Write the six CSV files named in the article task. Generate `create_star_schema.sql` with:

- surrogate primary keys
- five fact foreign keys
- dimension code uniqueness constraints
- a composite fact uniqueness constraint for the five dimension keys

## 5. Validate

Perform all validation as agent work:

1. Confirm the decoder returned `geo`, `nst07`, `distance`, `unit`, and `time`.
2. Confirm each fact key resolves.
3. Confirm no duplicate fact key combinations.
4. Compare fact row count with decoded observation count after filtering.
5. Reconcile value and status fields against the decoded observations.

If the agent cannot complete or validate the transformation, report the run
as incomplete. Do not run the deterministic builder as a substitute.

## 6. Communicate results

You have permission to overwrite output files from earlier runs without asking.
Regenerate them in this run; never reuse their contents or report them as new
results.

End the run with exactly this summary, in this order, with no other lines
added. Use plain integers without thousands separators. Write `n/a` for
anything not verified in this run.

```text
Road freight run summary
Skill: script-assisted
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

## 7. Measure the Copilot run

For benchmark runs, use the same saved Eurostat response and prompt across all
three variants. Record one `benchmark.json` entry per run:

```json
{
  "skill": "script-assisted",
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

Measure wall time around the full Copilot task and decoder time around the
Python invocation. Fill Copilot usage fields only from telemetry available
for that run; use `null` when unavailable. Never estimate exact token usage or
dollar cost from message length. Keep the model, prompt, source snapshot, and
environment fixed; compare multiple runs using median and p95 latency and
validation success rate.
An independent validator runs separately after the Copilot session; leave
`independent_validation_pass` null until its result is available.
