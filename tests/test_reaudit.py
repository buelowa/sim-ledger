import sys
import tempfile
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src")]

from sim_ledger.ledger import Ledger  # noqa: E402
from sim_ledger.reaudit import diff, render_markdown  # noqa: E402


class ReauditTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.ledger = Ledger.new(self.root)
        self.problem, _ = self.ledger.add_problem("compaction drops tool pairs")
        self.old = self.ledger.add_attempt(
            self.problem, target_kind="skill", target="a", what="old fix", predicted=["p1"],
            domain={"model": "deepseek-v4.1-flash", "harness": "0.23.3"},
        )
        self.new = self.ledger.add_attempt(
            self.problem, target_kind="hook", target="b", what="new fix", predicted=["p2"],
            domain={"model": "claude-opus-5", "harness": "0.23.3"},
        )

    def tearDown(self):
        self._tmp.cleanup()

    def test_only_other_model_edits_are_listed(self):
        rows = diff(self.ledger, model="claude-opus-5")
        self.assertEqual([row["attempt"]["id"] for row in rows], [self.old["id"]])
        self.assertEqual(rows[0]["mismatches"], [("model", "deepseek-v4.1-flash", "claude-opus-5")])

    def test_matching_attempt_is_excluded(self):
        rows = diff(self.ledger, model="deepseek-v4.1-flash")
        self.assertEqual([row["attempt"]["id"] for row in rows], [self.new["id"]])

    def test_dormant_problems_are_skipped(self):
        self.problem["status"] = "dormant"
        self.assertEqual(diff(self.ledger, model="something-else"), [])

    def test_attempt_without_domain_is_not_claimed(self):
        self.ledger.add_attempt(self.problem, target_kind="rule", target="c", what="no domain", predicted=["p3"])
        self.assertEqual(len(diff(self.ledger, model="claude-opus-5")), 1)

    def test_markdown_names_the_mismatch(self):
        text = render_markdown(diff(self.ledger, model="claude-opus-5"), model="claude-opus-5")
        self.assertIn("deepseek-v4.1-flash → now claude-opus-5", text)
        self.assertIn("old fix", text)

    def test_empty_report_is_explicit(self):
        text = render_markdown([], model="deepseek-v4.1-flash")
        self.assertIn("No harness edits", text)

    def test_no_criteria_raises(self):
        with self.assertRaises(Exception):
            diff(self.ledger)


if __name__ == "__main__":
    unittest.main()
