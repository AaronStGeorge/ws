# Beads in this workspace

GitHub tickets track high-level human work. Beads track agent execution
and dependencies in the `br` store under `.beads/` in the main checkout.
Their relationship need not be one-to-one. See
[issue tracking](agents/issue-tracker.md) for the workflow and publishing
rules.

The [br skill](../.agents/skills/br/SKILL.md) is the manual for the tool
itself. This document is how this workspace uses it: what a bead must
carry, how a spec and its implementation beads relate, and what belongs in
bead text. `/to-spec` and `/to-tickets` write beads by these conventions;
workspace threads and Imps read them.

## Local storage and Git sync

The main checkout ignores `.beads/`. A store can be an ordinary local
directory, or it can use the configured sync layout: a nested git worktree
of the orphan branch `beads-sync`. Workspace sync policy is to track only
`issues.jsonl`, `config.yaml`, `metadata.json` and br's own `.gitignore`.
Keep the SQLite database, `.br_history/`, `.br_recovery/` and `artifacts/`
out of Git. This is a publishing convention, not an exclusion enforced by
`br` or guaranteed by an existing `.gitignore`.

`br` exports `issues.jsonl` after every write and imports a newer one before
the next command (`sync.auto_flush` and `sync.auto_import`, both on). This
does not attach a Git worktree or publish anything.

Before running Git sync commands, verify that
`git -C .beads rev-parse --show-toplevel` is the absolute `.beads` path.
If it resolves to the parent workspace, `.beads` is only a local store and
Git commands there would act on the parent checkout. Stop without running
the sync commands. For an attached sync worktree:

```bash
beads_root="$(cd .beads && pwd -P)"
if [ "$(git -C "$beads_root" rev-parse --show-toplevel)" = "$beads_root" ]; then
  git -C "$beads_root" pull --rebase &&
    git -C "$beads_root" add -- issues.jsonl config.yaml metadata.json .gitignore &&
    git -C "$beads_root" commit --only -m "Update beads" -- issues.jsonl config.yaml metadata.json .gitignore &&
    git -C "$beads_root" push
else
  printf '%s\n' '.beads is a local store; no Git sync performed.' >&2
fi
```

A clone without a store attaches one with
`git fetch origin beads-sync && git worktree add .beads beads-sync`. If
`br` does not pick up a pulled `issues.jsonl`, `br sync --import-only`
forces it; when both machines changed the same bead between syncs,
`br sync --merge` resolves it as the br skill describes.

Resolve the actor as the br skill says, `ACTOR="${BR_ACTOR:-assistant}"`,
and pass `--actor "$ACTOR"` on every write.

## The sourceset label

A bead names the sources its work needs with the label `sourceset:<name>`,
where `<name>` is a sourceset
([lib/python/sourceset/README.md](../lib/python/sourceset/README.md)). The
workspace thread launcher reads
that label to fill the workspace thread's worktree, so any bead a workspace
thread might be launched from must carry one; see
[the workspace_thread README](../lib/python/workspace_thread/README.md) for
what the launcher does with it. A bead need not become a workspace thread:
workspace threads give agents an isolated workspace, they are not the only
way work gets done.

## Epic beads carry specs

A spec is the description of an epic bead: the statement of a task to be
accomplished, detailed enough that someone outside the conversation can
build it. It is to a task what a component's Spec in the
[component lens](component-lens.md) is to a component, the commitment others
build against without opening the interior, at the scale of a change rather
than a boundary. A spec is not documentation. Docs build a compressed mental model
of the system for readers, through the lens, and may be written before the spec,
during it, or as one of its tasks. The two serve different readers and
neither stands in for the other.

Implementation beads are children of the epic (`--parent <epic>`).
Each child blocks the epic (`br dep add <epic> <child>`), and beads block
each other where one genuinely gates another. `br ready` is therefore the
frontier: it lists beads whose blockers are closed, and lists the epic only
once every child has closed. The orchestrator owns the epic and closes it;
nothing that works a child bead closes or edits the epic.

## Retain knowledge and reclaim disk space

Before removing task outputs, record what future work can reuse in the bead:
findings, decisions and failed approaches with their reasons, reproduction
commands and exact revisions or tool versions, and compact validation or
benchmark evidence. Include the conditions needed to interpret the results.
Prefer a reproduction recipe and summary over retaining rebuildable binaries
or large raw logs.

Keep files that are likely to support follow-on work or are hard to recreate.
Move those artifacts outside disposable worktrees before cleanup and record
their stable location, purpose, and relevant revisions in the bead. The main
workspace's `.beads/artifacts/<bead-id>/` can hold necessary local files, but
these files are machine-local. `br` does not embed them in the bead or
export them into JSONL, and workspace sync policy excludes them from Git.
They need deliberate separate storage or transfer. When another
machine needs them, use an authorized shared artifact store and reference
it from the bead.

Once useful evidence and necessary artifacts are retained, remove task-owned
disposable build directories, caches, temporary logs, and intermediate files.
Preserve shared models and caches, unrelated work, and unresolved changes.
If an artifact's value or ownership is unclear, retain it and report why
cleanup is incomplete.

## Paths and code in bead text

Paths that identify a thing are welcome: a kernel file, a sourceset, a
script. Paths that identify a moment are not: worktrees, build directories,
temporary evidence directories. Those are what rotted in earlier beads and
had to be annotated as historical provenance afterwards. Stable references
to retained artifacts follow the retention rules above. Code is often the
clearest way to say something; use snippets wherever they communicate best.
