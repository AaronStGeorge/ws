# Q6_K decode readers: native versus row64 Loom dispatches

This isolates the **31 Q6_K weights** in the Llama 3.1 8B Q4_K_M
`pp512 → decode` transition manifest: 16 attention V weights of shape
`K=4096, N=1024` and 15 residual vector weights of shape
`K=14336, N=4096`. The cases came from the frozen llama/HRX command dumps,
not guessed shapes. Native and row64 use different reader kernels for the
attention V case. The generated [q6native.json](q6native.json) and
[q6packed.json](q6packed.json) retain exact compile parameters, command
counts, and kernel names. Format `6` is native Q6_K; format `46` is
`q6k-packed-k256-row64-scalerow`.

## Measurements

RX 7900 XTX, `gfx1100`, UUID `GPU-fc2143878bea4591`; ROCm root
`/home/astgeorg/.cache/hrx/rocm/10.1.0a20260822-1100`. Each case used
64 dispatches per batch, 3 warmup batches, and a minimum 100 ms measured
period. A score is host wall time through queue completion, divided by 64
logical dispatches; it is not an isolated GPU timestamp. The table reports
the median case p50 over three trials. Weighted totals are
`16 × small p50 + 15 × large p50`, calculated separately for each trial
and then medianed. Hence displayed case medians do not necessarily sum to
the displayed total.

| Input ring | Layout | Small p50 | Large p50 | Weighted p50 |
| --- | --- | ---: | ---: | ---: |
| 1 | row64 packed | 3.659 µs | 21.713 µs | 384.495 µs |
| 1 | native | 4.525 µs | 36.487 µs | 619.705 µs |
| 32 | row64 packed | 6.774 µs | 59.434 µs | 1000.333 µs |
| 32 | native | 5.586 µs | 61.259 µs | 1008.006 µs |

The **paired native minus packed weighted delta** was
`+238.753, +238.060, +233.006 µs` with ring 1, and
`+6.063, +13.144, +10.002 µs` with ring 32. Positive values favor
packed. Ring 32 reduces the measured gap from a median 238.060 µs to
10.002 µs for these isolated dispatches. This does **not** explain the
full-model pp512 result, where selective native decode was about
80 µs/token faster in the [paired model comparison](../native-decode-compare/REPORT.md).
The full model has other kernels, scheduling, memory residency, and runtime
behavior that this isolated benchmark does not reproduce.

The benchmark's input ring includes weight buffers. A ring of 1 uses
about 5.0 MB for the small case and 48.3 MB for the large case. A ring of
32 uses about 161 MB and 1.54 GB respectively, exceeding the GPU's
96 MB Infinity Cache capacity. In this Loom version, a 64-dispatch batch
rotates across 32 binding lists, then repeats them. The reported
`command_buffer_ring_count=1` refers to the batch command buffer and does
not imply that inputs stayed on one binding. The source is
`sources/hrx-system/loom/src/loom/tooling/execution/hal/benchmark.c`, around
the `batch_binding_list_count` and `batch_binding_lists` loop. Reuse in
lower cache levels remains possible; ring 32 is not a claim of guaranteed
cold DRAM access.

The raw [results.json](results.json) records **every trial's** min, p50,
p90, mean, measured batch and dispatch counts, binding bytes, launch geometry,
linked source hashes, result file hashes, tool hashes, and source/manifest
hashes. Loom reports no p10 for this mode. Measured batches ranged from
26 to 426, varying with case runtime. The 12 `bench-*` directories contain
the complete per-case JSONL result, generated source, command JSON, and
stdout/stderr. `summarize.py` regenerates the aggregate without GPU work.

## Scope and correctness

The inputs are synthetic zero-filled buffers. Loom's case preflight passed
in all 24 measured case runs, establishing successful compile and execution, **not**
numeric correctness on nonzero data. The separate
[repack experiment](../kernels/REPORT.md) checks exact native/packed
Q6_K bytes and round trips, and the [paired model comparison](../native-decode-compare/REPORT.md)
checks bounded final logits for pp66. Neither is a standalone nonzero
numeric oracle for these four isolated Loom readers. These timings therefore
characterize the routes under this harness; they do not validate their
numerical equivalence independently.

The benchmark sources were extracted from llama commit
`b7b75b89d60b5008c9503a71154e63797209a9b7`, with HRX runtime commit
`82214dfb029975205d1c3a59164b678e2e21fc41`. The archived `loom-link`
could compile the cases; the archived October `loom-benchmark` could not parse
their generated syntax, so the measured runner is a newer November 4 build.
Both executable SHA-256 values are in `results.json`. This compiler/tool
combination is not guaranteed identical to the frozen full-model binary.

To reproduce, use [run-bench.sh](run-bench.sh) for ring 1 and
[run-rotating.sh](run-rotating.sh) for ring 32; [run-extra-trials.sh](run-extra-trials.sh)
runs two more alternating trials. These scripts pin the GPU UUID and acquire
`/tmp/hrx-model-survey-runtime.lock` before `/tmp/lemonade-ws-tek-gpu.lock`.
The fixed output paths are overwritten on rerun, so copy the directory first
if preserving these raw measurements.


## Activation formats

The native cases consume F32 activation vectors; row64 cases consume Q8_1
packed activations. Activation preparation and weight conversion are outside
these timed dispatches. Attention V includes its cache write, and the down
projection includes residual addition. This compares the existing production
routes, with their captured settings, rather than holding activation arithmetic
constant while changing only weight addressing.
