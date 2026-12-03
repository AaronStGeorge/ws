# Agent team smoke test

For `ws-fr6.3`, the worker started on a named branch in a separate worktree at
`e4f6b399b1265674e061f124842b946dfa781b27`, matching the main checkout's HEAD
at startup. From the worker checkout, `br where --json` resolved to the main
workspace's `.beads` store. The worker used its own `worker:<thread-id>` actor
to claim the bead as `in_progress` and reported the claim, branch, and base
to the orchestrator via native thread messaging.

The worker created an untracked marker with a unique token, paused writes, and
launched a reviewer with native `create_thread`. The reviewer independently
confirmed the checkout path, branch, HEAD, and matching marker token. It also
verified that the marker was absent from the main checkout during review. The
reviewer returned its observations and review of the frozen draft via native
thread messaging.

The worker then paused writes and gave a ponytail specialist ownership of this
document. The specialist simplified the draft and sent its diff and validation
through native thread messaging. The worker compared the drafts and verified
that the edit was confined to this document.
