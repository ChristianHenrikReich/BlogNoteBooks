#!/usr/bin/env python3
"""Collect time, token and cost figures for skill runs from Copilot CLI logs."""
import argparse
import csv
import json
import re
from datetime import datetime
from pathlib import Path

SKILL_PREFIX = "/eurostat-road-freight-"
FIELDS = [
    "started", "skill", "session_id", "model", "status", "fact_rows",
    "wall_seconds", "api_seconds", "api_calls", "tool_calls",
    "input_tokens", "cache_read_tokens", "cache_write_tokens",
    "output_tokens", "ai_credits",
]


def timestamp(event):
    return datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00"))


def summary_field(text, name):
    match = re.search(rf"^\W*{name}:\W*([\w/-]+)", text, re.MULTILINE)
    return match.group(1) if match else ""


def measure(events):
    """Measure the turn that invoked the skill; later follow-ups are ignored."""
    # A pasted slash command in some other chat does not invoke the skill.
    if not any(
        event["type"] == "skill.invoked"
        and event["data"].get("name", "").startswith(SKILL_PREFIX[1:])
        for event in events
    ):
        return None
    run = []
    skill = ""
    for event in events:
        if event.get("agentId") is None and event["type"] == "user.message":
            content = event["data"].get("content", "").strip()
            if content and skill:
                break
            if content.startswith(SKILL_PREFIX):
                skill = content.split()[0].removeprefix(SKILL_PREFIX)
        if skill:
            run.append(event)
    if not run:
        return None

    usage = [e["data"]["usage"] for e in run if e["type"] == "session.usage_record"]
    ends = [e for e in run if e["type"] == "assistant.turn_end"]
    if not usage or not ends:
        return None
    reply = next(
        (
            e["data"]["content"]
            for e in reversed(run)
            if e["type"] == "assistant.message" and e["data"].get("content")
        ),
        "",
    )
    nano_credits = sum(
        detail["tokenCount"] * detail["costPerBatch"] / detail["batchSize"]
        for record in usage
        for detail in record.get("copilotUsage", {}).get("tokenDetails", [])
    )

    def total(key):
        return sum(record.get(key, 0) for record in usage)

    return {
        "started": run[0]["timestamp"],
        "skill": skill,
        "model": "+".join(sorted({record["model"] for record in usage})),
        "status": summary_field(reply, "Status"),
        "fact_rows": summary_field(reply, "Fact rows"),
        "wall_seconds": round((timestamp(ends[-1]) - timestamp(run[0])).total_seconds(), 1),
        "api_seconds": round(total("duration") / 1000, 1),
        "api_calls": len(usage),
        "tool_calls": sum(e["type"] == "tool.execution_start" for e in run),
        "input_tokens": total("inputTokens"),
        "cache_read_tokens": total("cacheReadTokens"),
        "cache_write_tokens": total("cacheWriteTokens"),
        "output_tokens": total("outputTokens"),
        "ai_credits": round(nano_credits / 1e9, 4),
    }


def collect(sessions_dir):
    rows = []
    for path in Path(sessions_dir).glob("*/events.jsonl"):
        text = path.read_text(encoding="utf-8")
        if SKILL_PREFIX not in text:
            continue
        events = []
        for line in text.splitlines():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                pass  # a running session may have a half-written last line
        row = measure(events)
        if row:
            rows.append({"session_id": path.parent.name, **row})
    return sorted(rows, key=lambda row: row["started"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sessions-dir", default=Path.home() / ".copilot" / "session-state"
    )
    parser.add_argument("--output", default="benchmark_runs.csv")
    args = parser.parse_args()

    rows = collect(args.sessions_dir)
    with open(args.output, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} runs to {args.output}")


if __name__ == "__main__":
    main()
