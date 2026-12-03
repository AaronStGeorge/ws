# br Troubleshooting

## The Doctor Command

```bash
br doctor                            # Run full diagnostics
```

Checks:
- Database integrity
- Schema version
- JSONL sync status
- Configuration validity
- Path permissions

---

## Common Errors and Fixes

### "Database locked"

```bash
# Check for other br processes
pgrep -f "br "

# Force close and retry
br sync --status  # Safe read-only check
```

### "Issue not found"

```bash
# Check if issue exists
br list --json | jq '.issues[] | select(.id == "<id>")'

# Check for similar IDs
br search "keyword" --json
```

### "Prefix mismatch"

```bash
# Check your prefix
br config get id.prefix

# Import with validation skip (careful!)
br sync --import-only --skip-prefix-validation
```

### Missing or Detached `.beads/`

The main checkout ignores `.beads/`, which may be a local directory or an
attached `beads-sync` worktree. br has no `sync.branch` setting; the branch
is plain Git. Follow [local storage and Git sync](../../../../docs/beads.md#local-storage-and-git-sync)
to distinguish these layouts before running Git sync commands or attaching
a missing store.

For a previously attached sync worktree, if `git -C .beads status` fails
with a worktree error after the checkout was moved, run
`git worktree repair .beads` from the main checkout.

### Sync Issues After Git Merge

First verify `.beads/` is an attached Git root using the
[guarded sync procedure](../../../../docs/beads.md#local-storage-and-git-sync).

```bash
# 1. Check for JSONL merge conflicts
git -C .beads status --short

# 2. If conflicts, resolve manually then:
br sync --import-only

# 3. If database seems stale:
br doctor
```

---

## Debugging

```bash
# Verbose output
br -v list

# Debug output
br -vv list

# Full trace logs
RUST_LOG=debug br list
```

---

## Quick Health Check

```bash
br doctor                    # Full diagnostics
br dep cycles                # Must be empty
br config list               # Check settings
which br                     # Verify br is installed
br version                   # Check version
```
