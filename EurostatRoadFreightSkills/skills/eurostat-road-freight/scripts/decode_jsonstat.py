#!/usr/bin/env python3
import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter


def category_codes(dimension):
    category = dimension.get("category", {})
    index = category.get("index")
    labels = category.get("label", {})
    if isinstance(index, dict):
        pairs = sorted(index.items(), key=lambda item: item[1])
        return [(str(code), str(labels.get(code, code))) for code, _ in pairs]
    if isinstance(index, list):
        return [(str(code), str(labels.get(code, code))) for code in index]
    return [(str(code), str(labels.get(code, code))) for code in category.keys()]


def decode(source):
    ids = source["id"]
    sizes = source["size"]
    dimensions = {
        dimension_id: category_codes(source["dimension"][dimension_id])
        for dimension_id in ids
    }

    values = source.get("value", [])
    statuses = source.get("status", {})
    observations = []

    def unravel(flat_index):
        positions = [0] * len(sizes)
        remainder = flat_index
        for position in range(len(sizes) - 1, -1, -1):
            positions[position] = remainder % sizes[position]
            remainder //= sizes[position]
        return positions

    for flat_index in range(len(dimensions) and _observation_count(sizes)):
        if isinstance(values, dict):
            raw_value = values.get(str(flat_index))
        else:
            raw_value = values[flat_index] if flat_index < len(values) else None

        if isinstance(statuses, dict):
            status = statuses.get(str(flat_index), "")
        elif isinstance(statuses, list):
            status = statuses[flat_index] if flat_index < len(statuses) else ""
        else:
            status = ""

        if raw_value is None and (status is None or status == ""):
            continue

        positions = unravel(flat_index)
        codes = {}
        for dimension_id, position in zip(ids, positions):
            codes[dimension_id] = dimensions[dimension_id][position][0]

        observations.append({
            "codes": codes,
            "value": raw_value,
            "status": "" if status is None else str(status),
            "flat_index": flat_index,
        })

    return {
        "dimensions": {
            dimension_id: [
                {"code": code, "description": description}
                for code, description in entries
            ]
            for dimension_id, entries in dimensions.items()
        },
        "observations": observations,
    }


def _observation_count(sizes):
    count = 1
    for size in sizes:
        count *= size
    return count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    started = perf_counter()
    input_path = Path(args.input)
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    with input_path.open("r", encoding="utf-8") as handle:
        source = json.load(handle)

    decoded = decode(source)
    dimensions_path = output_dir / "dimensions.json"
    observations_path = output_dir / "observations.json"
    dimensions_path.write_text(
        json.dumps(decoded["dimensions"], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    observations_path.write_text(
        json.dumps(decoded["observations"], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    metrics = {
        "input_bytes": input_path.stat().st_size,
        "input_sha256": hashlib.sha256(input_path.read_bytes()).hexdigest(),
        "decoder_runtime_seconds": round(perf_counter() - started, 6),
        "dimension_count": len(decoded["dimensions"]),
        "observation_count": len(decoded["observations"]),
        "outputs": {
            path.name: {
                "bytes": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            for path in (dimensions_path, observations_path)
        },
    }
    (output_dir / "decoder_metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(
        f"Decoded {len(decoded['observations'])} observations "
        f"across {len(decoded['dimensions'])} dimensions "
        f"in {metrics['decoder_runtime_seconds']} seconds."
    )


if __name__ == "__main__":
    main()
