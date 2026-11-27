import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src")]

from sim_ledger.cli import main  # noqa: E402


class CliTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def run_cli(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main([*args, "--dir", str(self.root)])
        return code, out.getvalue(), err.getvalue()

    def test_init_then_duplicate_init_fails(self):
        self.assertEqual(self.run_cli("init")[0], 0)
        self.assertTrue((self.root / "ledger.json").exists())
        code, _, err = self.run_cli("init")
        self.assertEqual(code, 2)
        self.assertIn("already exists", err)

    def test_note_is_silent(self):
        self.run_cli("init")
        code, out, _ = self.run_cli("note", "cron timed out at 300s")
        self.assertEqual((code, out), (0, ""))

    def test_promote_propose_record_flow(self):
        self.run_cli("init")
        self.run_cli("note", "cron timed out at 300s")
        code, out, _ = self.run_cli("promote", "1", "--new", "cron timeout on qmd refresh")
        self.assertEqual(code, 0)
        self.assertIn("P1", out)

        code, out, _ = self.run_cli(
            "propose", "--problem", "P1", "--target-kind", "skill",
            "--target", "devops/qmd", "--what", "add a timeout guard",
            "--predict", "qmd refresh completes under 300s",
            "--domain", "model=deepseek-v4.1-flash",
        )
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "A1")

        code, out, _ = self.run_cli("record", "A1", "--fixed", "qmd refresh completes under 300s", "--accepted")
        self.assertEqual(code, 0)
        self.assertIn("fixed", out)

        _, shown, _ = self.run_cli("show")
        self.assertIn("P1", shown)
        self.assertIn("add a timeout guard", shown)

    def test_propose_requires_prediction(self):
        self.run_cli("init")
        self.run_cli("note", "x")
        self.run_cli("promote", "1", "--new", "root cause")
        code, _, _ = self.run_cli(
            "propose", "--problem", "P1", "--target-kind", "skill", "--target", "t", "--what", "w",
        )
        self.assertEqual(code, 2)

    def test_audit_flags_unrecorded_and_exits_one(self):
        self.run_cli("init")
        self.run_cli("note", "x")
        self.run_cli("promote", "1", "--new", "root cause")
        self.run_cli(
            "propose", "--problem", "P1", "--target-kind", "rule", "--target", "a", "--what", "b",
            "--predict", "c",
        )
        code, out, _ = self.run_cli("audit", "--stale-days", "0")
        self.assertEqual(code, 1)
        self.assertIn("stale", out)

    def test_audit_clean_exits_zero(self):
        self.run_cli("init")
        code, out, _ = self.run_cli("audit")
        self.assertEqual(code, 0)
        self.assertIn("ok", out)

    def test_reaudit_reports_other_model(self):
        self.run_cli("init")
        self.run_cli("note", "x")
        self.run_cli("promote", "1", "--new", "root cause")
        self.run_cli(
            "propose", "--problem", "P1", "--target-kind", "skill", "--target", "t", "--what", "w",
            "--predict", "p", "--domain", "model=old-model",
        )
        code, out, _ = self.run_cli("reaudit", "--model", "new-model")
        self.assertEqual(code, 0)
        self.assertIn("old-model", out)

    def test_export_json_is_parseable(self):
        self.run_cli("init")
        self.run_cli("note", "x")
        self.run_cli("promote", "1", "--new", "root cause")
        _, out, _ = self.run_cli("export", "--format", "json")
        self.assertEqual(json.loads(out)["problems"][0]["id"], "P1")

    def test_unknown_problem_exits_two(self):
        self.run_cli("init")
        code, _, err = self.run_cli(
            "propose", "--problem", "P9", "--target-kind", "skill", "--target", "t", "--what", "w",
            "--predict", "p",
        )
        self.assertEqual(code, 2)
        self.assertIn("unknown problem", err)


if __name__ == "__main__":
    unittest.main()
