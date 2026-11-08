# Llama 3.1 8B decode with and without selected row64 weights

This is a ballpark full-model decode comparison on the RX 7900 XTX
(`gfx1100`, `GPU-fc2143878bea4591`) using the same frozen
`candidate-persistent` llama-bench and HRX runtime in both modes. The model is
Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf with SHA-256
`7b064f5842bf9532c91456deda288a1b672397a54fa729aa665952863033557c`.
The binary was built from llama commit
`b7b75b89d60b5008c9503a71154e63797209a9b7` and HRX commit
`82214dfb029975205d1c3a59164b678e2e21fc41`.

An experimental `LD_PRELOAD` shim selects the existing native fallback for
exactly the tensor names in each transition manifest. Its packed mode delegates
the selector unchanged. The shim logs actual host representations acquired by
HRX. For pp66, packed mode acquired 192 Q4_K and 33 Q6_K packed weights;
selective mode acquired 2 Q4_K and 2 Q6_K packed weights. The 221 manifest
names were all matched. For pp512, packed mode again acquired 192 Q4_K and 33
Q6_K packed weights; selective mode acquired 192 Q4_K and 2 Q6_K packed
weights. All 31 pp512 manifest names were matched. Thus the two selective
comparisons align with the separate 221-weight and 31-weight repack costs.

Dispatch traces also show the reader route changes. At pp66, 32 each of the
packed attention Q/K/V readers changed to native vector readers, and 31 packed
fused SwiGLU readers changed to native low-token dot readers. Two fused SwiGLU
readers for weights outside the manifest stayed packed. The selector and host
representation evidence agree with these kernel routes. This comparison
changes activation and reader kernels along with weight layout; it is an
end-to-end route comparison, not a controlled kernel-only experiment.

Each depth used three alternating packed/selective pairs. Every invocation ran
`llama-bench` with 100 decode tokens and three repetitions after a 66- or
512-token prefill. The table uses the six warmed repetitions per mode, excluding
the first repetition in each invocation. All first samples remain in raw JSON.
At depth 512, first repetitions are about 80 ms slower per 100-token run than
the next two, so including them would mix setup into the warm comparison.

| Prefill depth | Packed median | Selective native median | Packed latency reduction | Packed throughput gain | Pair delta range |
| --- | ---: | ---: | ---: | ---: | ---: |
| 66 | 7.806 ms/token | 8.751 ms/token | 10.8% | 12.1% | +0.922 to +0.959 ms/token |
| 512 | 7.913 ms/token | 7.833 ms/token | -1.0% | -1.0% | -0.086 to -0.047 ms/token |

The net saving below is `steps x (selective native - packed) - repack cost`.
It uses the measured 16 MiB graph repack costs of 18.463 ms for pp66 and
8.015 ms for pp512. Positive numbers favor repacking. The pp66 break-even is
about 19.5 decode steps under these warm medians. At pp512, the packed route
was slightly slower in every pair, so the Q6-only repack cost does not recover
within these measured conditions.

| Decode steps | pp66 net saving | pp512 net saving |
| ---: | ---: | ---: |
| 20 | +0.44 ms | -9.62 ms |
| 40 | +19.35 ms | -11.22 ms |
| 60 | +38.26 ms | -12.82 ms |
| 80 | +57.16 ms | -14.43 ms |
| 100 | +76.07 ms | -16.03 ms |

A bounded numeric check captured the final decode logits after a 66-token
prefill. Both routes produced argmax token ID 14924 and identical top-10 token
sets across 128,256 finite logits. Mean absolute difference was 0.0911, RMS
0.1113, and maximum absolute difference 0.8603. This confirms a consistent
top-token result for that one input; it is not a broader accuracy or output
equivalence claim.

`analysis.json` contains every raw sample, pair medians, net savings, layout
counts, and hashes. The twelve `*-tpair*.json` files, corresponding stderr,
and `*.layouts.csv` files are the raw trial evidence. The bounded logits are
`packed-final-logits.bin` and `selective-pp66-final-logits.bin`. Dispatch
traces are under `dispatch-packed` and `dispatch-selective-pp66`. The
`logits-*` directories also contain large captured weight blobs (about 830
MiB total); the two small final-logits files are sufficient to reproduce the
numeric comparison. The measured shim source/binary are frozen as
`layout_shim.measured.cpp` and `liblayout_shim.measured.so`. The cleaned shim
only names a compound condition and adds a null-name guard; it was rebuilt
without another benchmark.

`run-one.sh` sets the GPU UUID, ROCm library paths, model, and benchmark
options, then acquires `/tmp/hrx-model-survey-runtime.lock` followed by
`/tmp/lemonade-ws-tek-gpu.lock`. The performance run inherited no
`GGML_HRX_*`, `HRX_EXPERIMENT_*`, `LD_PRELOAD`, or visible-device variables;
the run script set its own values. `run-pairs.sh` records the alternating
order. Both scripts write fixed names and will overwrite trial files if run
again. Copy this experiment to a new output directory before repeating it.
