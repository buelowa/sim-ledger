import sys
import tempfile
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src")]

from sim_ledger.ledger import Ledger, LedgerError  # noqa: E402
from sim_ledger.record import record_outcome, resolve_prediction  # noqa: E402


class RecordTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.ledger = Ledger.new(self.root)
        self.problem, _ = self.ledger.add_problem("compaction drops tool pairs")
        self.attempt = self.ledger.add_attempt(
            self.problem,
            target_kind="skill",
            target="devops/context-tax-audit",
            what="state the pairing check",
            predicted=["tool pairs survive a 200K session", "no orphan tool results"],
            files=["skills/devops/context-tax-audit/SKILL.md"],
        )

    def tearDown(self):
        self._tmp.cleanup()

    def test_propose_requires_a_prediction(self):
        with self.assertRaises(LedgerError):
            self.ledger.add_attempt(self.problem, target_kind="skill", target="x", what="y", predicted=[])

    def test_invalid_target_kind_rejected(self):
        with self.assertRaises(LedgerError):
            self.ledger.add_attempt(self.problem, target_kind="essay", target="x", what="y", predicted=["z"])

    def test_proposed_at_is_stamped_and_predictions_immutable(self):
        stamp = self.attempt["proposed_at"]
        predictions = list(self.attempt["predicted"])
        record_outcome(self.problem, self.attempt, fixed=["tool pairs survive a 200K session"], accepted=True)
        self.assertEqual(self.attempt["proposed_at"], stamp)
        self.assertEqual(self.attempt["predicted"], predictions)
        self.assertIsNotNone(self.attempt["observed_at"])

    def test_record_twice_rejected(self):
        record_outcome(self.problem, self.attempt, fixed=["no orphan tool results"], accepted=False)
        with self.assertRaises(LedgerError):
            record_outcome(self.problem, self.attempt, fixed=["no orphan tool results"])

    def test_unknown_outcome_label_rejected(self):
        with self.assertRaises(LedgerError):
            record_outcome(self.problem, self.attempt, fixed=["something never predicted"])

    def test_ambiguous_prefix_rejected(self):
        with self.assertRaises(LedgerError):
            resolve_prediction("t", ["tool pairs survive", "tool pairs vanish"])

    def test_unique_prefix_accepted(self):
        self.assertEqual(
            resolve_prediction("no orphan", ["tool pairs survive", "no orphan tool results"]),
            "no orphan tool results",
        )

    def test_prediction_cannot_be_both_fixed_and_missed(self):
        with self.assertRaises(LedgerError):
            record_outcome(
                self.problem,
                self.attempt,
                fixed=["no orphan tool results"],
                missed=["no orphan tool results"],
            )

    def test_all_fixed_with_acceptance_closes_the_problem(self):
        record_outcome(
            self.problem,
            self.attempt,
            fixed=["tool pairs survive a 200K session", "no orphan tool results"],
            accepted=True,
        )
        self.assertEqual(self.problem["status"], "fixed")

    def test_partial_fix_leaves_problem_open(self):
        record_outcome(self.problem, self.attempt, fixed=["no orphan tool results"], accepted=True)
        self.assertEqual(self.problem["status"], "open")

    def test_empty_record_rejected(self):
        with self.assertRaises(LedgerError):
            record_outcome(self.problem, self.attempt)


if __name__ == "__main__":
    unittest.main()
