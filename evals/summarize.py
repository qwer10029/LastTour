"""Print a paired Markdown comparison from the End Journey scorecard."""

import argparse
import csv
import json
import math
import re
import sys
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
SCHEMA = json.loads((HERE / "scorecard_schema.json").read_text(encoding="utf-8"))
FIELDS = SCHEMA["required"]
METRICS = FIELDS[3:]
ARMS = SCHEMA["properties"]["arm"]["enum"]
RATES = {"pass_at_1", "manual_fix_required"}


def parse_row(row):
    if None in row or None in row.values():
        raise ValueError("wrong number of columns")
    row = {key: value.strip() for key, value in row.items()}
    if not re.fullmatch(SCHEMA["properties"]["task_id"]["pattern"], row["task_id"]):
        raise ValueError("expected task_id T01 through T10")
    if row["arm"] not in ARMS:
        raise ValueError("expected arm baseline or with_harness")
    if not re.fullmatch(r"[0-9]+", row["trial"]) or int(row["trial"]) < 1:
        raise ValueError("trial must be a positive integer")
    row["trial"] = int(row["trial"])
    if not any(row[key] for key in METRICS):
        return None  # Untouched template row.
    for key in METRICS:
        value = row[key]
        if key == "wall_time_sec":
            row[key] = float(value)
            if not math.isfinite(row[key]) or row[key] < 0:
                raise ValueError("wall_time_sec must be finite and nonnegative")
        elif key in RATES and value not in ("0", "1"):
            raise ValueError(f"{key} must be 0 or 1")
        elif not re.fullmatch(r"[0-9]+", value):
            raise ValueError(f"{key} must be a nonnegative integer")
        else:
            row[key] = int(value)
    if row["pass_at_1"] and (row["retry_rounds"] or row["manual_fix_required"]):
        raise ValueError("a first-pass success cannot have retries or a manual fix")
    return row


def read_pairs(path):
    trials = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if sorted(reader.fieldnames or []) != sorted(FIELDS):
            raise ValueError("expected the columns in results.template.csv")
        for raw in reader:
            try:
                row = parse_row(raw)
            except ValueError as exc:
                raise ValueError(f"line {reader.line_num}: {exc}") from exc
            if row is None:
                continue
            pair = trials.setdefault((row["task_id"], row["trial"]), {})
            if row["arm"] in pair:
                raise ValueError(f"line {reader.line_num}: duplicate task, trial and arm")
            pair[row["arm"]] = row
    pairs = [pair for pair in trials.values() if len(pair) == 2]
    if len(pairs) < len(trials):
        print(f"Excluded {len(trials) - len(pairs)} unpaired runs.", file=sys.stderr)
    return pairs


def summarize(pairs):
    print("| Metric | Baseline | With Harness |")
    print("| --- | ---: | ---: |")
    print(f"| Matched runs | {len(pairs)} | {len(pairs)} |")
    for key in METRICS:
        label = "rate" if key in RATES else "mean"
        fmt = ".1%" if key in RATES else ".2f"
        cells = [
            format(mean(pair[arm][key] for pair in pairs), fmt) if pairs else "—"
            for arm in ARMS
        ]
        print(f"| `{key}` ({label}) | {cells[0]} | {cells[1]} |")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, nargs="?", default=HERE / "results.csv")
    try:
        summarize(read_pairs(parser.parse_args().csv))
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
