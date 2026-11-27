import sys
import tempfile
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src")]

from sim_ledger.ledger import Ledger  # noqa: E402
from sim_ledger.report import build, is_empty, render  # noqa: E402


class ReportTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.ledger = Ledger.new(self.root)

    def tearDown(self):
        self._tmp.cleanup()

    def test_empty_ledger_is_empty(self):
        data = build(self.ledger)
        self.assertTrue(is_empty(data))

    def test_open_problem_appears_with_age(self):
        problem, _ = self.ledger.add_problem("compaction drops tool pairs")
        self.ledger.add_attempt(problem, target_kind="skill", target="x", what="fix", predicted=["p"])
        data = build(self.ledger)
        self.assertFalse(is_empty(data))
        self.assertEqual(data["open_problems"][0]["id"], "P1")
        self.assertEqual(data["open_problems"][0]["attempts"], 1)
        self.assertIn("P1", render(data))

    def test_fixed_problem_is_not_reported(self):
        problem, _ = self.ledger.add_problem("done")
        problem["status"] = "fixed"
        self.assertTrue(is_empty(build(self.ledger)))

    def test_render_names_the_three_sections(self):
        problem, _ = self.ledger.add_problem("compaction drops tool pairs")
        self.ledger.add_attempt(problem, target_kind="skill", target="x", what="fix", predicted=["p"])
        text = render(build(self.ledger))
        self.assertIn("1 open problem(s)", text)
        self.assertIn("compaction drops tool pairs", text)

    def test_counts_attempts_and_recorded(self):
        problem, _ = self.ledger.add_problem("x")
        attempt = self.ledger.add_attempt(problem, target_kind="rule", target="a", what="b", predicted=["c"])
        attempt["observed_at"] = "2026-11-27T00:00:00Z"
        data = build(self.ledger)
        self.assertEqual(data["open_problems"][0]["recorded"], 1)


if __name__ == "__main__":
    unittest.main()
