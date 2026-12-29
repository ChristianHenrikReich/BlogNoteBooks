import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / "skills/eurostat-road-freight/scripts"
sys.path.insert(0, str(SCRIPTS))
from decode_jsonstat import decode


def fixture():
    codes = {
        "freq": ["A"],
        "nst07": ["TOTAL"],
        "distance": ["TOTAL"],
        "unit": ["T"],
        "geo": ["DK"],
        "time": ["2015", "2016", "2017", "2018", "2019"],
    }
    return {
        "id": list(codes),
        "size": [len(entries) for entries in codes.values()],
        "dimension": {
            name: {"category": {
                "index": {code: index for index, code in enumerate(entries)},
                "label": {code: code for code in entries},
            }}
            for name, entries in codes.items()
        },
        "value": {"0": 0, "1": 1.5, "2": None},
        "status": {"2": "u", "3": ""},
    }


class RoadFreightTest(unittest.TestCase):
    def test_sparse_decoder_preserves_zero_and_status_only(self):
        observations = decode(fixture())["observations"]
        self.assertEqual([row["flat_index"] for row in observations], [0, 1, 2])
        self.assertEqual(observations[0]["value"], 0)
        self.assertEqual(observations[2]["status"], "u")

    def test_builder_and_independent_validator(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.json"
            source.write_text(json.dumps(fixture()), encoding="utf-8")
            output = root / "output"
            builder = [sys.executable, str(SCRIPTS / "build_star_schema.py"),
                       "--input", str(source), "--output-dir", str(output)]
            validator = [sys.executable, str(SCRIPTS / "validate_outputs.py"),
                         "--input", str(source), "--output-dir", str(output)]
            summary = subprocess.run(builder, check=True, capture_output=True, text=True)
            self.assertIn("Fact rows: 3\nMissing facts: 0\nExtra facts: 0\n", summary.stdout)
            self.assertIn("Status flags: none=2, u=1\n", summary.stdout)
            result = subprocess.run(validator, check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(result.stdout)["actual_fact_rows"], 3)

            fact_file = output / "FactRoadFreight.csv"
            with fact_file.open(newline="", encoding="utf-8") as handle:
                reader = csv.DictReader(handle)
                columns, rows = reader.fieldnames, list(reader)
            rows[0]["ObservationValue"] = "999"
            with fact_file.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=columns)
                writer.writeheader()
                writer.writerows(rows)
            result = subprocess.run(validator, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(json.loads(result.stdout)["value_or_status_mismatches"], 1)

    def test_missing_cached_input_does_not_download(self):
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(
                [sys.executable, str(SCRIPTS / "build_star_schema.py"),
                 "--input", str(Path(directory) / "missing.json"),
                 "--output-dir", str(Path(directory) / "output")],
                capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("missing.json", result.stderr)


if __name__ == "__main__":
    unittest.main()
