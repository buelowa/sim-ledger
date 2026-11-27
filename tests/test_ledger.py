import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src")]

from sim_ledger.ledger import Ledger, LedgerError, SchemaError  # noqa: E402


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_save_is_atomic_and_roundtrips(self):
        ledger = Ledger.new(self.root)
        ledger.save()
        again = Ledger.load(self.root)
        self.assertEqual(again.data["schema_version"], 1)
        self.assertEqual(again.data["problems"], [])
        self.assertFalse((self.root / "ledger.json.tmp").exists())

    def test_unknown_keys_survive_a_roundtrip(self):
        ledger = Ledger.new(self.root)
        ledger.data["future_field"] = 1
        problem, _ = ledger.add_problem("x")
        problem["future_field"] = 2
        ledger.save()
        again = Ledger.load(self.root)
        self.assertEqual(again.data["future_field"], 1)
        self.assertEqual(again.data["problems"][0]["future_field"], 2)

    def test_ids_increment(self):
        ledger = Ledger.new(self.root)
        first, _ = ledger.add_problem("one")
        second, _ = ledger.add_problem("two")
        self.assertEqual((first["id"], second["id"]), ("P1", "P2"))

    def test_duplicate_root_cause_merges(self):
        ledger = Ledger.new(self.root)
        first, created = ledger.add_problem("Cron times out on qmd refresh")
        second, created_again = ledger.add_problem("cron   times out on qmd refresh.")
        self.assertTrue(created)
        self.assertFalse(created_again)
        self.assertIs(first, second)

    def test_schema_mismatch_raises(self):
        (self.root / "ledger.json").write_text(json.dumps({"schema_version": 99, "problems": []}))
        with self.assertRaises(SchemaError):
            Ledger.load(self.root)

    def test_missing_ledger_raises(self):
        with self.assertRaises(LedgerError):
            Ledger.load(self.root)

    def test_unknown_problem_raises(self):
        ledger = Ledger.new(self.root)
        with self.assertRaises(LedgerError):
            ledger.get_problem("P9")


if __name__ == "__main__":
    unittest.main()
