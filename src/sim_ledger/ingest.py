"""Deduplicated intake: a producer may re-emit the same finding every run."""

from __future__ import annotations

import json
import os
from pathlib import Path

from .inbox import append_note
from .ledger import LedgerError

STATE_FILE = ".ingest-state.json"


def _load_state(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise LedgerError(f"{path} is not valid JSON: {exc}") from exc


def _save_state(path: Path, state: dict) -> None:
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def ingest(root: Path, source: str, records: list[dict]) -> int:
    """Append unseen records to the inbox. Returns how many were new.

    Records with an id already seen for this source are skipped, so a producer
    can be run on every schedule tick without duplicating the inbox.
    """
    if not source:
        raise LedgerError("--source is required")
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    state_path = root / STATE_FILE
    state = _load_state(state_path)
    seen = set(state.get(source) or [])
    added = 0
    for record in records:
        external_id = record.get("id")
        if external_id is None or not str(external_id).strip():
            raise LedgerError(f"ingest record from {source} has no id: {record!r}")
        note = (record.get("note") or "").strip()
        if not note:
            raise LedgerError(f"ingest record {external_id!r} from {source} has no note")
        key = str(external_id)
        if key in seen:
            continue
        append_note(root, note, source=source, external_id=key, tags=record.get("tags"))
        seen.add(key)
        added += 1
    state[source] = sorted(seen)
    _save_state(state_path, state)
    return added
