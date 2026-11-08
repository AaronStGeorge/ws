"""Combine full-transition GPU timings with real decode interval measurements.

Break-even is C + N*T_packed <= N*T_keep. The measured existing decode time
is T_packed. T_keep is the unmeasured counterfactual that retains the prefill
layouts; at break-even it must be T_packed + C/N.
"""

import argparse
import csv
import json
import math
from pathlib import Path
import re
from statistics import median


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kernels", type=Path, required=True)
    parser.add_argument("--decode", type=Path, required=True)
    parser.add_argument("--workload", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.workload.read_text())
    decode = json.loads(args.decode.read_text())
    decode_rows = {(row["depth"], row["steps"]): row for row in decode["measurements"]}
    transitions = []
    for path in sorted(args.kernels.glob("*-n10.log")):
        match = re.fullmatch(r"(pp66|pp512)-(forward|inverse|mode2|mode3)-(1|4|16)-(graph|stream)-n10.log", path.name)
        if not match:
            continue
        workload, direction, workspace, mode = match.groups()
        direction = {"mode2": "roundtrip", "mode3": "inverse"}.get(direction, direction)
        samples = []
        for row in csv.reader(path.read_text().splitlines()):
            if row[0] != "sample":
                continue
            sample = dict(zip(row[2::2], row[3::2]))
            sample["sample"] = int(row[1])
            for key in ("device_ms", "wall_ms"):
                sample[key] = float(sample[key])
                if not math.isfinite(sample[key]):
                    raise ValueError(f"Nonfinite time in {path}")
                if sample[key] <= 0:
                    raise ValueError(f"Nonpositive time in {path}")
            for key in ("dispatches", "workspace_bytes"):
                sample[key] = int(sample[key])
            if sample["execution"] != mode:
                raise ValueError("Execution mode differs from filename")
            if sample["direction"] != direction:
                raise ValueError("Direction differs from filename")
            samples.append(sample)
        if [sample["sample"] for sample in samples] != list(range(10)):
            raise ValueError(f"Missing samples in {path}")
        expected_workspace = int(workspace) * 1024**2
        expected_dispatches = 0
        for tensor in manifest["workloads"][workload]["tensors"]:
            k, rows = tensor["shape"]
            block_bytes = 144 if tensor["type"] == "Q4_K" else 210
            group_bytes = 64 * (k // 256) * block_bytes
            if group_bytes <= 65536:
                expected_dispatches += 1
            else:
                groups_per_batch = expected_workspace // group_bytes
                expected_dispatches += 2 * math.ceil((rows // 64) / groups_per_batch)
        if direction == "roundtrip":
            expected_dispatches *= 2
        for sample in samples:
            if sample["dispatches"] != expected_dispatches:
                raise ValueError("Dispatch count differs from workload")
            if sample["workspace_bytes"] != expected_workspace:
                raise ValueError("Workspace differs from filename")
        transitions.append({"workload": workload, "direction": direction, "mode": mode,
                            "workspace_mib": int(workspace), "dispatches": expected_dispatches,
                            "median_device_ms": median(s["device_ms"] for s in samples),
                            "median_wall_ms": median(s["wall_ms"] for s in samples),
                            "wall_range_ms": [min(s["wall_ms"] for s in samples),
                                              max(s["wall_ms"] for s in samples)],
                            "samples": samples, "source": str(path)})
    required = {(w, m, size) for w in ("pp66", "pp512")
                for m in ("graph", "stream") for size in (1, 4, 16)}
    observed = {(t["workload"], t["mode"], t["workspace_mib"])
                for t in transitions if t["direction"] == "forward"}
    if required != observed:
        raise ValueError(f"Incomplete forward sweep: missing {required - observed}")
    amortization = []
    for transition in transitions:
        if transition["direction"] != "forward":
            continue
        cost = transition["median_wall_ms"]
        depth = int(transition["workload"][2:])
        for steps in (20, 40, 60, 80, 100):
            reference = decode_rows[(depth, steps)]["median_step_ms"]
            saving = cost / steps
            minimum_keep_time = reference + saving
            amortization.append({"workload": transition["workload"],
                                 "workspace_mib": transition["workspace_mib"],
                                 "mode": transition["mode"], "steps": steps,
                                 "transition_ms": cost, "measured_packed_step_ms": reference,
                                 "required_saving_ms_per_step": saving,
                                 "saving_as_percent_of_measured_packed_step": 100 * saving / reference,
                                 "minimum_keep_prefill_layout_step_ms": minimum_keep_time,
                                 "latency_reduction_percent_at_break_even": 100 * saving / minimum_keep_time,
                                 "throughput_increase_percent_at_break_even": 100 * saving / reference})
    result = {"formula": "required saving per step = transition_ms / decode_steps",
              "interpretation": "Existing measured decode already uses row64. Break-even requires "
              "the unmeasured keep-prefill-layout alternative to take at least T_packed+C/N. "
              "Percent of measured packed time equals throughput advantage at that boundary; "
              "latency reduction uses the slower alternative as its denominator. "
              "No achieved speedup or measured native-only baseline is claimed. "
              "Costs cover one warm native-to-row64 transition, excluding initialization, "
              "graph construction, and any later inverse transition.",
              "transitions": transitions, "amortization": amortization}
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    for t in transitions:
        print(t["workload"], t["direction"], t["mode"], t["workspace_mib"],
              f"{t['median_wall_ms']:.3f} ms", t["dispatches"])
    print("16MiB graph break-even:")
    for row in amortization:
        selected_size = row["workspace_mib"] == 16
        selected_mode = row["mode"] == "graph"
        selected = selected_size and selected_mode
        if selected:
            print(row["workload"], row["steps"],
                  f"{row['required_saving_ms_per_step']:.4f} ms/step",
                  f"keep-layout threshold {row['minimum_keep_prefill_layout_step_ms']:.4f} ms/step")


if __name__ == "__main__":
    main()
