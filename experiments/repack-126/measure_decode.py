"""Measure real HRX decode intervals after untimed 66/512-token prefills.

Use the frozen persistent-cache baseline that produced the transition trace.
Raw repetitions are retained; analysis can distinguish first-use preparation
from subsequent repetitions instead of treating compilation as decode cost.
"""

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    snapshot = args.snapshot.resolve()
    executable = snapshot / "bin/llama-bench"
    env = os.environ.copy()
    env["ROCR_VISIBLE_DEVICES"] = "GPU-fc2143878bea4591"
    rocm = Path("/home/astgeorg/.cache/hrx/rocm/10.1.0a20260822-1100")
    env["LD_LIBRARY_PATH"] = f"{snapshot}/bin:{snapshot}/runtime:{rocm}/lib:{rocm}/lib/rocm_sysdeps/lib"
    env["ROCM_PATH"] = str(rocm)
    removed = [key for key in env if key.startswith(("GGML_", "HRX_", "LOOM_", "IREE_", "LLAMA_ARG_"))]
    for key in removed:
        del env[key]
    env.pop("LD_PRELOAD", None)
    env.pop("HIP_VISIBLE_DEVICES", None)
    command = [str(executable), "-m", str(args.model.resolve()), "-ngl", "999",
               "--device", "HRX0", "-fa", "on", "-ctk", "f16", "-ctv", "f16",
               "-t", "8", "--load-mode", "mmap", "--no-host", "0",
               "-b", "512", "-ub", "512", "-p", "0", "-d", "66,512",
               "-n", "1,20,40,60,80,100", "-r", "5", "-o", "json"]
    provenance = {"command": command, "environment": {key: env[key] for key in
                  ("ROCR_VISIBLE_DEVICES", "LD_LIBRARY_PATH", "ROCM_PATH")},
                  "build": json.loads((snapshot / "build.json").read_text()),
                  "model_sha256": digest(args.model),
                  "executable_sha256": digest(executable),
                  "snapshot_files_sha256": digest(snapshot / "files.sha256")}
    (args.output / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    with open("/tmp/hrx-model-survey-runtime.lock", "a") as outer:
        fcntl.flock(outer, fcntl.LOCK_EX)
        with open("/tmp/lemonade-ws-tek-gpu.lock", "a") as inner:
            fcntl.flock(inner, fcntl.LOCK_EX)
            for trial in range(3):
                print(f"decode trial {trial} starting", flush=True)
                start = time.time()
                with (args.output / f"trial-{trial}.json").open("w") as stdout:
                    with (args.output / f"trial-{trial}.stderr").open("w") as stderr:
                        process = subprocess.run(command, env=env, stdout=stdout, stderr=stderr,
                                                 timeout=600, check=False)
                record = {"start": start, "end": time.time(), "exit_code": process.returncode}
                (args.output / f"trial-{trial}.status.json").write_text(json.dumps(record) + "\n")
                if process.returncode:
                    raise RuntimeError(f"Decode trial {trial} failed")
                print(f"decode trial {trial} complete", flush=True)


if __name__ == "__main__":
    main()
