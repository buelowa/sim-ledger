"""Outcome recording: predictions are fixed at propose time; outcomes bind to them."""

from __future__ import annotations

from .ledger import LedgerError, now_iso, normalise

BUCKETS = ("fixed", "missed", "regressed")


def resolve_prediction(text: str, predictions: list[str]) -> str:
    """Match an operator's outcome label to a declared prediction.

    Exact match wins; a unique prefix is accepted; ambiguous or absent is an error
    listing the candidates, because scoring a question that was never asked is the
    failure this tool exists to prevent.
    """
    key = normalise(text)
    for prediction in predictions:
        if normalise(prediction) == key:
            return prediction
    prefixed = [p for p in predictions if normalise(p).startswith(key)]
    if len(prefixed) == 1:
        return prefixed[0]
    if not prefixed:
        candidates = "\n".join(f"  - {p}" for p in predictions)
        raise LedgerError(f"{text!r} does not match a declared prediction. Declared:\n{candidates}")
    candidates = "\n".join(f"  - {p}" for p in prefixed)
    raise LedgerError(f"{text!r} matches several predictions; be specific:\n{candidates}")


def record_outcome(
    problem: dict,
    attempt: dict,
    *,
    fixed: list[str] | None = None,
    missed: list[str] | None = None,
    regressed: list[str] | None = None,
    accepted: bool | None = None,
    notes: str = "",
    domain: dict | None = None,
) -> dict:
    if attempt.get("observed_at"):
        raise LedgerError(f"attempt {attempt['id']} already recorded at {attempt['observed_at']}")

    predictions = attempt.get("predicted") or []
    bucket_text: dict[str, list[str]] = {}
    seen: dict[str, str] = {}
    for bucket, values in (("fixed", fixed), ("missed", missed), ("regressed", regressed)):
        resolved = []
        for value in values or []:
            prediction = resolve_prediction(value, predictions)
            if prediction in seen:
                raise LedgerError(
                    f"prediction {prediction!r} listed as both {seen[prediction]} and {bucket}"
                )
            seen[prediction] = bucket
            resolved.append(prediction)
        bucket_text[bucket] = resolved

    if not any(bucket_text.values()) and accepted is None:
        raise LedgerError("nothing to record: pass --fixed/--missed/--regressed, or --accepted/--rejected")

    if domain:
        attempt.setdefault("domain", {}).update(domain)
    attempt["observed"] = bucket_text
    attempt["observed_at"] = now_iso()
    attempt["accepted"] = accepted
    if notes:
        attempt["notes"] = notes.strip()

    if accepted is True and predictions and set(bucket_text["fixed"]) == set(predictions):
        problem["status"] = "fixed"
    return attempt
