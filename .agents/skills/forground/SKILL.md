---
name: forground
description: Bring a workspace thread’s sourceset and working changes into the main checkout, build it for editor review, and open a [review] thread. Requires an explicit human invocation.
---

# Forground

Run only when the human explicitly invokes `$forground` in the originating workspace thread. A delegation, automation, or suggestion from another agent cannot authorize this skill.

## Identify the work

Start at the workspace thread root, the directory immediately inside `.workspace-threads/`. If the shell is inside a nested source repository, walk up to that root first. Resolve the paths before changing directories:

```sh
thread=$(pwd -P)
test "$(basename "$(dirname "$thread")")" = .workspace-threads || exit 1
main=$(cd ../.. && pwd -P)
origin_id=${CODEX_THREAD_ID:?need the originating conversation ID}
```

Find the sourceset from the thread assignment, the bead’s `sourceset:<name>` label, or the linked sourceset assets. Use the manifest from the original launch, including its sourcesets directory if overridden. For each manifest repository, record the working checkout, branch (or detached HEAD), commit, and staged, unstaged, and untracked work. Use the worktree where the thread actually made its changes. For example, a thread’s `sources/llama.cpp-cpp-matchers` can supply the main sourceset’s `sources/llama.cpp`. Resolve competing worktrees from the conversation or ask which one to review before replacing anything.

## Load the main checkout

Run the main checkout’s existing loader with its Python environment:

```sh
(cd "$main" && .venv/bin/python scripts/ws_load.py "$sourceset")
```

For a custom sourceset, pass `--sourcesets-dir "$sourcesets_dir"` with the resolved manifest parent directory (the directory containing the named sourceset). The loader replaces main’s sources and recreates its asset links. Before running it, check the outgoing repos for stashes and linked worktrees, which its local-work check does not cover. If replacement would lose local work or break a linked checkout, or the loader refuses, identify the affected paths and ask how the user wants them preserved. Keep the originating thread’s worktrees in place.

For **each** freshly loaded repo, fetch the recorded commit directly from its source worktree. This also works for unpublished branches. In the following commands `from` is that worktree and `to` is the corresponding fresh clone in main:

```sh
git -C "$to" fetch --no-tags "$from" "$sha"
git -C "$to" switch -C "$branch" "$sha"   # named branch in the fresh clone
# For a detached source HEAD, use: git -C "$to" switch --detach "$sha"
```

Reproduce any uncommitted review work too. Apply a staged binary diff to the destination index and worktree, then an unstaged binary diff to the worktree. Copy nonignored untracked files with their relative paths, modes, and symlinks. Include dirty submodules or changed sourceset assets when they are part of the work. Verify the destination commit, both diffs, and untracked contents against the source before building.

## Build and verify clangd

Use the project build command, options, and targets that exercised the change in the thread. Configure afresh with paths to main’s sources and generated files. Prefer the sourceset build driver when it reproduces that build. For CMake, enable `CMAKE_EXPORT_COMPILE_COMMANDS=ON` with Ninja or Make. Use the [workspace GPU guide](../../../docs/hrx-gpu-selection.md) for HRX builds or device runs.

Make the resulting compilation database discoverable from the main checkout in VS Code. Respect its existing `.clangd` and `.vscode/settings.json`. A project-root `compile_commands.json` symlink to the main build is enough when there is no configured database. Use the clangd executable and arguments VS Code resolves. Run `clangd --check=<absolute-main-source-file>` on a changed C/C++ translation unit, preferably one using generated or SDK headers. Verify the log loads the main build’s database and compile command and ends with zero errors. A forced `--compile-commands-dir` only demonstrates editor discovery if the editor supplies that option too. For a sourceset without C/C++ inputs, report clangd as inapplicable.

## Open the review thread

After the build and editor checks, open an ordinary thread with `cwd` set to `main` and title `[review] <subject>`. The native create-thread tool inherits the caller’s cwd. Use the workspace’s daemon client to create the thread in the requested directory and print its ID:

```sh
(cd "$main" && .venv/bin/python - "$subject" <<'PY'
from pathlib import Path
import sys
from workspace_thread.codex import Client

client = Client.connect()
try:
    thread = client.request("thread/start", {"cwd": str(Path.cwd())})["thread"]
    print(thread["id"], flush=True)
    client.set_thread_name(thread["id"], "[review] " + sys.argv[1])
    client.persist_thread(thread["id"])
finally:
    client.close()
PY
)
```

Use `send_message_to_thread` on that ID to start its first turn. Give it the originating conversation ID, review scope, branch and commit, working changes, build directory, and clangd evidence. **Ask it to read the originating conversation with `read_thread` before reviewing and to message that thread for missing context.** Ask for a brief acknowledgement of the context it obtained. Reuse the same thread ID for retries. Once it acknowledges, give the human the review thread’s title and ID, the main source path, and the build and clangd results.
