# Q4_K layout attribution on one Llama decode shape

This experiment tests whether row64 weight layout alone explains the decode
benefit previously observed with packed weights. The selected Llama 3.1 8B
Q4_K_M shape is `K=14336, N=4096`, present 16 times in the frozen pp512
command program. Its production readers both use the
`ggml_mul_mat_vector_bias_residual_f32_f32` Loom entry, but differ in
activation format, decode algorithm, and launch geometry. All measurements
are on the RX 7900 XTX `gfx1100`, UUID `GPU-fc2143878bea4591`.

## Reader comparison

The controlled pair uses the same F32 activation, residual postops, and
`512 × 128` launch geometry. The native format is Q4_K `4`; packed is
`q4k-packed-k256-row64` format `44`. A benchmark-only change to
`motifs/matmul/vector_activation.loom` disables the F32 pair decoder for
**both** variants, letting the explicit native and row64 F32 vector decoders
run. This change does not alter either weight decode function. The production
pair uses the unmodified frozen source: native format `4` with the F32 pair
decoder (`2048 × 64`), and packed format `44` with Q8_1 x4 activation and an
integer dot reader (`512 × 128`). Their different input sizes and arithmetic
are part of that production route comparison.

| Input ring | Reader | Native median p50 | Packed median p50 | Median paired native − packed |
| --- | --- | ---: | ---: | ---: |
| 1 | Controlled F32 vector | 79.563 µs | 81.356 µs | −1.793 µs |
| 32 | Controlled F32 vector | 95.738 µs | 91.711 µs | +4.078 µs |
| 1 | Production F32 pair / Q8 dot | 45.331 µs | 28.061 µs | +17.242 µs |
| 32 | Production F32 pair / Q8 dot | 52.131 µs | 43.399 µs | +8.789 µs |

The frozen Qwen MoE entry supplies a separate **native Q4_K + Q8_1 x4**
control on the same `K=14336, N=4096` shape and the same native weight and
Q8 activation files. Its median p50 was **15.747 µs** with ring 1 and
**39.705 µs** with ring 32 across three trials. It uses a `512 × 256`
wave32 launch and publishes a plain projection without Llama's fused
residual postops. Its output agrees with the Llama packed Q8 reader to
relative RMS `2.12e-7` (maximum absolute difference `0.00390625`) when
that residual is zero. This demonstrates that a native weight layout can
run fast with Q8 activations. The different reader implementation prevents
using these two timings as a layout-only speedup estimate.

For a closer output-contract comparison, a further row64 Q8 case turns off
only `apply_residual` in the frozen Llama reader; its output is captured from
the same `residual_output` binding. It uses the same nonzero Q8 input and
equivalent Q4 weights as the native-Q8 case. This controls the absence of
residual addition, while keeping each route's own arithmetic and launch
geometry. The row64 Q8 plain reader took **27.761 µs** with ring 1 and
**43.354 µs** with ring 32 (three-trial medians), versus the native Q8
reader's **15.747 µs** and **39.705 µs**. Their outputs agree to relative
RMS `2.12e-7`. These runs were collected in separate trial sequences, so
the difference is descriptive rather than a paired estimate. The native
reader remains `512 × 256` wave32 versus row64's `512 × 128` wave64, and
their decode algorithms differ.

Each row is the median of three alternating trials. Each trial's p50 is
host wall time through queue completion divided by 64 dispatches. The paired
deltas are calculated per trial, then medianed, so a delta need not equal
the subtraction of the displayed variant medians. Ring 1 reuses roughly
33.2 MB of bindings. Ring 32 rotates about 1.06 GB of bindings through each
64-dispatch batch; each binding appears twice per batch. Warmup was three
batches. Actual measured batches per case and min/p50/p90 are retained in
[results.json](results.json), along with all six paired trial deltas in each
comparison. Loom does not report p10 here.

For this one reader and fixture, row64 layout alone has a small, conditional
effect: native is slightly faster with the hot ring, while row64 is about
4.3% faster relative to native with the rotating ring. The production route
gap is larger and changes when activation quantization, reader arithmetic,
and launch geometry change together. The separate native-Q4/Q8 route is
faster than the Llama packed-Q4/Q8 route on this fixture, despite retaining
native weights, reinforcing that layout alone does not set reader speed.
These measurements therefore do not
support attributing the previously observed **12% full-model pp66 decode
throughput gain primarily to row64 layout alone**. They do not apportion
that full-model gain among its Q4 and Q6 kernels or its other runtime effects.
The pp512 model comparison also had a different outcome and is documented in
[the paired model report](../native-decode-compare/REPORT.md).

## Correctness and scope

The controlled variants read equivalent nonzero Q4_K weights. A seeded
fixture varies payload and scale bytes by row and 256-value block, with
finite F16 `d` and `dmin`. `prepare_q4.py` packs the native bytes by the
same 64-row, 16-byte-field permutation as the runtime host materializer.
All 12 controlled output captures contain 4,096 finite nonzero values and
match **bit for bit**. The production native F32 pair output differs from
the controlled F32 result by relative RMS `3.37e-7`; its accumulation order
changes. The Q8_1 x4 input is quantized from that F32 activation with
32-value scales and packed four blocks per 144-byte group, matching the
frozen quantizer layout. The production packed output differs from the F32
result by relative RMS `0.2997%`, consistent with the changed activation
precision on this fixture. This is a bounded check of one synthetic input,
not a general model accuracy result.

The frozen source also contains a **native Q6_K + Q8_1** reader in the
Qwen MoE `ggml_linear_q6k_q8_1_x4` route, using native 210-byte Q6 blocks.
Llama did not select it in these command dumps. It has a different interface
and postops from the Llama residual vector reader, so it is not used as a
matched timing control here. An attempted Q6 format-46/F32 control was
rejected before interpretation: the generic F32 dequantizer has no format-46
branch, and zero-filled preflight inputs had hidden that invalid route. Its
partial raw files are retained only as a diagnostic, under `bench-{native,control,packed}-*`.

Hardware cache counters were unavailable in this toolchain. The Loom counter
probe failed with `UNIMPLEMENTED; unsupported GPU profiling data families
0x10`; the external `rocprofv3` GL2C probe exited successfully but emitted
no counter records for this direct AMD dispatch. The raw commands and logs
are in `profile-*`, `rocprof-*`, and `rocprof-list.*`. Ring size is a cache
pressure proxy, not a measured cache miss rate.

## Reproduction and provenance

The model reader sources are from llama commit
`b7b75b89d60b5008c9503a71154e63797209a9b7` and HRX runtime commit
`82214dfb029975205d1c3a59164b678e2e21fc41`. The archived `loom-link`
and the newer November 4 `loom-benchmark` were used; their hashes, all
manifests, generated Loom sources, fixtures, captured outputs, launch
geometry, and raw result hashes are in `results.json`. The `bench-q4*`
directories contain case JSONL, exact commands, linked source, stdout/stderr,
and output NPY files. `summarize.py` recomputes the table and numeric checks
without GPU work.

`prepare_q4.py` creates the native/row64 fixture and controlled sources;
`prepare_production.py` creates the Q8_1 x4 activation and production cases;
`prepare_native_q8.py` exposes the frozen Qwen reader on the same fixture;
`prepare_packed_plain.py` disables residual addition for the matched Q8
output contract. `run-q4.sh`, `run-q4-production.sh`, `run-native-q8.sh`,
and `run-packed-plain.sh` acquire
`/tmp/hrx-model-survey-runtime.lock` followed by
`/tmp/lemonade-ws-tek-gpu.lock`, pin the GPU UUID, and overwrite their fixed
output paths on rerun. Copy this directory before repeating the trials if
the current raw results must be preserved.
