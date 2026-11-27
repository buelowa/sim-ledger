"""Integrity checks that do not block anything."""

from __future__ import annotations

import subprocess
from datetime import datetime, timezone
from pathlib import Path

from .ledger import LedgerError


def _parse(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def stale_attempts(ledger, days: int = 14, now: datetime | None = None) -> list[dict]:
    """Attempts that were proposed but never recorded an outcome."""
    now = now or datetime.now(timezone.utc)
    out = []
    for problem, attempt in ledger.iter_attempts():
        if attempt.get("observed_at"):
            continue
        age = (now - _parse(attempt["proposed_at"])).days
        if age >= days:
            out.append({"problem": problem["id"], "attempt": attempt["id"],
                        "age_days": age, "what": attempt.get("what", "")})
    return out


def _last_commit_epoch(repo: Path, files: list[str]) -> tuple[int, str] | None:
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), "log", "-1", "--format=%ct%x00%h", "--", *files],
            capture_output=True, text=True, check=False,
        )
    except FileNotFoundError as exc:
        raise LedgerError("git is not installed") from exc
    if proc.returncode != 0:
        raise LedgerError(f"git log failed in {repo}: {proc.stderr.strip()}")
    if not proc.stdout.strip():
        return None
    seconds, sha = proc.stdout.strip().split("\x00", 1)
    return int(seconds), sha


def late_predictions(ledger, repo: Path, tolerance: int = 120) -> list[dict]:
    """Attempts whose prediction timestamp postdates the commit it describes."""
    out = []
    for problem, attempt in ledger.iter_attempts():
        files = attempt.get("files") or []
        if not files:
            continue
        hit = _last_commit_epoch(repo, files)
        if not hit:
            continue
        commit_epoch, sha = hit
        proposed = int(_parse(attempt["proposed_at"]).timestamp())
        if proposed > commit_epoch + tolerance:
            out.append({
                "problem": problem["id"], "attempt": attempt["id"], "commit": sha,
                "commit_at": datetime.fromtimestamp(commit_epoch, timezone.utc).isoformat(),
                "proposed_at": attempt["proposed_at"],
                "late_seconds": proposed - commit_epoch,
            })
    return out
