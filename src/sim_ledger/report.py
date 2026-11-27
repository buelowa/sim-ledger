"""One-page view of the ledger plus the harness edits it does not cover."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from .audit import stale_attempts
from .gaps import unrecorded_edits
from .inbox import read_notes


def _parse_or_none(stamp: str | None):
    if not stamp:
        return None
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None


def build(
    ledger,
    *,
    repo: Path | None = None,
    pathspec: str | None = None,
    stale_days: int = 14,
    gaps_days: int = 14,
) -> dict:
    now = datetime.now(timezone.utc)
    problems = []
    for problem in ledger.data["problems"]:
        if problem.get("status") in ("fixed", "dormant"):
            continue
        opened = _parse_or_none(problem.get("opened_at"))
        age = (now - opened).days if opened else 0
        attempts = problem.get("attempts") or []
        problems.append({
            "id": problem["id"],
            "name": problem["name"],
            "age_days": age,
            "attempts": len(attempts),
            "recorded": sum(1 for a in attempts if a.get("observed_at")),
        })
    gaps = unrecorded_edits(ledger, repo, pathspec=pathspec, since_days=gaps_days) if repo else []
    pending = [
        note for note in read_notes(ledger.root)
        if not note.get("promoted_to") and not note.get("dismissed_at")
    ]
    return {
        "open_problems": problems,
        "stale_attempts": stale_attempts(ledger, days=stale_days),
        "unrecorded_edits": gaps,
        "pending_notes": len(pending),
        "gaps_days": gaps_days,
    }


def is_empty(data: dict) -> bool:
    return not (data["open_problems"] or data["stale_attempts"]
                or data["unrecorded_edits"] or data["pending_notes"])


def render(data: dict) -> str:
    lines = []
    problems = data["open_problems"]
    stale = data["stale_attempts"]
    gaps = data["unrecorded_edits"]

    head = f"{len(problems)} open problem(s)"
    if data["pending_notes"]:
        head += f", {data['pending_notes']} captured note(s) awaiting promotion"
    if stale:
        head += f", {len(stale)} attempt(s) without an outcome"
    if gaps:
        head += f", {len(gaps)} harness edit(s) in {data['gaps_days']}d with no ledger entry"
    lines.append(head)

    for row in problems:
        lines.append(
            f"  {row['id']}  {row['age_days']:>3}d  {row['attempts']} attempt(s), "
            f"{row['recorded']} recorded  {row['name']}"
        )
    for row in stale[:5]:
        lines.append(f"  unrecorded: {row['problem']}/{row['attempt']} {row['age_days']}d  {row['what']}")
    if gaps:
        lines.append("  blind edits:")
        for commit in gaps[:5]:
            files = ", ".join(commit["files"][:2])
            lines.append(f"    {commit['commit']}  {commit['subject'][:60]}  ({files})")
        if len(gaps) > 5:
            lines.append(f"    … and {len(gaps) - 5} more")
    return "\n".join(lines)
