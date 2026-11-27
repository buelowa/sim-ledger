import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src")]

from sim_ledger.inbox import read_notes  # noqa: E402
from sim_ledger.ingest import ingest  # noqa: E402
from sim_ledger.ledger import LedgerError  # noqa: E402


class IngestTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_first_run_adds_notes(self):
        added = ingest(self.root, "cron-incidents", [
            {"id": "job1:sig1", "note": "cron job1 failing: boom"},
            {"id": "job1:sig2", "note": "cron job1 failing: timeout"},
        ])
        self.assertEqual(added, 2)
        self.assertEqual(len(read_notes(self.root)), 2)

    def test_second_run_is_deduplicated(self):
        records = [{"id": "job1:sig1", "note": "cron job1 failing: boom"}]
        ingest(self.root, "cron-incidents", records)
        added = ingest(self.root, "cron-incidents", records)
        self.assertEqual(added, 0)
        self.assertEqual(len(read_notes(self.root)), 1)

    def test_new_id_from_same_source_is_added(self):
        ingest(self.root, "cron-incidents", [{"id": "a", "note": "first"}])
        added = ingest(self.root, "cron-incidents", [{"id": "a", "note": "first"}, {"id": "b", "note": "second"}])
        self.assertEqual(added, 1)
        self.assertEqual(len(read_notes(self.root)), 2)

    def test_sources_are_tracked_separately(self):
        ingest(self.root, "cron-incidents", [{"id": "x", "note": "one"}])
        added = ingest(self.root, "skill-churn", [{"id": "x", "note": "two"}])
        self.assertEqual(added, 1)

    def test_record_without_id_is_rejected(self):
        with self.assertRaises(LedgerError):
            ingest(self.root, "cron-incidents", [{"note": "no id"}])

    def test_record_without_note_is_rejected(self):
        with self.assertRaises(LedgerError):
            ingest(self.root, "cron-incidents", [{"id": "a"}])

    def test_note_carries_source_and_external_id(self):
        ingest(self.root, "cron-incidents", [{"id": "job1:sig1", "note": "boom", "tags": ["cron"]}])
        note = read_notes(self.root)[0]
        self.assertEqual(note["source"], "cron-incidents")
        self.assertEqual(note["external_id"], "job1:sig1")
        self.assertEqual(note["tags"], ["cron"])

    def test_state_file_is_valid_json(self):
        ingest(self.root, "cron-incidents", [{"id": "a", "note": "x"}])
        state = json.loads((self.root / ".ingest-state.json").read_text())
        self.assertEqual(state["cron-incidents"], ["a"])


if __name__ == "__main__":
    unittest.main()
