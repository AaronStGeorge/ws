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
git -C sources/llama.cpp switch --detach 07cba95a5f376106b49cf4b634d08ba1bcc496ee
git -C sources/hrx-system fetch git@github.com:ROCm/hrx-system.git 82214dfb029975205d1c3a59164b678e2e21fc41
git -C sources/hrx-system switch --detach 82214dfb029975205d1c3a59164b678e2e21fc41
```

The llama.cpp branch also contains the newer integrated unrolling commit
`2e340b8f1599a5c99e79f269236075aac7d6671c`. The archived harness intentionally
uses its parent `07cba95a5f376106b49cf4b634d08ba1bcc496ee`: reducer_variants.py
adds unroll8 itself. Using the newer commit without adapting the specializer
would apply unrolling twice. F32 accumulation is unchanged in both revisions.

The archive's coordinator-transfer wording is superseded by this published
bundle and the retrieval instructions in the bead. Original absolute paths
inside reference results are historical provenance, not paths to reuse.
