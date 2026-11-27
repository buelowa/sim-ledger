"""Which recorded edits were tuned against a different model or harness version?"""

from __future__ import annotations

from .ledger import LedgerError


def diff(ledger, *, model: str | None = None, harness: str | None = None) -> list[dict]:
    if not model and not harness:
        raise LedgerError("pass --model and/or --harness")
    rows = []
    for problem, attempt in ledger.iter_attempts():
        if problem.get("status") == "dormant":
            continue
        domain = attempt.get("domain") or {}
        mismatches = []
        if model and domain.get("model") and domain["model"] != model:
            mismatches.append(("model", domain["model"], model))
        if harness and domain.get("harness") and domain["harness"] != harness:
            mismatches.append(("harness", domain["harness"], harness))
        if mismatches:
            rows.append({"problem": problem, "attempt": attempt, "mismatches": mismatches})
    return rows


def render_markdown(rows: list[dict], *, model: str | None = None, harness: str | None = None) -> str:
    target = ", ".join(part for part in (
        f"model={model}" if model else "",
        f"harness={harness}" if harness else "",
    ) if part)
    if not rows:
        return f"No harness edits were tuned against a different {target}."
    lines = [f"# Reaudit against {target}", ""]
    current = None
    for row in rows:
        problem = row["problem"]
        if problem["id"] != current:
            current = problem["id"]
            lines += [f"## {problem['id']} — {problem['name']}", ""]
        attempt = row["attempt"]
        observed = attempt.get("observed") or {}
        counts = ", ".join(
            f"{len(observed.get(bucket) or [])} {bucket}" for bucket in ("fixed", "missed", "regressed")
        )
        found = ", ".join(f"{kind} {was} → now {now}" for kind, was, now in row["mismatches"])
        lines.append(f"- {attempt['id']} ({found}) `{attempt['target_kind']}` {attempt['target']}: {attempt['what']}")
        for prediction in attempt.get("predicted") or []:
            lines.append(f"    - predicted: {prediction}")
        lines.append(f"    - observed: {counts}" + (" (unrecorded)" if not attempt.get("observed_at") else ""))
    return "\n".join(lines)
