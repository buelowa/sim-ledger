import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src")]

from sim_ledger.gaps import git_edits, unrecorded_edits  # noqa: E402
from sim_ledger.ledger import Ledger  # noqa: E402


class GapsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.repo = self.root / "repo"
        (self.repo / "skills" / "a").mkdir(parents=True)
        self.git("init")
        self.ledger = Ledger.new(self.root / "ledger")
        self.problem, _ = self.ledger.add_problem("something")

    def tearDown(self):
        self._tmp.cleanup()

    def git(self, *args: str, date: str | None = None) -> str:
        env = {
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
            "HOME": str(self.repo), "PATH": "/usr/bin:/bin",
        }
        if date:
            env["GIT_AUTHOR_DATE"] = date
            env["GIT_COMMITTER_DATE"] = date
        proc = subprocess.run(
            ["git", "-C", str(self.repo), *args],
            capture_output=True, text=True, check=True, env=env,
        )
        return proc.stdout

    def commit(self, relpath: str, message: str, date: str | None = None) -> str:
        path = self.repo / relpath
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(message + "\n")
        self.git("add", "-A")
        self.git("commit", "-m", message, date=date)
        return self.git("rev-parse", "--short", "HEAD").strip()

    def test_all_commits_are_unrecorded_at_first(self):
        self.commit("skills/a/SKILL.md", "first")
        self.commit("skills/a/SKILL.md", "second")
        rows = unrecorded_edits(self.ledger, self.repo, pathspec="skills/")
        self.assertEqual(len(rows), 2)

    def test_covered_file_is_excluded(self):
        sha = self.commit("skills/a/SKILL.md", "first")
        self.ledger.add_attempt(
            self.problem, target_kind="skill", target="a", what="fix",
            predicted=["x"], files=["skills/a/SKILL.md"],
        )
        rows = unrecorded_edits(self.ledger, self.repo, pathspec="skills/")
        self.assertNotIn(sha, [row["commit"] for row in rows])

    def test_pathspec_filters_out_unrelated_files(self):
        self.commit("notes/readme.md", "unrelated")
        self.commit("skills/a/SKILL.md", "relevant")
        rows = unrecorded_edits(self.ledger, self.repo, pathspec="skills/")
        self.assertEqual([row["subject"] for row in rows], ["relevant"])

    def test_git_edits_parses_subject_and_files(self):
        self.commit("skills/a/SKILL.md", "tidy the skill")
        rows = git_edits(self.repo, pathspec="skills/")
        self.assertEqual(rows[0]["subject"], "tidy the skill")
        self.assertEqual(rows[0]["files"], ["skills/a/SKILL.md"])

    def test_since_window_excludes_old_commits(self):
        from datetime import datetime, timedelta, timezone

        old = (datetime.now(timezone.utc) - timedelta(days=40)).strftime("%Y-%m-%dT%H:%M:%S+0000")
        self.commit("skills/a/SKILL.md", "old", date=old)
        self.commit("skills/a/SKILL.md", "recent")
        subjects = [row["subject"] for row in git_edits(self.repo, since_days=14, pathspec="skills/")]
        self.assertEqual(subjects, ["recent"])


if __name__ == "__main__":
    unittest.main()
