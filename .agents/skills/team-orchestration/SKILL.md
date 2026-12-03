---
name: team-orchestration
description: Coordinate a requested Codex agent team using workspace workers, predefined local specialists, Beads claims, and native thread messaging.
---

# Agent teams

Use this workflow for an explicitly requested team or a delegated assignment
within that team. Role definitions live once in `.codex/agents/*.toml`:
`orchestrator`, `worker`, `architect`, `reviewer`, and `ponytail`. Read the
assigned file's `developer_instructions` as task guidance. Follow applicable
`AGENTS.md` and style guides; a role does not change permissions.

The orchestrator launches implementation workers primarily in workspace
threads. Both orchestrator and workers may launch predefined specialists
in their own checkout for bounded work within the authorized assignment.
Specialists return to their caller without creating more agents. Start with
one worker and specialists as needed; use more independent workers when the
user's task benefits from them. Do not require every role on every task.

## Ownership and claims

Use the [br skill](../br/SKILL.md) and [workspace bead conventions](../../../docs/beads.md).
The orchestrator owns the epic and dispatches ready child tasks. A worker
owns its assigned implementation bead until the orchestrator accepts it.
A brief specialist consultation shares that task context without claiming
the worker's bead. Create a specialist bead only for an independently
tracked deliverable, dependency, or resumable task.

At startup, check `br where --json` from the workspace root. Every participant
must use the main workspace's `.beads` store; do not initialize a store in a
worker checkout. Run tracker commands from that root or explicitly select
the verified shared store when working inside a source repository.

Use `<role>:<Codex-thread-id>` as the actor for each participant. Derive the
thread ID from `CODEX_THREAD_ID` and compare it with the caller's launch
record; do not reuse an inherited actor belonging to the parent. Pass the
actor explicitly on every tracker write. `BR_ACTOR` is a shell convention,
not a role loader, and shell exports need not survive later tool calls.

Before implementation edits, the worker runs:

```sh
actor="worker:${CODEX_THREAD_ID:?}"
br update "$BEAD_ID" --claim --actor "$actor" --json
```

Continue only after success. If another actor owns the task or a dependency
blocks it, report that result and stop the assignment; do not force a claim.
Claims coordinate agents sharing this database. They are not file locks or
leases. A successful same-actor retry is allowed.

## Launch and communication

Commit needed workspace instructions before launch. Follow the
[workspace-thread skill](../workspace-thread/SKILL.md) for the MCP call and
the required startup handshake, then use native thread tools to begin work.
Supply the worker role path, assigned bead, parent ID, scope, and expected
handoff. `bead_id` requires a sourceset label. For work on the workspace
itself with no source repositories, use a named launch and give the bead
ID in its prompt. Prefix worker thread titles with `[W]` as described in
the [issue tracker guide](../../../docs/agents/issue-tracker.md).

Each worker receives its own named workspace branch from the main checkout's
HEAD. Source repositories follow the sourceset's refs. For a dependent task
needing unpushed source commits, provide a sourceset that can reach those
commits, such as a local repository and ref via `sourcesets_dir`.

Launch local specialists with native `create_thread` from the caller's
thread. It inherits the caller's checkout. The exposed tool has no role
selector: explicitly tell the new thread to read its `.codex/agents/<role>.toml`
file, confirm its cwd, and follow the assigned question and editing limits.
Include the caller ID and relevant bead, repository, and revision. Native
startup and follow-up prompts are limited to 1,000 UTF-8 bytes; point to a
bead or a local brief when more detail is needed. Do not create a fresh
workspace for a specialist expected to inspect the caller's uncommitted work.

Use native `send_message_to_thread`, `read_thread`, and `wait_threads`.
Bead IDs and Codex thread IDs are different. Retain returned wait cursors
to observe subsequent turns. A send acknowledgment is not task completion.
Report claim results, blockers, decisions affecting others, and completed
handoffs. Identify the bead and exact revision when asking for or reporting
a review. Avoid acknowledgments that trigger an endless reply exchange.

The orchestrator keeps a small local run note under the main checkout's
ignored `.workspace-threads/` directory: role, actor, thread ID, parent ID,
bead, checkout, and current state. Workers report specialist IDs to their
orchestrator. Keep transient paths in this note or messages, and durable
decisions and revision-based evidence in the bead. This is a run record,
not a scheduling or recovery service.

## Specialist edits and review

Specialists advise by default. To transfer an edit, the caller pauses its
own writes, records the current revision and dirty state, and assigns a
bounded change. The specialist returns its diff and validation, then stops
writing. The caller inspects the result and resumes ownership. The worker
retains its implementation claim throughout this handoff.

Use committed revisions for final review when possible. For uncommitted
review, agree on a stable diff and pause writes until the result returns.
Changes after review must be identified and reviewed as needed; an earlier
review does not cover later edits.

## Integration, completion, and recovery

Workers hand back repository names, base/result commits, validation,
unresolved findings, remaining dirty state, and specialist thread IDs and
completion status. The orchestrator
accepts the evidence, integrates locally, resolves conflicts, and validates
the combined result. Source clones may require fetching commits directly
from their local paths before integration. Close accepted worker beads,
then the epic when every required child is complete. Do not push code or
the Beads branch automatically. Only the orchestrator coordinates Git
operations on the shared `.beads` worktree.

Before cleanup, follow the [Beads retention rules](../../../docs/beads.md#retain-knowledge-and-reclaim-disk-space):
save reusable findings and concise evidence in the bead, preserve necessary
artifacts outside the worker checkout, and remove disposable task outputs.
Include retained artifact references and remaining cleanup in the handoff.

After a worker's changes are fully integrated and validated, the orchestrator
cleans up that worker as part of completion:

1. Collect the worker and specialist results and confirm their turns and
   commands have finished. Archiving is not a substitute for stopping work.
2. Archive the worker and its completed specialists with native
   `set_thread_archived`. Check the run roster for specialists not covered
   by descendant archival. Archive completed specialists launched directly
   by the orchestrator too; leave the user's orchestrator conversation open.
3. Check integration and dirty state in every affected repository, including
   ignored clones under `sources/`. Preserve required artifacts and any
   unexplained changes. A clean workspace-root status alone is insufficient.
4. Remove the worker worktree with `git worktree remove`. Remove known
   disposable outputs when needed; unlink shared-asset symlinks without
   deleting their targets. Do not force removal past unexplained changes.
5. Delete the worker's local branch after verifying its work is in the
   intended integration branch. Prefer an ancestry check against that
   target and `git branch -d`. For cherry-picked or squashed integration,
   verify the complete changes are present before retiring the old history;
   never force-delete solely to bypass Git's unmerged-branch warning.

Apply cleanup to the recorded worker resources, not a sweep of unrelated
branches or worktrees. Keep the integration branch and shared Beads/model
stores. Record the integration revision and cleanup outcome in the run note.
If unresolved changes, active commands, or needed artifacts prevent cleanup,
retain those resources and report the reason. Removing a worktree alone
retains its branch, so branch deletion is an explicit completion step.
An existing workspace path is refused on relaunch; a retry after cleanup
creates a fresh branch.

If a worker stops unexpectedly, confirm the old thread and its commands
are inactive, inspect and preserve its changes, and then deliberately
release or transfer the claim. Use `--if-unchanged` with the latest
`updated_at` when changing ownership. Never reclaim merely because a
thread has been quiet. Resume or launch a replacement with an explicit
handoff and record the decision in the bead.
