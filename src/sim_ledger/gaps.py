"""Harness edits that have no ledger entry."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from .ledger import LedgerError

_HEADER = re.compile(r"^([0-9a-f]{7,40})\t(\d+)\t(.*)$")


def git_edits(repo: Path, since_days: int = 14, pathspec: str | None = None) -> list[dict]:
    cmd = [
        "git", "-C", str(repo), "log",
        f"--since={since_days} days ago",
        "--name-only", "--format=%h%x09%ct%x09%s",
    ]
    if pathspec:
        cmd += ["--", pathspec]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    except FileNotFoundError as exc:
        raise LedgerError("git is not installed") from exc
    if proc.returncode != 0:
        raise LedgerError(f"git log failed in {repo}: {proc.stderr.strip()}")

    commits: list[dict] = []
    current: dict | None = None
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        header = _HEADER.match(line)
        if header:
            current = {"commit": header.group(1), "epoch": int(header.group(2)),
                       "subject": header.group(3), "files": []}
            commits.append(current)
        elif current is not None:
            current["files"].append(line.strip())
    return commits


def unrecorded_edits(ledger, repo: Path, pathspec: str | None = None, since_days: int = 14) -> list[dict]:
    """Commits touching the harness where none of the files appear in any attempt."""
    covered = {f for _, attempt in ledger.iter_attempts() for f in (attempt.get("files") or [])}
    out = []
    for commit in git_edits(repo, since_days=since_days, pathspec=pathspec):
        if not commit["files"]:
            continue
        if any(path in covered for path in commit["files"]):
            continue
        out.append(commit)
    return out
