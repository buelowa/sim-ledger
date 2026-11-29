import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src")]

from sim_ledger import health  # noqa: E402
from sim_ledger.inbox import append_note, mark_dismissed, mark_promoted  # noqa: E402
from sim_ledger.ledger import Ledger  # noqa: E402


def stamp(days_ago: float = 0) -> str:
    moment = datetime.now(timezone.utc) - timedelta(days=days_ago)
    return moment.replace(microsecond=0).isoformat().replace("+00:00", "Z")


class HealthTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.ledger = Ledger.new(self.root)
        self.problem, _ = self.ledger.add_problem("a root cause")

    def tearDown(self):
        self._tmp.cleanup()

    def attempt(self, recorded=True, fixed=1, missed=0, kind="skill", days_ago=1):
        attempt = self.ledger.add_attempt(
            self.problem, target_kind=kind, target="x", what="y",
            predicted=[f"p{i}" for i in range(fixed + missed)],
        )
        attempt["proposed_at"] = stamp(days_ago)
        if recorded:
            attempt["observed_at"] = stamp(days_ago - 0.5)
            attempt["observed"] = {
                "fixed": [f"p{i}" for i in range(fixed)],
                "missed": [f"p{fixed + i}" for i in range(missed)],
                "regressed": [],
            }
        return attempt

    def test_no_data(self):
        self.assertEqual(health.verdict(health.build(self.ledger))[0], "no-data")

    def test_unused_when_most_attempts_have_no_outcome(self):
        self.attempt(recorded=False)
        self.attempt(recorded=False)
        self.attempt(recorded=True)
        self.assertEqual(health.verdict(health.build(self.ledger))[0], "unused")

    def test_working_when_outcomes_come_back(self):
        for _ in range(3):
            self.attempt(fixed=1, missed=1)
        state, sentence = health.verdict(health.build(self.ledger))
        self.assertEqual(state, "working")
        self.assertIn("recorded attempts", sentence)

    def test_uninformative_when_every_prediction_comes_true(self):
        for _ in range(9):
            self.attempt(fixed=2, missed=0)
        self.assertEqual(health.verdict(health.build(self.ledger))[0], "uninformative")

    def test_noisy_intake_is_flagged(self):
        for _ in range(12):
            append_note(self.root, "noise")
        mark_dismissed(self.root, list(range(1, 12)), reason="noise")
        mark_promoted(self.root, [12], "P1")
        self.attempt(fixed=1, missed=1)
        self.assertEqual(health.verdict(health.build(self.ledger))[0], "noisy")

    def test_not_converging(self):
        for _ in range(6):
            self.ledger.add_problem(f"problem {_}")[0]["opened_at"] = stamp(10)
        self.attempt(fixed=1, missed=1)
        self.assertEqual(health.verdict(health.build(self.ledger))[0], "not-converging")

    def test_window_excludes_old_attempts(self):
        self.attempt(recorded=True, days_ago=200)
        data = health.build(self.ledger, days=90)
        self.assertEqual(data["attempts"], 0)

    def test_render_lists_counts(self):
        self.attempt(fixed=1, missed=1)
        text = health.render(health.build(self.ledger))
        self.assertIn("ledger health", text)
        self.assertIn("fix kinds: skill=1", text)


if __name__ == "__main__":
    unittest.main()
