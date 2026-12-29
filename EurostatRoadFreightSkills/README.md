# Eurostat road freight skills

This project contains three skill variants for retrieving `road_go_ta_dctg`
and producing a CSV/SQL star schema:

| Skill | Responsibility |
| --- | --- |
| [instructions-only](./skills/eurostat-road-freight-instructions-only/SKILL.md) | No provided scripts: the agent performs JSON-stat decoding, keys, transformation, DDL, and validation, and may write its own code. |
| [script-assisted](./skills/eurostat-road-freight-script-assisted/SKILL.md) | Python decodes JSON-stat; the agent performs keys, transformation, DDL, and validation. |
| [deterministic-first](./skills/eurostat-road-freight-deterministic-first/SKILL.md) | Python performs decoding, keys, transformation, DDL, and validation. |

The deterministic implementation also includes a reusable JSON-stat decoder.
All variants use the same sparse fact rule: include a source cell only if its
value is non-null or its status is non-empty. In particular, keep zero and
status-only cells; exclude cells with neither.

## Setup

The scripts use the Python standard library and require Python 3.9 or later.
From this project directory, install one variant for GitHub Copilot CLI:

```bash
mkdir -p .github/skills
cp -R skills/eurostat-road-freight-deterministic-first .github/skills/
```

Alternatively, copy either of the other variant directories instead. Run
Copilot from this project directory: the scripted variants refer to the
shared scripts in `skills/eurostat-road-freight/scripts/` relative to the
working directory. If running from a different directory, copy that shared
scripts directory there at the same relative path.

Start a new session and invoke the installed skill, for example:

```text
/eurostat-road-freight-deterministic-first Use /absolute/path/to/road_go_ta_dctg.json as the cached source. Write outputs to ./road_freight_output.
```

Use an input snapshot you have obtained yourself. The snapshot and generated
data are not included in this project. The scripts do not change the snapshot
when processing it. For repeatable comparisons use the same snapshot, prompt
and explicitly selected model for each variant.

## Benchmarking

For a benchmark, supply the same cached JSON-stat file to each skill and
record its SHA-256. The skills must not replace an unavailable cache with a
download. Keep each run's output in a separate folder. Validate each completed
run independently, outside the timed Copilot session:

```bash
python3 skills/eurostat-road-freight/scripts/validate_outputs.py \
  --input /absolute/path/to/road_go_ta_dctg.json \
  --output-dir /absolute/path/to/run/output
```

The validator independently decodes the snapshot, compares values, statuses
and fact keys, checks foreign keys and executes the generated SQL in SQLite.
It returns a non-zero exit status for mismatches. It is an external benchmark
check, not part of an instructions-only or script-assisted skill run.

The benchmark sections standardize Copilot run measurements; the scripts emit
decoder/runtime and artifact-hash metadata where directly measurable. Token
counts and premium-request usage should come from Copilot/provider telemetry,
and remain unavailable rather than guessed when telemetry does not expose them.
A skill cannot see its own time or token use. After the runs, collect both from
the local Copilot CLI session logs:

```bash
python3 tools/collect_benchmark.py --output benchmark_runs.csv
```

Each row covers one skill turn, without follow-up questions. `input_tokens`
includes cache reads and writes. `wall_seconds` includes any time spent waiting
for you to approve a tool; `api_seconds` is model time only.

The collector is experimental: it records only the first matching skill run
per session and may report zero AI credits when cost telemetry is unavailable.
Use a new session for each run and verify costs against Copilot telemetry.
The builder does not currently reject a reversed year range.

## Tests

Run the local tests with:

```bash
python3 -m unittest discover -s tests -v
```

## License

[MIT](./LICENSE)
