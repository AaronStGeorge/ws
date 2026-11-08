# Standalone row64 repack experiment

`repack.hip.cpp` measures in-place layout changes for native Q4_K and Q6_K
weights. Its CPU oracle follows the permutations in
`sources/llama.cpp/ggml/src/ggml-hrx/runtime/host-memory.cpp` at llama commit
`be335351871563a09520b0db4a63c21db2040807`. Each 64-row group stays in
LDS when it fits in 64 KiB. Larger groups use a bounded global scratch buffer,
with one conversion and one copy-back launch per batch. The same scratch is
reused across every tensor; the benchmark also keeps a separate resident seed
copy for resets outside the measured transition.

This is a HIP baseline. Loom and loom-benchmark would require a separate
implementation of the in-place group staging and batch orchestration. The
standalone program leaves backend code untouched and makes dispatch and wall
cost visible before choosing an integration surface.

Build with the ROCm 10.1 HIP compiler:

```sh
ROCM=/home/astgeorg/.cache/hrx/rocm/10.1.0a20260822-1100
export ROCR_VISIBLE_DEVICES=GPU-fc2143878bea4591
"$ROCM/bin/hipcc" -O3 --offload-arch=gfx1100 -std=c++17 repack.hip.cpp -o repack
```

Extract either workload from the parent workload JSON:

```sh
python3 manifest.py /path/to/workload.json pp66 > pp66.txt
python3 manifest.py /path/to/workload.json pp512 > pp512.txt
```

The manifest lines are `q4|q6 K rows GGUF_absolute_offset`. Run `correct`
for synthetic shapes, then `correct-real pp66.txt /path/to/model.gguf` for all
real tensors. `bench` uses actual resident GGUF byte ranges when given that
file. Modes `1`, `2`, and `3` mean forward, roundtrip, and inverse. The final
argument `graph` uses captured HIP graph replay; omit it for stream launches.
Two warmups precede all recorded samples. Each sample copies from the correct
layout seed before GPU event and wall clocks start.

```sh
ROCR_VISIBLE_DEVICES=GPU-fc2143878bea4591 ./repack bench pp66.txt 10 1 16 /path/to/model.gguf graph
```

`bash run-sweep.sh /path/to/new-results [/path/to/model.gguf]` takes the GPU
locks and repeats the workspace sweep. It requires a new output directory to
preserve earlier measurements. `run-sweep.benchmarked.sh` preserves the original
launcher used for the retained results.
