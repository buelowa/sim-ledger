"""Cheap, append-only capture. One line per friction event, no required fields."""

from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path

from .ledger import LedgerError, now_iso

INBOX_FILE = "inbox.jsonl"


def append_note(
    root: Path,
    note: str,
    session: str | None = None,
    tags: list[str] | None = None,
    source: str | None = None,
    external_id: str | None = None,
) -> dict:
    text = (note or "").strip()
    if not text:
        raise LedgerError("note cannot be empty")
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    record = {"at": now_iso(), "note": text, "session": session, "tags": list(tags or [])}
    if source:
        record["source"] = source
    if external_id:
        record["external_id"] = external_id
    line = json.dumps(record, ensure_ascii=False) + "\n"
    path = root / INBOX_FILE
    with open(path, "a", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            handle.write(line)
            handle.flush()
            os.fsync(handle.fileno())
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    return record


def read_notes(root: Path) -> list[dict]:
    path = Path(root) / INBOX_FILE
    if not path.exists():
        return []
    notes = []
    for index, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise LedgerError(f"{path}:{index} is not valid JSON: {exc}") from exc
        record["_line"] = index
        notes.append(record)
    return notes


def mark_promoted(root: Path, lines: list[int], problem_id: str) -> int:
    """Record which inbox lines became part of a problem. Returns the count marked."""
    return _rewrite(root, lines, {"promoted_to": problem_id})


def mark_dismissed(root: Path, lines: list[int], reason: str = "") -> int:
    """Record that a note was reviewed and is not worth a problem entry."""
    from .ledger import now_iso

    return _rewrite(root, lines, {"dismissed_at": now_iso(), "dismissed_reason": reason})


def _rewrite(root: Path, lines: list[int], fields: dict) -> int:
    path = Path(root) / INBOX_FILE
    notes = read_notes(root)
    wanted = set(lines)
    marked = 0
    for note in notes:
        if note["_line"] in wanted:
            note.update(fields)
            marked += 1
    payload = []
    for note in notes:
        clean = {k: v for k, v in note.items() if k != "_line"}
        payload.append(json.dumps(clean, ensure_ascii=False))
    tmp = path.with_suffix(".jsonl.tmp")
    tmp.write_text("\n".join(payload) + ("\n" if payload else ""), encoding="utf-8")
    os.replace(tmp, path)
    return marked
