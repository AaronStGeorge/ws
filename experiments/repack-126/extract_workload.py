"""Recover phase-specific repacks from the preserved tek28 runtime trace.

The manifest uses actual GGUF byte ranges, allowing the standalone GPU runner
to exercise the same tensors without loading an inference runtime.
"""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def region(event):
    return (event["identity"], event["generation"], event["offset"],
            event["region_length"], event["region_type"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace-dir", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    analysis_path = args.trace_dir / "analysis.json"
    trace_path = args.trace_dir / "trace.jsonl"
    inventory_path = args.trace_dir / "model-tensors.json"
    run_path = args.trace_dir / "run.json"
    run = json.loads(run_path.read_text())
    analysis = json.loads(analysis_path.read_text())
    inventory = json.loads(inventory_path.read_text())
    if analysis["evidence_failures"]:
        raise ValueError(analysis["evidence_failures"])
    if run["status"] != "ok":
        raise ValueError("Original runtime capture failed")
    if digest(trace_path) != run["trace_sha256"]:
        raise ValueError("Trace hash differs from original capture")
    if digest(inventory_path) != run["tensor_inventory_sha256"]:
        raise ValueError("Inventory hash differs from original capture")
    model_hash = digest(args.model)
    if model_hash != inventory["model_sha256_expected"]:
        raise ValueError("GGUF differs from the measured model")
    if args.model.stat().st_size != inventory["model_size"]:
        raise ValueError("GGUF size differs from tensor inventory")
    rows = [json.loads(line) for line in trace_path.read_text().splitlines()]
    header = rows[0]
    if header["overflow"]:
        raise ValueError("Trace overflow")
    if len(rows) != 1 + 2 * header["events"]:
        raise ValueError("Incomplete trace")
    events = []
    names = {}
    for index, (event, metadata) in enumerate(zip(rows[1::2], rows[2::2])):
        if metadata["event_index"] != index:
            raise ValueError("Unpaired trace metadata")
        merged = event | {k: v for k, v in metadata.items()
                          if k not in ("operation", "event_index")}
        if not merged["success"]:
            raise ValueError("Failed trace event")
        if merged["operation"] == "weight_source":
            names[region(merged)] = merged["tensor_name"]
        if merged["operation"] == "weight_demand":
            events.append(merged)
    tensors = {row["name"]: row for row in inventory["tensors"]}
    workloads = {}
    observed_requests = []
    cached_requests = []
    for request in analysis["requests"]:
        if request["phase_mismatches"]:
            raise ValueError("Trace phase mismatch")
        phases = []
        for phase in ("prefill", "first_autoregressive_step"):
            interval = request["phases"][phase]
            demands = defaultdict(set)
            for event in events:
                in_phase = interval["start_ns"] <= event["start_ns"] < interval["end_ns"]
                quantized = event["region_type"] in (12, 14)
                eligible = in_phase and quantized
                if eligible:
                    demands[region(event)].add(event["layout"])
            phases.append(demands)
        prefill, decode = phases
        no_prefill_demands = not prefill
        no_decode_demands = not decode
        cached_programs = no_prefill_demands and no_decode_demands
        coordinate = [request["prompt_tokens"], request["repetition"]]
        if cached_programs:
            cached_requests.append(coordinate)
            continue
        if min(len(prefill), len(decode)) < 225:
            raise ValueError("Partial phase demand capture")
        observed_requests.append(coordinate)
        changes = []
        conflicts = []
        for key, destination in decode.items():
            source = prefill.get(key)
            if source is None:
                continue
            multiple_source = len(source) != 1
            multiple_destination = len(destination) != 1
            duplicate_demand = multiple_source or multiple_destination
            if duplicate_demand:
                conflicts.append(names[key])
                continue
            if source == destination:
                continue
            tensor = tensors[names[key]]
            if tensor["bytes"] != key[3]:
                raise ValueError("Trace region differs from GGUF tensor")
            changes.append(tensor | {"source_layout": next(iter(source)),
                                      "destination_layout": next(iter(destination))})
        changes.sort(key=lambda tensor: tensor["offset"])
        name = f"pp{request['prompt_tokens']}"
        workload = {"tensors": changes, "duplicate_demand": conflicts,
                    "tensor_count": len(changes), "bytes": sum(t["bytes"] for t in changes),
                    "types": dict(Counter(t["type"] for t in changes))}
        previous = workloads.setdefault(name, workload)
        if previous != workload:
            raise ValueError(f"Transition set changes across observed requests: {name}")
    result = {"model": str(args.model.resolve()), "model_sha256": model_hash,
              "baseline_llama_commit": run["snapshot"]["build"]["llama_cpp_commit"],
              "baseline_hrx_commit": run["snapshot"]["build"]["hrx_system_commit"],
              "provenance": {str(p): digest(p) for p in (analysis_path, trace_path, inventory_path, run_path)},
              "observed_requests": observed_requests, "cached_requests_without_new_demands": cached_requests,
              "workloads": workloads}
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: {f: v for f, v in w.items() if f != "tensors"}
                      for k, w in workloads.items()}, indent=2))


if __name__ == "__main__":
    main()
