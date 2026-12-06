# Issue tracking

## Beads: agent execution

Beads track implementation details, investigations, dependencies, and
agent coordination. Follow [workspace bead conventions](../beads.md) and
the [br skill](../../.agents/skills/br/SKILL.md).

Engineering skills, including /to-spec and /to-tickets, publish
specifications and implementation work as beads by default.

## GitHub tickets: human-facing work

GitHub tickets describe high-level problems, intended outcomes,
approaches, and results for humans.

For llama.cpp HRX backend or ggml-staging-automation work, use:

- Repository: ROCm/ggml-staging-automation
- Project: https://github.com/orgs/ROCm/projects/236

## Relationship between tickets and beads

Tickets and beads do not have a required one-to-one mapping. One ticket
can span several beads, and one bead can contribute to several tickets.
A bead does not need a corresponding GitHub ticket.

Link relevant tickets and beads when useful. Keep detailed execution
history in beads and summarize human-relevant progress in tickets.

## Publishing permission

Agents may read GitHub tickets to understand and coordinate work.

Create or modify GitHub tickets only when explicitly asked by the user.
This includes editing bodies, posting comments, changing project fields,
and closing or reopening tickets.

Authorization to implement work or manage beads does not authorize
publishing GitHub tickets or updates. Do not create a ticket for every
bead or automatically synchronize bead activity into GitHub.

An explicit request authorizes the changes needed to fulfill that
request. Do not ask again for each routine step within its scope.

## Ticket conventions

Use descriptive titles without bracketed tags. Do not add labels unless
requested.

Every ticket must include a Problem section describing what we are trying
to accomplish and why.

An Approach section is optional and can capture known or evolving details
about how the problem is being solved.

A Result section belongs only on completed tickets and records what was
actually delivered.

Use native parent/sub-issue relationships when a hierarchy is requested.
Set the requested project status and verify that new tickets appear in
the actual project view; issue-side membership alone is insufficient.

GitHub's project index can take several minutes to show a new card on the
board. If the project item already has the requested status, leave it in
place and recheck the board after the index has had time to catch up.

## Thread names

When an orchestrator creates a workspace thread, prefix its name with `[W]`,
then use the same convention as the orchestrator thread. For ticket-grounded
work, put the GitHub issue number in square brackets, followed by the ticket
title: `[W] [126] Ticket title`. Append ` - <focus>` when a thread addresses a
particular part or question:

```text
[W] [126] Evaluate inserting GPU repack kernels when layout demand changes - storage reuse
```

Include the ticket URL and relevant bead IDs in the thread's context.
Threads may also be grounded directly in beads without a GitHub ticket.

PRs as a request surface: no.
