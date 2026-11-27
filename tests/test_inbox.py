import sys
import tempfile
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src")]

from sim_ledger.inbox import append_note, mark_dismissed, mark_promoted, read_notes  # noqa: E402
from sim_ledger.ledger import LedgerError  # noqa: E402


class InboxTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_append_creates_one_line_per_note(self):
        append_note(self.root, "cron timed out at 300s")
        append_note(self.root, "second")
        lines = (self.root / "inbox.jsonl").read_text().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(read_notes(self.root)[0]["note"], "cron timed out at 300s")

    def test_empty_note_rejected(self):
        with self.assertRaises(LedgerError):
            append_note(self.root, "   ")

    def test_mark_promoted_tags_only_named_lines(self):
        append_note(self.root, "first")
        append_note(self.root, "second")
        marked = mark_promoted(self.root, [2], "P1")
        self.assertEqual(marked, 1)
        notes = read_notes(self.root)
        self.assertNotIn("promoted_to", notes[0])
        self.assertEqual(notes[1]["promoted_to"], "P1")

    def test_dismiss_records_reason_and_time(self):
        append_note(self.root, "one-off")
        marked = mark_dismissed(self.root, [1], reason="single occurrence")
        self.assertEqual(marked, 1)
        note = read_notes(self.root)[0]
        self.assertEqual(note["dismissed_reason"], "single occurrence")
        self.assertTrue(note["dismissed_at"])
        self.assertNotIn("promoted_to", note)

    def test_dismissed_note_is_not_pending(self):
        from sim_ledger.ledger import Ledger
        from sim_ledger.report import build

        append_note(self.root, "one-off")
        mark_dismissed(self.root, [1], reason="noise")
        ledger = Ledger.new(self.root)
        self.assertEqual(build(ledger)["pending_notes"], 0)

    def test_read_missing_inbox_is_empty(self):
        self.assertEqual(read_notes(self.root), [])


if __name__ == "__main__":
    unittest.main()
