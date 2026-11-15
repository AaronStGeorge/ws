# gfx1151 split-KV chart reproduction

Handoff for bead `lemonade-ws-y13d`, originating from `lemonade-ws-i9kf.11`.
The archive contains the harness source, Loom helpers, reference data and charts,
a per-file manifest, and the complete reproduction recipe. No runtime binaries.

Verify SHA256SUMS, then extract the archive at the gfx1151 workspace root.
Read REPRODUCE-gfx1151.txt before running: the scripts require the documented
architecture, runtime-path and full-sweep adaptations on the receiving machine.
Build through sources/build.py; select and pin the supported GPU as documented.

## Exact source pins

Run at the receiving workspace root, preserving any local source edits first:

```bash
git -C sources/llama.cpp fetch git@github.com:AMD-Ecosystem/llama.cpp.git refs/heads/users/astgeorg/157-split-kv-256k
git -C sources/llama.cpp switch --detach 2e340b8f1599a5c99e79f269236075aac7d6671c
git -C sources/hrx-system fetch git@github.com:ROCm/hrx-system.git 82214dfb029975205d1c3a59164b678e2e21fc41
git -C sources/hrx-system switch --detach 82214dfb029975205d1c3a59164b678e2e21fc41
```

The required llama.cpp commit already contains eight-way interleaved unrolling.
This v2 harness runs the committed kernel arithmetic and loop policies. It only
binds partition count/length and distinct symbols for the comparison arms.
The experimental reducer_variants.py and unrolling patch are not included.
All 28 contexts are measured locally; summaries do not import old short points
or require plain/unrolled predecessor output comparisons.

This v2 bundle supersedes the initially published archive and its old source
pin. Existing per-machine runtime, target and plotting adaptations remain
listed in REPRODUCE-gfx1151.txt. Historical gfx1100 results are reference only.
