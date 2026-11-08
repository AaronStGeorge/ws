# Llama 3.1 8B GPU repack and decode break-even

## Published experiment bundle

This branch preserves the standalone HIP repack implementation, measured and
final source versions, workload manifests, benchmark scripts, raw repack logs,
and supporting decode/layout reports and summary data. It is an experimental
starting point for GPU initial packing, not an integrated HRX implementation.

Detailed supporting decode captures, import manifests, generated binaries,
model/activation/output arrays, and duplicated source trees
remain local and are not included in Git. The retained reports describe the original local evidence bundle; their links
to omitted files refer to that bundle. Some supporting scripts
refer to the original machine's archived builds and source trees; reproduce
them by provisioning the recorded revisions and adjusting those paths. The
standalone repack build and invocation are documented in [kernels/README.md](kernels/README.md).

The standalone native-to-row64 conversion takes **18.46 ms after a 66-token
prefill** and **8.01 ms after a 512-token prefill**, using a reusable **16 MiB
global workspace** on the RX 7900 XTX. These are measured full-transition
wall times, including conversion and copy-back dispatches. They are not sums
of hot single-tensor microbenchmarks.

The [HIP kernels and harness](kernels/repack.hip.cpp) implement both directions
for Q4_K and Q6_K. Whole 64-row groups use LDS when they fit in 64 KiB;
larger groups use the workspace in batches. All actual transition tensors in
this model take the global-workspace path. Q4 and copy-back use 16-byte
vector transfers; Q6 uses byte gathers/scatters and is not a tuned bandwidth
limit. This experiment does not yet insert conversions into HRX command programs.

## Actual workload

The model is `Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf`, 4,920,739,232 bytes,
SHA-256 `7b064f5842bf9532c91456deda288a1b672397a54fa729aa665952863033557c`.
The GPU is RX 7900 XTX, `gfx1100`, UUID `GPU-fc2143878bea4591`.

[extract_workload.py](extract_workload.py) recovers the transition sets from
the preserved tek28 default-placement runtime trace. It verifies original
trace/inventory hashes and the current model hash. Two observed requests per
prefill length agree; subsequent cached program replays emit no new demand
events and are explicitly identified. An independent GGUFReader check also
confirmed every selected tensor's type, dimensions, absolute file offset,
and byte count.

| Prefill | Layout changes at decode | Bytes converted | GiB |
| --- | --- | ---: | ---: |
| 66 tokens | 190 Q4_K + 31 Q6_K, native to row64 | 4,071,161,856 | 3.792 |
| 512 tokens | 31 Q6_K, native to row64 | 777,584,640 | 0.724 |

Q4 weights already use row64 after the longer prefill. Neither captured
transition set contains a tensor demanding two layouts within the same phase.
The [manifest](workload.json) contains the exact tensor lists, phase evidence
coordinates, and source hashes.

The runtime trace and fresh decode measurements use llama.cpp
`b7b75b89d60b5008c9503a71154e63797209a9b7` with HRX
`82214dfb029975205d1c3a59164b678e2e21fc41`. These are the frozen persistent-cache
baseline from the original investigation, not a claim about layout selection
in every newer branch. The standalone packers follow the same byte layout
contract in the inspected llama.cpp checkout `be335351871563a09520b0db4a63c21db2040807`.

## Measured workspace tradeoff

Each cell is the median wall time from ten samples after two warmups. Inputs
are the actual GGUF bytes, with the complete tensor set resident throughout.
Initial upload, allocation, graph creation, and resetting input state are
outside timing. GPU event timing and every wall sample are retained in
[kernel results](kernels/results.json) and the corresponding raw logs.

| Workspace | 66-token prefill: graph / stream | Dispatches | 512-token prefill: graph / stream | Dispatches |
| --- | ---: | ---: | ---: | ---: |
| 1 MiB | 35.79 / 40.17 ms | 8,608 | 11.62 / 12.74 ms | 2,048 |
| 4 MiB | 23.71 / 24.77 ms | 2,150 | 9.91 / 10.12 ms | 422 |
| 16 MiB | 18.46 / 18.82 ms | 658 | 8.01 / 8.01 ms | 122 |

16 MiB is the best tested workspace, not an established optimum. At that size,
graph wall samples span 18.26-19.05 ms for pp66 and 7.43-8.35 ms for pp512.
The graph and stream results for pp512 are effectively indistinguishable in
this run. HIP graph replay measures the schedule on the GPU; it does not
establish HRX integration overhead or dependencies between inference readers.

The algorithm retains the original weight allocation and needs only the stated
workspace. The measurement fixture additionally retains a full seed copy to
restore correct input state outside each timed sample. That seed is benchmark
infrastructure, not required conversion storage. Whole-backend peak memory
has not been measured with repacking integrated.

## Decode break-even

Fresh real HRX decode intervals were measured after untimed 66/512-token
prefills, for 1, 20, 40, 60, 80, and 100 steps. Three processes each recorded
five repetitions per case. First repetitions are retained separately because
some include first-use graph preparation. The settled statistic is the median
of the three process medians over repetitions 2-5. Single-step medians were
7.672 ms and 7.978 ms; multi-step averages were about 7.74-7.76 ms and
7.89-7.90 ms, respectively. All snapshot payload hashes were verified.

**Those existing decode kernels already use row64.** We have not measured a
counterfactual decode implementation that keeps the prefill layout. Let:

- `C` be the measured native-to-row64 transition time;
- `T_packed` be the measured average packed-layout decode step;
- `T_keep` be the unknown average step retaining the prefill layout;
- `N` be actual decode evaluations after prefill, not sampled tokens including
  the first token obtained from prefill logits.

Break-even requires `C + N*T_packed <= N*T_keep`, or a saving of at least
`C/N` per decode step. Using the 16 MiB graph measurements:

| Decode steps | Required saving after pp66 | Required saving after pp512 | Minimum T_keep after pp66 | Minimum T_keep after pp512 |
| ---: | ---: | ---: | ---: | ---: |
| 20 | 0.923 ms/step | 0.401 ms/step | 8.664 ms | 8.288 ms |
| 40 | 0.462 ms/step | 0.200 ms/step | 8.209 ms | 8.090 ms |
| 60 | 0.308 ms/step | 0.134 ms/step | 8.054 ms | 8.030 ms |
| 80 | 0.231 ms/step | 0.100 ms/step | 7.981 ms | 8.003 ms |
| 100 | 0.185 ms/step | 0.080 ms/step | 7.942 ms | 7.979 ms |

For example, at 20 steps after pp66, existing packed decode averages 7.741 ms.
Keeping the prefill layout would have to cost at least 8.664 ms per step for
the 18.46 ms conversion to pay for itself. That boundary represents 10.66%
lower latency, or 11.93% higher throughput. The denominator matters: expressing
the saving as a percentage of the already-packed step gives the latter number.
These are break-even requirements, not achieved inference speedups.

The table charges one forward transition. A later request that needs native
prefill again must also pay the inverse cost. Separate 16 MiB graph inverse
medians were 23.14/11.34 ms for pp66/pp512; measured forward-plus-inverse
round trips were 42.52/19.65 ms. Cold compilation and graph construction would
be additional first-use costs in an integrated implementation.

## Validation and reproduction

Final kernels passed 24 synthetic shape/batch cases plus all 221 real GGUF
tensors in both directions against independent CPU field-copy loops. Checks
cover LDS, global workspace, a partial final batch, repeated forward/inverse
state, exact bytes, and guards. The measured source is preserved alongside
the cleaned source; the cleanup changes host condition naming, removes an
unused constant, and adds Q6 K2048 test coverage. Kernel mappings and launch
algorithms are unchanged. Final-source confirmation timings agree with the
sweep. See [kernel report](kernels/REPORT.md) for the source/compiler hashes
and detailed measurement contract.

The original missing-ROCm-library decode startup failure is preserved in
`results/decode/`; it produced no inference measurements. The corrected,
successful three-process run is in `results/decode-rocm/`.

From the workspace root, reproduce analysis without GPU work:

```sh
python3 experiments/repack-126/summarize_decode.py experiments/repack-126/results/decode-rocm
python3 experiments/repack-126/analyze.py \
  --kernels experiments/repack-126/kernels \
  --decode experiments/repack-126/results/decode-rocm/summary.json \
  --workload experiments/repack-126/workload.json \
  --output experiments/repack-126/results/analysis.json
```

[Kernel instructions](kernels/README.md) describe compilation and execution.
Pin the GPU before builds/runs and take the two ordered GPU locks described
in `run-sweep.sh`. Preserve existing outputs and use a new result directory
for new measurements. Binaries remain in the worker checkout identified by
[import verification](results/kernel-import-verification.json); source and raw
logs are copied here. [measure_decode.py](measure_decode.py) records the full
model benchmark command and environment and requires a fresh output directory.

All timings, formula outputs, and percentages are available in
[analysis.json](results/analysis.json). The remaining system experiment is
to insert repacks at actual layout transitions, validate cached replay and
reader ordering, and validate the end-to-end savings against the keep-layout alternative measured below.


## Measured decode comparison

A matched frozen binary comparison now measures the keep-layout alternative.
An experimental selector disables row64 only for the tensors in each transition
manifest; all other weights retain their baseline layouts. The model and GPU
are the same as above. Each case has three alternating pairs of 100-token decode
runs, with three repetitions per process. The first repetition is excluded for
warm measurements; numbers below are medians of the remaining six samples.

| Prefill tokens | Keep transition weights native (ms/token) | Row64 (ms/token) | Row64 throughput change | One-time repack | Estimated break-even |
|---:|---:|---:|---:|---:|---:|
| 66 | 8.7511 | 7.8058 | +12.11% | 18.46 ms | About 20 decode tokens |
| 512 | 7.8329 | 7.9131 | -1.01% | 8.01 ms | No payback measured |

The short-prefill comparison changes 190 Q4 and 31 Q6 weights. The long-prefill
comparison changes only 31 Q6 weights, leaving Q4 in row64. Existing native
fallbacks use different reader kernels and may change activation representation;
this measures the available execution paths, not an isolated layout effect.

Estimated total time saved is `tokens * (native_ms - row64_ms) - repack_ms`.
Positive values favor converting to row64. These projections combine warmed
full-model decode measurements with the standalone GPU repack cost; integrated
transition overhead and conversion back are excluded.

| Decode tokens | Net saving after 66-token prefill | Net saving after 512-token prefill |
|---:|---:|---:|
| 20 | 0.44 ms | -9.62 ms |
| 40 | 19.35 ms | -11.22 ms |
| 60 | 38.26 ms | -12.82 ms |
| 80 | 57.16 ms | -14.43 ms |
| 100 | 76.07 ms | -16.03 ms |

The 20-token short-prefill estimate has little margin for integration overhead.
The longer decode horizons support trying integration for that transition;
the Q6-only transition does not currently justify conversion.

See the [comparison report](native-decode-compare/REPORT.md) for route evidence,
raw timings, provenance, and the bounded logits check (same top token and top-10
set for one input, with numerical differences). Source and evidence are copied
here; shared-library binaries and large weight dumps remain in the worker
checkout. Import hashes are recorded in
[decode-comparison-import.json](results/decode-comparison-import.json).


## Isolated Q6 Loom comparison

[Q6 kernel report](q6-loom-bench/REPORT.md) compares the actual native and row64
single-token attention V and FFN down projection routes at the two transition
shapes. Three trials show a large row64 advantage with one reused buffer set,
but only a 6–13 microsecond weighted advantage over 31 operations with 32
rotating sets. That small advantage does not explain the full-model Q6-only
regression. Activation preparation is excluded, inputs are synthetic, and the
Loom compiler differs from the frozen full-model binary. Raw timings, exact
configs, linked sources, and import hashes are preserved with the report.


## Separating layout from activation and kernel changes

The [layout attribution report](layout-attribution/REPORT.md) adds a Q4
K14336/N4096 control with identical F32 activation, arithmetic path, postops,
and launch geometry. Native and row64 outputs match bit for bit on varied
nonzero fixtures. The rotating-set timing is 95.738 versus 91.711 microseconds;
the reused-set timing is 79.563 versus 81.356 microseconds. Thus the layout-only
effect in this implementation is modest and depends on memory reuse.

An existing native Q4/Q8 reader was also measured. With residual addition
excluded on both routes, native/Q8 takes 39.705 microseconds versus row64/Q8
43.354 with rotating sets (15.747 versus 27.761 with reused sets). These use
different kernels and geometry, and separate trial sequences. Outputs agree
at relative RMS 2.12e-7. This shows a fast native-layout Q8 alternative exists
for this shape; it does not apportion the previous full-model 12% gain.

Counter enumeration succeeded, but Loom counter capture was unimplemented
and the external rocprofv3 probe produced no counter records. All timings,
correctness checks, source changes, commands, and unsuccessful probes are
preserved. Unsupported preliminary Q6/F32 results are explicitly excluded
from interpretation. No production dispatch selection was changed.

## Q4 layout and reader mapping interaction

The [2×2 experiment](q4-layout-mapping-2x2/REPORT.md) crosses native and row64
weights with two Q8 reader schedules at K14336/N4096, single-token decode.
Within each reader, only weight addresses change; outputs are bit-identical.
Native weights with the native reader are fastest in both reused and rotating
buffer regimes. The row64 reader gains about 2% from row64 with reused weights,
but loses about 3% with rotating weights. Across readers, arithmetic and
reduction schedules also differ. These results cover one shape and do not
establish a whole-model speedup or repack payback. All 24 runs passed; raw
outputs, timings, source patches, and import hashes are retained.
