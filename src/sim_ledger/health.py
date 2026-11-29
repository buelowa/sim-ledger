"""Is the ledger worth keeping?

`audit` checks hygiene: stale attempts, backdated predictions. This checks
value: is anything being proposed, are outcomes coming back, are predictions
informative, are problems closing, is the intake producing signal or noise.

Deliberately not a single score. It reports counts and one conservative verdict,
because a number that says "82% efficient" would invite exactly the
self-grading the ledger exists to prevent.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone

from .inbox import read_notes


def _parse(stamp):
    if not stamp:
        return None
    try:
        return datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return None


def _median(values: list[int]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return float(ordered[mid])
    return (ordered[mid - 1] + ordered[mid]) / 2


def build(ledger, *, days: int = 90, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)

    attempts = []
    for problem, attempt in ledger.iter_attempts():
        proposed = _parse(attempt.get("proposed_at"))
        if proposed is None or proposed < cutoff:
            continue
        attempts.append((problem, attempt, proposed))

    recorded = [a for _, a, _ in attempts if a.get("observed_at")]
    fixed = missed = regressed = 0
    for attempt in recorded:
        observed = attempt.get("observed") or {}
        fixed += len(observed.get("fixed") or [])
        missed += len(observed.get("missed") or [])
        regressed += len(observed.get("regressed") or [])

    kinds = Counter(attempt.get("target_kind") or "unknown" for _, attempt, _ in attempts)
    predictions = sum(len(a.get("predicted") or []) for _, a, _ in attempts)

    opened = closed = 0
    open_ages = []
    for problem in ledger.data["problems"]:
        opened_at = _parse(problem.get("opened_at"))
        if problem.get("status") == "fixed" and opened_at and opened_at >= cutoff:
            closed += 1
        if problem.get("status") not in ("fixed", "dormant"):
            opened += 1
            if opened_at:
                open_ages.append((now - opened_at).days)

    notes = read_notes(ledger.root)
    notes_window = [n for n in notes if (_parse(n.get("at")) or cutoff) >= cutoff]
    promoted = sum(1 for n in notes_window if n.get("promoted_to"))
    dismissed = sum(1 for n in notes_window if n.get("dismissed_at"))
    pending = sum(1 for n in notes_window if not n.get("promoted_to") and not n.get("dismissed_at"))

    return {
        "days": days,
        "attempts": len(attempts),
        "recorded": len(recorded),
        "predictions": predictions,
        "fixed": fixed,
        "missed": missed,
        "regressed": regressed,
        "kinds": dict(kinds),
        "problems_open": opened,
        "problems_closed": closed,
        "median_open_age_days": _median(open_ages),
        "notes_captured": len(notes_window),
        "notes_promoted": promoted,
        "notes_dismissed": dismissed,
        "notes_pending": pending,
    }


def verdict(data: dict) -> tuple[str, str]:
    """(state, sentence) — state is one of no-data, unused, noisy, uninformative, not-converging, working."""
    attempts = data["attempts"]
    if attempts == 0:
        return "no-data", f"nothing proposed in {data['days']} days — the ledger has no evidence either way yet"

    if data["recorded"] / attempts < 0.5:
        return "unused", (
            f"{attempts - data['recorded']} of {attempts} attempts never got an outcome — "
            "the ledger is recording intentions, not results"
        )

    scored = data["fixed"] + data["missed"]
    if data["notes_dismissed"] > max(3, 3 * data["notes_promoted"]):
        return "noisy", (
            f"intake is mostly noise: {data['notes_dismissed']} dismissed vs "
            f"{data['notes_promoted']} promoted — change the producer or raise its threshold"
        )

    if scored >= 8 and data["fixed"] / scored > 0.9:
        return "uninformative", (
            f"{data['fixed']} of {scored} predictions came true — either the edits are reliable "
            "or the predictions are too easy to be useful"
        )

    if data["problems_open"] > 5 and data["problems_closed"] == 0:
        return "not-converging", (
            f"{data['problems_open']} problems open, none closed in {data['days']} days — "
            "the ledger is accumulating work faster than it retires it"
        )

    return "working", (
        f"{data['recorded']} recorded attempts, {data['fixed']} fixed / {data['missed']} missed, "
        f"{data['problems_closed']} problem(s) closed in {data['days']} days"
    )


def render(data: dict) -> str:
    state, sentence = verdict(data)
    lines = [f"ledger health ({data['days']}d): {state}", f"  {sentence}", ""]
    lines.append(
        f"  attempts {data['attempts']} ({data['recorded']} recorded), "
        f"predictions {data['predictions']}, outcomes {data['fixed']} fixed / "
        f"{data['missed']} missed / {data['regressed']} regressed"
    )
    if data["kinds"]:
        kinds = ", ".join(f"{k}={v}" for k, v in sorted(data["kinds"].items()))
        lines.append(f"  fix kinds: {kinds}")
    age = data["median_open_age_days"]
    lines.append(
        f"  problems {data['problems_open']} open, {data['problems_closed']} closed"
        + (f", median open age {age:.0f}d" if age is not None else "")
    )
    lines.append(
        f"  intake {data['notes_captured']} captured, {data['notes_promoted']} promoted, "
        f"{data['notes_dismissed']} dismissed, {data['notes_pending']} pending"
    )
    return "\n".join(lines)
