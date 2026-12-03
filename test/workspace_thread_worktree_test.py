"""Check worker branch isolation and preservation using real, temporary Git repositories."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from workspace_thread import worktree


def git(path: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(path), *args], text=True, stderr=subprocess.DEVNULL
    ).strip()


class WorktreeTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name).resolve()
        git(self.workspace, "init", "-b", "experiment")
        git(self.workspace, "config", "user.email", "test@example.invalid")
        git(self.workspace, "config", "user.name", "Workspace branch test")
        (self.workspace / ".gitignore").write_text(".workspace-threads/\nmodels\n")
        (self.workspace / "tracked.txt").write_text("committed base\n")
        git(self.workspace, "add", ".gitignore", "tracked.txt")
        git(self.workspace, "commit", "-m", "base")
        self.base = git(self.workspace, "rev-parse", "HEAD")
        self.log = (self.workspace / ".git" / "test.log").open("w")
        self.addCleanup(self.log.close)

    def test_workers_start_at_committed_main_head_and_advance_independently(self) -> None:
        (self.workspace / "tracked.txt").write_text("uncommitted main edit\n")
        first = worktree.create(self.workspace, "First worker", "first-worker", self.log)
        self.assertRegex(git(first, "branch", "--show-current"), r"^users/astgeorg/workspace-first-worker-[0-9a-f]{8}$")
        self.assertEqual(git(first, "rev-parse", "HEAD"), self.base)
        self.assertEqual((first / "tracked.txt").read_text(), "committed base\n")
        (first / "tracked.txt").write_text("worker change\n")
        git(first, "commit", "-am", "worker change")
        self.assertNotEqual(git(first, "rev-parse", "HEAD"), self.base)

        second = worktree.create(self.workspace, "Second worker", "second-worker", self.log)
        self.assertRegex(git(second, "branch", "--show-current"), r"^users/astgeorg/workspace-second-worker-[0-9a-f]{8}$")
        self.assertEqual(git(second, "rev-parse", "HEAD"), self.base)
        self.assertEqual(git(self.workspace, "branch", "--show-current"), "experiment")
        self.assertEqual(git(self.workspace, "rev-parse", "HEAD"), self.base)
        self.assertEqual((self.workspace / "tracked.txt").read_text(), "uncommitted main edit\n")

    def test_relaunch_preserves_previous_branch_and_starts_fresh(self) -> None:
        worker = worktree.create(self.workspace, "Worker", "worker", self.log)
        branch = git(worker, "branch", "--show-current")
        (worker / "tracked.txt").write_text("work to preserve\n")
        git(worker, "commit", "-am", "work to preserve")
        result = git(worker, "rev-parse", "HEAD")
        git(self.workspace, "worktree", "remove", str(worker))

        retried = worktree.create(self.workspace, "Worker", "worker", self.log)
        self.assertNotEqual(git(retried, "branch", "--show-current"), branch)
        self.assertEqual(git(retried, "rev-parse", "HEAD"), self.base)
        self.assertEqual((retried / "tracked.txt").read_text(), "committed base\n")
        self.assertEqual(git(self.workspace, "rev-parse", branch), result)
        self.assertEqual(git(self.workspace, "rev-parse", "HEAD"), self.base)

    def test_existing_checkout_is_not_reused(self) -> None:
        worker = worktree.create(self.workspace, "Worker", "worker", self.log)
        (worker / "tracked.txt").write_text("unfinished work\n")
        with self.assertRaises(FileExistsError):
            worktree.create(self.workspace, "Worker", "worker", self.log)
        self.assertEqual((worker / "tracked.txt").read_text(), "unfinished work\n")


if __name__ == "__main__":
    unittest.main()
