"""Summarize settled decode while retaining first-use timing separately."""

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
from statistics import median


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    groups = defaultdict(list)
    for trial in range(3):
        status = json.loads((args.directory / f"trial-{trial}.status.json").read_text())
        if status["exit_code"] != 0:
            raise ValueError("Failed benchmark invocation")
        rows = json.loads((args.directory / f"trial-{trial}.json").read_text())
        coordinates = {(row["n_depth"], row["n_gen"]) for row in rows}
        expected = {(depth, count) for depth in (66, 512) for count in (1, 20, 40, 60, 80, 100)}
        if coordinates != expected:
            raise ValueError("Incomplete benchmark invocation")
        for row in rows:
            if row["devices"] != "HRX0":
                raise ValueError("Unexpected backend")
            if row["build_commit"] != "b7b75b89d":
                raise ValueError("Unexpected baseline build")
            samples = row["samples_ns"]
            if len(samples) != 5:
                raise ValueError("Missing repetitions")
            if not all(math.isfinite(value) and value > 0 for value in samples):
                raise ValueError("Invalid duration")
            groups[(row["n_depth"], row["n_gen"])].append({
                "trial": trial, "first_ms": samples[0] / 1e6,
                "settled_ms": [value / 1e6 for value in samples[1:]],
                "all_samples_ms": [value / 1e6 for value in samples]})
    summaries = []
    for (depth, count), trials in sorted(groups.items()):
        medians = [median(trial["settled_ms"]) for trial in trials]
        duration = median(medians)
        summaries.append({"depth": depth, "steps": count,
                          "median_duration_ms": duration,
                          "median_step_ms": duration / count,
                          "trial_median_ms": medians,
                          "trial_median_step_range_ms": [min(medians) / count, max(medians) / count],
                          "all_samples_median_step_ms": median(
                              value for trial in trials for value in trial["all_samples_ms"]) / count,
                          "trials": trials})
    result = {"policy": "Three processes, five repetitions each. First repetition retained separately; "
              "median of the three process medians over the remaining four repetitions. "
              "Prefill/depth restoration is outside the timed decode interval. "
              "This measures the existing row64 decode implementation, not a hypothetical native-only baseline.",
              "measurements": summaries}
    (args.directory / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    for row in summaries:
        print(f"depth={row['depth']} steps={row['steps']} ms/step={row['median_step_ms']:.4f}")


if __name__ == "__main__":
    main()
