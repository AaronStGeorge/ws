#!/usr/bin/env bash
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
model=/home/astgeorg/Dev/ws/lemonade-ws/models/Meta-Llama-3.1-8B-Instruct-GGUF/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf
rocm=/home/astgeorg/.cache/hrx/rocm/10.1.0a20260822-1100
export ROCR_VISIBLE_DEVICES=GPU-fc2143878bea4591
export LD_LIBRARY_PATH="$rocm/lib:${LD_LIBRARY_PATH:-}"

exec 9>/tmp/hrx-model-survey-runtime.lock
flock 9
exec 8>/tmp/lemonade-ws-tek-gpu.lock
flock 8

for workload in pp66 pp512; do
    for workspace_mib in 1 4 16; do
        for execution in stream graph; do
            output="$here/$workload-forward-$workspace_mib-$execution-n10.log"
            if [[ -e "$output" ]]; then
                continue
            fi
            "$here/repack" bench "$here/$workload.txt" 10 1 "$workspace_mib" "$model" "$execution" > "$output"
            cat "$output"
        done
    done
    for mode in 2 3; do
        output="$here/$workload-mode$mode-16-graph-n10.log"
        "$here/repack" bench "$here/$workload.txt" 10 "$mode" 16 "$model" graph > "$output"
        cat "$output"
    done
done
