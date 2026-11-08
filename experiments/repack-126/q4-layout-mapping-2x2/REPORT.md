# Q4_K layout × Q8 reader mapping at Llama K14336/N4096

This standalone 2×2 experiment answers whether row64 weight layout helps
when activation format and reader schedule are held fixed. It uses the
Llama 3.1 8B Q4_K_M `K=14336, N=4096` weight shape, which appears 16 times
in the frozen pp512 command program. Every cell reads the same nonzero
Q8_1 x4 activation and logically equivalent Q4_K weights, and publishes a
plain F32 projection. The GPU is the RX 7900 XTX `gfx1100`, UUID
`GPU-fc2143878bea4591`.

The two columns are existing reader **mappings**. “Qwen” is the native-Q4/Q8
direct dense reader, with a `512 × 256`, wave32 launch. “Llama” is its
row64-Q4/Q8 vector dot reader with residual addition disabled, with a
`512 × 128`, wave64 launch. These mappings also differ in reduction and dot
implementation. They are not a pure thread-placement toggle.

Within each column, the cross-layout cell changes only Q4_K weight field
addressing in a benchmark copy of the source. The Qwen row64 adapter reads
each 16-byte header or payload field at its `(row group, block, field, row
lane)` address; its Q8 loads, dot arithmetic, reduction, publication, and
launch remain the same. The Llama native adapter reads header and payload
from ordinary 144-byte blocks; its Q8 path and launch remain the same.
The exact source changes are in [qwen-row64.patch](qwen-row64.patch) and
[llama-native.patch](llama-native.patch). The Llama adapter applies to this
single-token, unstaged Q8 path; its unused staged prefetch branch retains
row64 addressing and is outside this experiment's supported scope.

## Results

Each result is the median p50 of three alternating trials, measured as host
wall time through queue completion per logical dispatch. A trial had 64
dispatches per batch and three warmup batches. Ring 1 reuses one resident
binding set (about 33.1 MB); ring 32 rotates about 1.06 GB of binding data
across each 64-dispatch batch. Actual measured batch counts, min/p50/p90,
geometry, binding bytes, every raw result, and source/tool hashes are in
[results.json](results.json).

| Input ring | Reader mapping | Native Q4_K | Row64 Q4_K | Paired row64 − native |
| --- | --- | ---: | ---: | ---: |
| 1 | Qwen Q8 direct | 15.852 µs | 25.290 µs | +9.438 µs |
| 1 | Llama Q8 vector dot | 28.217 µs | 27.720 µs | −0.619 µs |
| 32 | Qwen Q8 direct | 40.358 µs | 46.099 µs | +5.820 µs |
| 32 | Llama Q8 vector dot | 41.889 µs | 43.236 µs | +1.369 µs |

Positive deltas mean row64 is slower. Per-trial Qwen layout deltas were
`+9.454, +9.438, +9.408 µs` with ring 1 and
`+6.193, +5.668, +5.820 µs` with ring 32. Llama deltas were
`−0.497, −0.619, −0.667 µs` and
`+1.167, +1.369, +1.548 µs` respectively. The median difference between
the two layout effects is `−10.057 µs` for ring 1 and `−4.299 µs` for ring
32. This interaction means a layout result from one reader mapping does not
transfer directly to the other.

At this one Q4/Q8 shape, row64 is faster only in the hot Llama case, by
about 2.2% of its native time. It is slower under **both** mappings with the
rotating ring. Thus this evidence does not show a Q4 row64 payoff in a
cache-pressure regime for these reader routes. It does not estimate the
full-model speedup or repack break-even: the model includes other Q4/Q6
weights, kernels, and memory reuse. The earlier full-model and F32-control
results are in [the prior layout report](../layout-attribution/REPORT.md).

## Correctness and provenance

Before any timing sweep, a one-dispatch probe ran all four cells. Every
output contained 4,096 finite nonzero values. Switching layouts within the
Qwen mapping produced **bit-identical** output, as did switching layouts
within the Llama mapping. Across mappings, the same logical output differed
by relative RMS `2.12e-7` and maximum absolute difference `0.00390625`.
All 24 later measured cases also produced bit-identical outputs within
their mapping. The native and row64 fixture files are byte permutations
created from one seeded, row-and-block-varying Q4_K tensor; the Q8 input is
the same in all cells.

The source baseline is llama commit
`b7b75b89d60b5008c9503a71154e63797209a9b7` with HRX runtime commit
`82214dfb029975205d1c3a59164b678e2e21fc41`. The archived `loom-link`
and November 4 `loom-benchmark` hashes are in `results.json`. Source copies
for the four cells are under `source-*`; the `probe-*` and `measure-*`
directories contain linked Loom, exact commands, JSONL, logs, and output
NPY files. `summarize.py` verifies output equality and regenerates the
aggregate without GPU work. Hardware cache counters were unavailable in
this toolchain, as documented in the prior report; ring size is a pressure
proxy, not a measured miss rate.

`run.sh probe` performs the one-dispatch checks. Run `run.sh measure` only
after checking those outputs; it overwrites fixed raw paths. The script pins
the GPU UUID and acquires `/tmp/hrx-model-survey-runtime.lock` before
`/tmp/lemonade-ws-tek-gpu.lock`. Copy the experiment before rerunning if
the current raw results must be preserved.
