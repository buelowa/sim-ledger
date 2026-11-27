import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src")]

from sim_ledger.audit import late_predictions, stale_attempts  # noqa: E402
from sim_ledger.ledger import Ledger  # noqa: E402


def _stamp(delta_days: float) -> str:
    moment = datetime.now(timezone.utc) + timedelta(days=delta_days)
    return moment.replace(microsecond=0).isoformat().replace("+00:00", "Z")


class AuditTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.ledger = Ledger.new(self.root)
        self.problem, _ = self.ledger.add_problem("stale problem")
        self.attempt = self.ledger.add_attempt(
            self.problem, target_kind="rule", target=".hermes.md", what="add a rule", predicted=["x stops happening"]
        )

    def tearDown(self):
        self._tmp.cleanup()

    def test_fresh_attempt_is_not_stale(self):
        self.assertEqual(stale_attempts(self.ledger, days=14), [])

    def test_old_unrecorded_attempt_is_stale(self):
        self.attempt["proposed_at"] = _stamp(-20)
        rows = stale_attempts(self.ledger, days=14)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["attempt"], self.attempt["id"])

    def test_recorded_attempt_is_never_stale(self):
        self.attempt["proposed_at"] = _stamp(-20)
        self.attempt["observed_at"] = _stamp(-1)
        self.assertEqual(stale_attempts(self.ledger, days=14), [])

    def test_prediction_written_after_the_commit_is_flagged(self):
        repo = Path(self._tmp.name) / "repo"
        repo.mkdir()
        (repo / "file.md").write_text("one\n")
        self._git(repo, "init")
        self._git(repo, "add", "file.md")
        self._git(repo, "commit", "-m", "edit")
        commit_epoch = int(self._git(repo, "log", "-1", "--format=%ct").strip())

        self.attempt["files"] = ["file.md"]
        self.attempt["proposed_at"] = datetime.fromtimestamp(
            commit_epoch + 3600, timezone.utc
        ).isoformat().replace("+00:00", "Z")
        rows = late_predictions(self.ledger, repo)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["attempt"], self.attempt["id"])

    def test_prediction_written_before_the_commit_is_clean(self):
        repo = Path(self._tmp.name) / "repo2"
        repo.mkdir()
        (repo / "file.md").write_text("one\n")
        self._git(repo, "init")
        self._git(repo, "add", "file.md")
        self._git(repo, "commit", "-m", "edit")
        commit_epoch = int(self._git(repo, "log", "-1", "--format=%ct").strip())

        self.attempt["files"] = ["file.md"]
        self.attempt["proposed_at"] = datetime.fromtimestamp(
            commit_epoch - 600, timezone.utc
        ).isoformat().replace("+00:00", "Z")
        self.assertEqual(late_predictions(self.ledger, repo), [])

    def test_attempt_without_files_is_skipped(self):
        self.assertEqual(late_predictions(self.ledger, self.root), [])

    @staticmethod
    def _git(repo: Path, *args: str) -> str:
        import subprocess

        proc = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True, text=True, check=True,
            env={
                "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
                "HOME": str(repo), "PATH": "/usr/bin:/bin",
            },
        )
        return proc.stdout


if __name__ == "__main__":
    unittest.main()
