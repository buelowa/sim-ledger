"""Ledger storage: atomic load/save, id assignment, problem-keyed entries."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 1
LEDGER_FILE = "ledger.json"
TARGET_KINDS = ("skill", "hook", "patch", "rule", "none")


class LedgerError(Exception):
    """Operator-facing error; the CLI prints it without a traceback."""


class SchemaError(LedgerError):
    """Ledger was written by an incompatible schema version."""


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def normalise(text: str) -> str:
    """Comparison key for root-cause names and predictions."""
    return re.sub(r"\s+", " ", (text or "").strip().lower()).rstrip(" .;:,")


class Ledger:
    def __init__(self, root: Path, data: dict):
        self.root = Path(root)
        self.data = data

    # -- construction ---------------------------------------------------
    @classmethod
    def new(cls, root: Path) -> "Ledger":
        root = Path(root)
        root.mkdir(parents=True, exist_ok=True)
        return cls(
            root,
            {
                "schema_version": SCHEMA_VERSION,
                "created_at": now_iso(),
                "next_problem": 1,
                "next_attempt": 1,
                "problems": [],
            },
        )

    @classmethod
    def load(cls, root: Path) -> "Ledger":
        path = Path(root) / LEDGER_FILE
        if not path.exists():
            raise LedgerError(f"no ledger at {path} (run: sim init --dir {root})")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise LedgerError(f"{path} is not valid JSON: {exc}") from exc
        version = data.get("schema_version")
        if version != SCHEMA_VERSION:
            raise SchemaError(
                f"{path} has schema_version {version!r}, this build understands {SCHEMA_VERSION}. "
                "See migrate.py."
            )
        data.setdefault("problems", [])
        data.setdefault("next_problem", 1)
        data.setdefault("next_attempt", 1)
        return cls(root, data)

    def save(self) -> None:
        path = self.root / LEDGER_FILE
        tmp = self.root / (LEDGER_FILE + ".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, path)

    # -- problems -------------------------------------------------------
    def add_problem(self, name: str) -> tuple[dict, bool]:
        """Create a problem, or return the existing one with the same root cause."""
        key = normalise(name)
        if not key:
            raise LedgerError("problem name cannot be empty")
        for problem in self.data["problems"]:
            if normalise(problem.get("name", "")) == key:
                return problem, False
        pid = f"P{self.data['next_problem']}"
        self.data["next_problem"] += 1
        problem = {
            "id": pid,
            "name": name.strip(),
            "opened_at": now_iso(),
            "status": "open",
            "notes": [],
            "attempts": [],
        }
        self.data["problems"].append(problem)
        return problem, True

    def get_problem(self, pid: str) -> dict:
        for problem in self.data["problems"]:
            if problem.get("id") == pid:
                return problem
        raise LedgerError(f"unknown problem {pid!r}")

    def iter_attempts(self):
        for problem in self.data["problems"]:
            for attempt in problem.get("attempts", []):
                yield problem, attempt

    def find_attempt(self, attempt_id: str) -> tuple[dict, dict]:
        for problem, attempt in self.iter_attempts():
            if attempt.get("id") == attempt_id:
                return problem, attempt
        raise LedgerError(f"unknown attempt {attempt_id!r}")

    # -- attempts -------------------------------------------------------
    def add_attempt(
        self,
        problem: dict,
        *,
        target_kind: str,
        target: str,
        what: str,
        predicted: list[str],
        files: list[str] | None = None,
        evidence: list[str] | None = None,
        domain: dict | None = None,
    ) -> dict:
        if target_kind not in TARGET_KINDS:
            raise LedgerError(f"target_kind must be one of {', '.join(TARGET_KINDS)}")
        predictions = [p.strip() for p in predicted if p and p.strip()]
        if not predictions:
            raise LedgerError("at least one --predict is required (name an observable signal)")
        stamp = now_iso()
        attempt = {
            "id": f"A{self.data['next_attempt']}",
            "at": stamp,
            "target_kind": target_kind,
            "target": target.strip(),
            "what": (what or "").strip(),
            "files": list(files or []),
            "predicted": predictions,
            "proposed_at": stamp,
            "evidence": list(evidence or []),
            "domain": dict(domain or {}),
            "observed": {"fixed": [], "missed": [], "regressed": []},
            "observed_at": None,
            "accepted": None,
            "notes": "",
        }
        self.data["next_attempt"] += 1
        problem.setdefault("attempts", []).append(attempt)
        return attempt
