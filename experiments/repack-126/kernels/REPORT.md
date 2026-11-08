# Q4_K and Q6_K standalone GPU repack measurements

All measurements used the RX 7900 XTX (`gfx1100`,
`GPU-fc2143878bea4591`), ROCm 10.1.0a20260822-1100, and real Llama 3.1
8B Q4_K_M GGUF bytes. The pp66 transition contains 221 tensors and
4,071,161,856 bytes. The pp512 transition contains 31 Q6_K tensors and
777,584,640 bytes. The tensor lists are in `pp66.txt` and `pp512.txt`; their
order and offsets come from the parent workload manifest.

The table gives the median wall time of ten retained samples. Each run first
warms up twice and resets every tensor from a resident seed copy outside the
timed region. The measured transition consists of conversion and copy-back
dispatches only. HIP graph capture/instantiation and initial GGUF upload are
outside the timed region. The event and wall samples, dispatch counts, and
workspace sizes are preserved in each `*-n10.log` and `results.json`.

| Workload | Workspace | Graph forward | Stream forward | Dispatches |
| --- | ---: | ---: | ---: | ---: |
| pp66 | 1 MiB | 35.787 ms | 40.167 ms | 8,608 |
| pp66 | 4 MiB | 23.707 ms | 24.770 ms | 2,150 |
| pp66 | 16 MiB | 18.463 ms | 18.820 ms | 658 |
| pp512 | 1 MiB | 11.619 ms | 12.745 ms | 2,048 |
| pp512 | 4 MiB | 9.906 ms | 10.122 ms | 422 |
| pp512 | 16 MiB | 8.015 ms | 8.013 ms | 122 |

At 16 MiB with graph replay, median inverse times were 23.140 ms for pp66
and 11.341 ms for pp512. Forward then inverse medians were 42.520 ms and
19.653 ms. These are separate measurements that start from the correct
native or packed layout. The forward pilot with three samples is retained as
`pp66-forward-16-graph.log`.

The measured source passed 22 synthetic cases and all 221 real tensors. After
the sweep, the source was cleaned up to follow the workspace style guide and
the supported Q6_K K=2048 shape was added to the synthetic matrix. The final
source passed 24 synthetic shape/batch cases and byte-exact CPU
reference comparisons for all 221 real pp66 tensors in both directions.
Synthetic cases cover in-place LDS groups, global scratch, a final partial
scratch batch, repeated forward/inverse state, and output/scratch guards.
The CPU oracle uses independent field-copy loops matching `host-memory.cpp`;
it does not call the GPU index helper.

The implementation uses HIP rather than Loom because the experiment needs
in-place LDS staging and multi-dispatch scratch orchestration. Q4 global
copies and the copy-back dispatch use 16-byte vector loads/stores. Q6 global
copies still gather/scatter byte fields, so this is a baseline for integration
decisions, not a tuned Q6 bandwidth limit. The benchmark keeps one additional
resident seed copy per tensor solely to reset samples; the algorithm's
extra live workspace is the stated 1, 4, or 16 MiB scratch buffer.

The measured source and binary are frozen as `repack.benchmarked.hip.cpp` and
`repack.benchmarked`; the cleaned final source and binary are `repack.hip.cpp`
and `repack`. The only kernel edit in the cleanup removed an unused local
constant. Final 16 MiB graph confirmation samples were 18.269-18.367 ms for
pp66 and 7.770-8.069 ms for pp512, in line with the sweep. The source,
binary, manifest, and correctness-log SHA-256 values, compiler
version, model hash, source commits, and all raw samples are in `results.json`.
The sweep script exits on any failed command; all sixteen measured runs and
both correctness commands exited successfully.
