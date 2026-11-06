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

## The store syncs on its own branch

`.beads/` is a nested git worktree of the orphan branch `beads-sync`. That
branch tracks `issues.jsonl`, `config.yaml`, `metadata.json` and br's own
`.gitignore`, nothing else. The main checkout ignores `.beads/` entirely, so
bead edits never appear in `main`'s history, and the SQLite database,
`.br_history/`, `.br_recovery/` and `artifacts/` stay on the machine that
made them.

`br` exports `issues.jsonl` after every write and imports a newer one before
the next command (`sync.auto_flush` and `sync.auto_import`, both on), so
moving beads between machines is a git round trip inside `.beads/`:

```bash
git -C .beads pull --rebase
git -C .beads add -A && git -C .beads commit -m "Update beads"
git -C .beads push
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

## Paths and code in bead text

Paths that identify a thing are welcome: a kernel file, a sourceset, a
script. Paths that identify a moment are not: worktrees, build directories,
evidence directories. Those are what rotted in earlier beads and had to be
annotated as historical provenance afterwards. Code is often the clearest
way to say something; use snippets wherever they communicate best.
