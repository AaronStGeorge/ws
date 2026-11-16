Issue 157: gfx1151 prefill regression reproduction
================================================

Owner: existing lemonade-ws-y13d worker. Coordinate with parent thread
01a1ae19-bf16-7592-b710-39901f4e2320 and originating bead lemonade-ws-i9kf.11.
Keep both beads open for parent review. No new worker, CI dispatch, production
changes, or PR publication is required for these experiments.

Question
--------
Whole-model Qwen3.5-2B prefill at 256K slowed from 563.18 to 361.10 tokens/s
between the old and current CI baselines on gfx1151. The CI jobs ran on different
physical machines. On one gfx1100 GPU the same workload is unchanged: old legacy
1506.63, current legacy 1507.76, current native 1496.30 tokens/s. This bundle
repeats the comparison on the affected architecture and includes an isolated
attention test. Other kernels, copies, waits and driver behavior remain possible
contributors; attention results alone cannot exclude them.

Prior y13d comment 1450 showed a native-versus-legacy slowdown for 0.8B decode.
That is supporting decode evidence, not a measurement of this 2B prefill case.
Use this exact CI model; the worker's earlier Q4_K_M file has a different hash.

Inputs and immutable provenance
-------------------------------
Full revisions, archive hashes and every package file hash are in pins.json.
Old baseline: llama12fe9afd100dc66506ed035956bd7473ed5f80e6,
HRX82214dfb029975205d1c3a59164b678e2e21fc41.
https://github.com/ROCm/ggml-staging-automation/actions/runs/43755417657
Artifact14178805679, llama-cpp-linux-x86_64.
ZIP SHA256 7c99f7dd0afb472f34920462588f0dd99c08cbda7db18c79452570a1d7bd6640
TAR SHA256 b8ca1116aa8122b17bebe544170ba6c6f83ab929b9a1ceab37464f91dfeb05a5

Current baseline: llama4a5e53048ebc9db933a40b8f091c61dd5c302fea,
HRX8d78611874afe8b7aaaf0227e28e4c3bd632bc99.
https://github.com/ROCm/ggml-staging-automation/actions/runs/43777093001
Artifact14186951175, llama-cpp-linux-x86_64.
ZIP SHA256 eaad6278cd10e576f0871248f6385b811f4a5490396a1619f5d490009aea4e2b
TAR SHA256 cf2d9234e3dd957bdac6f38a35d0d91a9eb13f082a15fe507555fced374fecea

GGUF: Qwen3.5-2B-UD-Q4_K_XL.gguf (model metadata calls it Q4_K-Medium).
SHA256 0af96165ea615bea39a04118d63f0b6d35908aea850ee4a51aa6151d851b8b35
Look in the receiving workspace's shared models/ first. If absent, recover the
exact model from the qualification manifest; do not silently substitute Q4_K_M.
The isolated attention experiment can run without a model using --scope kernel.

artifacts/codegen-{old,current}/ contain actual gfx1151 HSACO, raw .text,
launches, compiler reports, committed sources, final Loom and provenance.
Both compiler artifacts were verified against the exact CI packages. The old
CI HSACO is byte-identical to the retained sources/build.py build used in local
timing. These artifacts are immutable experiment inputs. origin_compile_attention.py is the original capture recipe with its
originating paths, retained as provenance; it is not a portable entry point.
No runtime script changes unrolling, arithmetic, precision, splits or source.

Setup
-----
Read workspace AGENTS.md, docs/style/always.md and docs/hrx-gpu-selection.md.
Use an existing Python environment with NumPy (e.g. workspace .venv). gh must
have read access to ROCm/ggml-staging-automation Actions artifacts. Python must
support tarfile.extractall(filter='data'). No host build is needed. If an exact
package expires, report that first; any fallback build must use sources/build.py
with the pinned sources, retaining separate provenance. Never relabel a locally
rebuilt executable as the downloaded CI artifact.

From the extracted gfx1151-prefill-repro directory:

  python fetch_packages.py --packages /ABSOLUTE/NEW/157-prefill-packages

This downloads by immutable artifact ID, verifies both ZIP and TAR SHA256,
extracts with the data filter, verifies every regular package file, and records
fetch-attempts.json plus logs. The destination must not already exist.

Identify the real gfx1151 UUID and PCI address with the locally installed
rocminfo. Select the machine's agreed GPU lock paths and acquisition order.
Do not copy the originating gfx1100 UUID, PCI address or card0 monitor path.
The runner verifies exactly one ROCr GPU with the requested UUID, gfx1151 and
matching BDFID; discovers native and legacy URIs and explicit HRX indices; lists
all three benchmark devices; and captures process maps and /dev/kfd/render FDs.
It uses the requested PCI sysfs path for temperature, power, clocks and memory.

Whole-model plus isolated attention, default first experiment:

  python run_suite.py \
    --packages /ABSOLUTE/NEW/157-prefill-packages \
    --model /ABSOLUTE/models/Qwen3.5-2B-UD-Q4_K_XL.gguf \
    --uuid GPU-YOUR_GFX1151_UUID --pci 0000:YOUR:GPU.0 \
    --rocminfo /ABSOLUTE/rocm/bin/rocminfo \
    --lock /MACHINE/AGREED/FIRST.lock --lock /MACHINE/AGREED/SECOND.lock \
    --output /ABSOLUTE/NEW/157-prefill-results --scope all --mode prefill

For attention-only progress while obtaining the exact GGUF, omit --model and
use --scope kernel. For optional whole-model decode use --mode both, or run a
separate --mode decode --scope model output. Default is prefill, two measured
repetitions plus llama-bench's default warmup. All outputs must be fresh; keep
failed attempts and use a new output directory for retries.

Exact timed commands
--------------------
The runner records expanded absolute commands and environment per attempt.
It clears GGML_HRX_* and HRX_PROFILE_* overrides, LD_PRELOAD and inherited HIP
visibility; sets ROCR_VISIBLE_DEVICES to the verified UUID and OPENBLAS threads1.
LD_LIBRARY_PATH contains only that arm's package/lib. No tracing, command dumps
or compile instrumentation is enabled during model timings.

For current native and legacy, use the HRX index matching the exact discovered
amdgpu://GPU-UUID or legacy-amdgpu://GPU-UUID URI, respectively. Old legacy must
expose one pinned device, HRX0. Do not assume the two current drivers share the
same HRX index. Each command is equivalent to:

  ROCR_VISIBLE_DEVICES=GPU-UUID HRX_GPU_DRIVER=DRIVER \
    LD_LIBRARY_PATH=PACKAGE/lib OPENBLAS_NUM_THREADS=1 \
    PACKAGE/bin/llama-bench -m EXACT_GGUF -dev VERIFIED_HRX_INDEX \
      -ngl 99 -fa on -p 32768 -n 0 -d 229376 \
      -b 2048 -ub 512 -r 2 -t 16 -o json

Order: current native, current legacy, old legacy, followed by retained old/new
attention on current native and current legacy. Default warmup stays enabled.
Optional decode substitutes -p0 -n256 -d261888. Runs preserve inherited CPU
affinity, record it, and use16threads. Check that affinity is appropriate before
interpreting results. No packages/source checkouts are overwritten.

Attention experiment
--------------------
Actual model command: Q512, KV261632, Q8/KV2 heads, D256, F16 K/V, F32 Q/output,
gate strides512/4096, value_layout1, scale0.0625, dynamic workload executable.
Five warmups per arm,20 samples each in repeated ABBA order, identical seed157
inputs and causal mask. One graph launch plus synchronization per sample,
excluding compilation/upload/download. Save submission/wait/total host times,
input hashes, output arrays and numerical agreement. These are synchronized
host graph latencies, not GPU timestamp durations or an independent CPU oracle.
The wrapper uses the current queue-based API for both retained HSACOs.

Interpretation and follow-up
----------------------------
1. Compare all-model native/legacy first on the SAME physical gfx1151 GPU.
2. Compare current legacy versus old legacy to isolate the runtime/compiler era.
3. Use isolated attention to test whether its generated machine code contributes.
4. If the drivers diverge, separate actual GPU timestamps from submission,
   synchronization, copies, allocation placement and cache/barrier work. If
   attention does not account for the model gap, profile the other kernels and
   runtime operations instead of attributing the whole regression to attention.
5. Retain power/clock/memory metadata. Repeat in reversed order only if concrete
   drift or variability makes the first result ambiguous. Do not extrapolate
   gfx1100 numbers onto gfx1151 or infer a culprit from resource counts alone.

Return summary.json plus inventory.json, stdout/stderr logs, timing samples,
process maps, device FDs, hardware output, monitors and numerical output checks.
Record results on y13d and i9kf.11 and notify the parent. The parent owns review
and closure. Prior gfx1100 REPORT.txt is historical context, not gfx1151 results.

Cleanup
-------
Owned artifacts: extracted bundle, explicit packages directory (ZIP/TAR and
extracted CI binaries), explicit results directory, fetch-attempts.json and
logs. No hidden source patches, generated production files or kernel edits.
Each run records all commands and attempts; failures remain for review. Once
parent review is complete remove only these named experiment directories.
Preserve shared models, source checkouts, agreed lock files and other workers'
results. Releasing a lock does not imply the lock file should be removed.
