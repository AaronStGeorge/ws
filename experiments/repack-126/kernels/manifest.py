"""Extract ordered transition tensors into the standalone HIP runner's input format."""

import json
import sys
from pathlib import Path


def main() -> None:
    manifest = json.loads(Path(sys.argv[1]).read_text())
    workload = manifest["workloads"][sys.argv[2]]
    for tensor in workload["tensors"]:
        kind = {"Q4_K": "q4", "Q6_K": "q6"}[tensor["type"]]
        k, rows = tensor["shape"]
        print(kind, k, rows, tensor["offset"])


if __name__ == "__main__":
    main()
