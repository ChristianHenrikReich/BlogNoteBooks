import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from collect_benchmark import measure


def event(kind, second, **data):
    return {"type": kind, "timestamp": f"2026-01-01T00:00:{second:02d}Z", "data": data}


def usage(second, tokens):
    return event("session.usage_record", second, usage={
        "model": "m", "duration": 1000, "inputTokens": tokens,
        "copilotUsage": {"tokenDetails": [
            {"tokenCount": tokens, "costPerBatch": 2e9, "batchSize": 100},
        ]},
    })


class MeasureTest(unittest.TestCase):
    def test_counts_only_the_skill_turn(self):
        command = "/eurostat-road-freight-script-assisted"
        row = measure([
            event("skill.invoked", 0, name=command[1:]),
            event("user.message", 0, content=command),
            event("user.message", 1, content=""),
            usage(2, 100),
            event("assistant.message", 3, content="Status: incomplete\nFact rows: n/a"),
            event("assistant.turn_end", 4),
            event("user.message", 30, content="why incomplete"),
            usage(31, 999),
            event("assistant.turn_end", 32),
        ])
        self.assertEqual(row["skill"], "script-assisted")
        self.assertEqual(row["wall_seconds"], 4)
        self.assertEqual(row["input_tokens"], 100)
        self.assertEqual(row["ai_credits"], 2)
        self.assertEqual(row["fact_rows"], "n/a")

    def test_ignores_a_pasted_command_without_an_invocation(self):
        self.assertIsNone(measure([
            event("user.message", 0, content="/eurostat-road-freight-instructions-only"),
            usage(1, 100),
            event("assistant.turn_end", 2),
        ]))


if __name__ == "__main__":
    unittest.main()
