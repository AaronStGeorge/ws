"""Collate raw transition samples and source provenance without discarding samples."""

import hashlib
import json
import statistics
from pathlib import Path


HERE = Path(__file__).resolve().parent


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sample_fields(line: str) -> dict:
    parts = line.split(",")
    result = {parts[i]: parts[i + 1] for i in range(0, len(parts), 2)}
    return {
        "index": int(result["sample"]),
        "execution": result["execution"],
        "direction": result["direction"],
        "device_ms": float(result["device_ms"]),
        "wall_ms": float(result["wall_ms"]),
        "dispatches": int(result["dispatches"]),
        "workspace_bytes": int(result["workspace_bytes"]),
    }


def main() -> None:
    runs = []
    for path in sorted(HERE.glob("*-n10.log")):
        lines = path.read_text().splitlines()
        samples = [sample_fields(line) for line in lines if line.startswith("sample,")]
        assert len(samples) == 10, path
        gpu = lines[0].split(",")
        assert gpu[0] == "gpu", path
        runs.append({
            "log": path.name,
            "log_sha256": sha256(path),
            "gpu": gpu[1],
            "arch": gpu[2],
            "resident_bytes": int(gpu[4]),
            "tensor_count": int(gpu[6]),
            "median_wall_ms": statistics.median(s["wall_ms"] for s in samples),
            "samples": samples,
        })
    result = {
        "gpu_uuid": "GPU-fc2143878bea4591",
        "rocm_root": "/home/astgeorg/.cache/hrx/rocm/10.1.0a20260822-1100",
        "hip_version": "7.16.26332-0000000",
        "compiler": "AMD clang version 23.0.0git, llvm-project 0bace1908348b840e6aa1b4b6e12151dae208158",
        "build": "hipcc -O3 --offload-arch=gfx1100 -std=c++17 repack.hip.cpp -o repack",
        "llama_commit": "be335351871563a09520b0db4a63c21db2040807",
        "hrx_commit": "0a5aedd24efebb4ca307cf600e53d2b8eba90e55",
        "model_sha256": "7b064f5842bf9532c91456deda288a1b672397a54fa729aa665952863033557c",
        "benchmark_source_file": "repack.benchmarked.hip.cpp",
        "benchmark_binary_file": "repack.benchmarked",
        "source_sha256": sha256(HERE / "repack.benchmarked.hip.cpp"),
        "binary_sha256": sha256(HERE / "repack.benchmarked"),
        "manifest_sha256": {name: sha256(HERE / f"{name}.txt") for name in ("pp66", "pp512")},
        "correctness": {
            "synthetic_cases": len((HERE / "correct-synthetic.log").read_text().splitlines()),
            "real_tensors": len((HERE / "correct-real.log").read_text().splitlines()),
            "real_log_sha256": sha256(HERE / "correct-real.log"),
        },
        "final_validation": {
            "source_file": "repack.hip.cpp",
            "binary_file": "repack",
            "source_sha256": sha256(HERE / "repack.hip.cpp"),
            "binary_sha256": sha256(HERE / "repack"),
            "synthetic_cases": len((HERE / "correct-synthetic-final.log").read_text().splitlines()),
            "real_tensors": len((HERE / "correct-real-final.log").read_text().splitlines()),
            "confirmation_logs": {
                name: sha256(HERE / name) for name in (
                    "pp66-forward-16-graph-final.log", "pp512-forward-16-graph-final.log"
                )
            },
        },
        "runs": runs,
    }
    (HERE / "results.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
