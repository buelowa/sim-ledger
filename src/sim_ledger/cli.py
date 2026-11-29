"""Command line interface. Every command is quiet on success unless it prints a result."""

from __future__ import annotations

import argparse
import json
import os
import shlex
import sys
from pathlib import Path

from . import audit as audit_mod
from . import health as health_mod
from . import reaudit as reaudit_mod
from . import report as report_mod
from .gaps import unrecorded_edits
from .inbox import append_note, mark_dismissed, mark_promoted, read_notes
from .ingest import ingest as ingest_records
from .ledger import LEDGER_FILE, TARGET_KINDS, Ledger, LedgerError
from .record import record_outcome

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_ERROR = 2


def _domain(pairs: list[str] | None) -> dict:
    out = {}
    for pair in pairs or []:
        if "=" not in pair:
            raise LedgerError(f"--domain expects key=value, got {pair!r}")
        key, value = pair.split("=", 1)
        out[key.strip()] = value.strip()
    return out


def _open(args) -> Ledger:
    return Ledger.load(Path(args.dir))


def cmd_init(args) -> int:
    path = Path(args.dir)
    if (path / LEDGER_FILE).exists() and not args.force:
        raise LedgerError(f"{path / LEDGER_FILE} already exists (pass --force to overwrite)")
    ledger = Ledger.new(path)
    ledger.save()
    print(f"initialised {path / LEDGER_FILE}")
    return EXIT_OK


def cmd_note(args) -> int:
    append_note(Path(args.dir), args.text, session=args.session, tags=args.tag)
    return EXIT_OK


def cmd_inbox(args) -> int:
    notes = read_notes(Path(args.dir))
    if not args.all:
        notes = [n for n in notes if not n.get("promoted_to") and not n.get("dismissed_at")]
    if args.json:
        print(json.dumps(notes, indent=2, ensure_ascii=False))
        return EXIT_OK
    if not notes:
        print("inbox empty")
        return EXIT_OK
    for note in notes:
        if note.get("promoted_to"):
            state = f" → {note['promoted_to']}"
        elif note.get("dismissed_at"):
            state = " dismissed"
        else:
            state = ""
        print(f"{note['_line']:>3}  {note['at']}  {note['note']}{state}")
    return EXIT_OK


def cmd_promote(args) -> int:
    ledger = _open(args)
    notes = {n["_line"]: n for n in read_notes(Path(args.dir))}
    missing = [line for line in args.lines if line not in notes]
    if missing:
        raise LedgerError(f"no such inbox line(s): {', '.join(map(str, missing))}")

    if args.new:
        problem, created = ledger.add_problem(args.new)
        if not created:
            print(f"warning: root cause already recorded as {problem['id']}; attaching there", file=sys.stderr)
    else:
        problem = ledger.get_problem(args.problem)

    for line in args.lines:
        problem.setdefault("notes", []).append(notes[line]["note"])
    mark_promoted(Path(args.dir), args.lines, problem["id"])
    ledger.save()
    print(f"{len(args.lines)} note(s) → {problem['id']}")
    return EXIT_OK


def cmd_dismiss(args) -> int:
    notes = {n["_line"]: n for n in read_notes(Path(args.dir))}
    missing = [line for line in args.lines if line not in notes]
    if missing:
        raise LedgerError(f"no such inbox line(s): {', '.join(map(str, missing))}")
    marked = mark_dismissed(Path(args.dir), args.lines, reason=args.reason or "")
    print(f"{marked} note(s) dismissed")
    return EXIT_OK


def cmd_propose(args) -> int:
    ledger = _open(args)
    problem = ledger.get_problem(args.problem)
    attempt = ledger.add_attempt(
        problem,
        target_kind=args.target_kind,
        target=args.target,
        what=args.what,
        predicted=args.predict,
        files=args.file,
        evidence=args.evidence,
        domain=_domain(args.domain),
    )
    ledger.save()
    print(attempt["id"])
    return EXIT_OK


def cmd_record(args) -> int:
    ledger = _open(args)
    problem, attempt = ledger.find_attempt(args.attempt)
    record_outcome(
        problem,
        attempt,
        fixed=args.fixed,
        missed=args.missed,
        regressed=args.regressed,
        accepted=args.accepted,
        notes=args.notes or "",
        domain=_domain(args.domain),
    )
    ledger.save()
    print(f"{attempt['id']} recorded; {problem['id']} {problem['status']}")
    return EXIT_OK


def _render_problem(problem: dict) -> str:
    lines = [f"{problem['id']}  {problem.get('status', 'open'):<7}  {problem['name']}"]
    for note in problem.get("notes") or []:
        lines.append(f"  note: {note}")
    for attempt in problem.get("attempts") or []:
        state = "recorded" if attempt.get("observed_at") else "open"
        lines.append(f"  {attempt['id']} [{state}] {attempt['target_kind']} {attempt['target']}: {attempt['what']}")
        for prediction in attempt.get("predicted") or []:
            lines.append(f"     → {prediction}")
        observed = attempt.get("observed") or {}
        if attempt.get("observed_at"):
            for bucket in ("fixed", "missed", "regressed"):
                for item in observed.get(bucket) or []:
                    lines.append(f"     {bucket}: {item}")
        domain = attempt.get("domain") or {}
        if domain:
            lines.append("     domain: " + ", ".join(f"{k}={v}" for k, v in domain.items()))
    return "\n".join(lines)


def cmd_show(args) -> int:
    ledger = _open(args)
    problems = [ledger.get_problem(args.problem)] if args.problem else ledger.data["problems"]
    if args.json:
        print(json.dumps(problems, indent=2, ensure_ascii=False))
        return EXIT_OK
    if not problems:
        print("no problems recorded")
        return EXIT_OK
    print("\n\n".join(_render_problem(problem) for problem in problems))
    return EXIT_OK


def cmd_audit(args) -> int:
    ledger = _open(args)
    stale = audit_mod.stale_attempts(ledger, days=args.stale_days)
    late = audit_mod.late_predictions(ledger, Path(args.repo)) if args.repo else []
    if args.json:
        print(json.dumps({"stale": stale, "late": late}, indent=2))
    else:
        for row in stale:
            print(f"stale    {row['problem']}/{row['attempt']} unrecorded for {row['age_days']}d: {row['what']}")
        for row in late:
            print(f"late     {row['problem']}/{row['attempt']} proposed {row['late_seconds']}s after commit {row['commit']}")
        if not stale and not late:
            print("ok")
    return EXIT_FINDINGS if (stale or late) else EXIT_OK


def cmd_reaudit(args) -> int:
    ledger = _open(args)
    rows = reaudit_mod.diff(ledger, model=args.model, harness=args.harness)
    if args.json:
        print(json.dumps([
            {"problem": row["problem"]["id"], "attempt": row["attempt"]["id"],
             "mismatches": [list(m) for m in row["mismatches"]]}
            for row in rows
        ], indent=2))
        return EXIT_OK
    print(reaudit_mod.render_markdown(rows, model=args.model, harness=args.harness))
    return EXIT_OK


def cmd_ingest(args) -> int:
    if args.file:
        raw = Path(args.file).read_text(encoding="utf-8")
    else:
        raw = sys.stdin.read()
    stripped = raw.strip()
    if not stripped:
        print("0 new note(s)")
        return EXIT_OK
    if stripped.startswith("["):
        records = json.loads(stripped)
    else:
        records = [json.loads(line) for line in stripped.splitlines() if line.strip()]
    added = ingest_records(Path(args.dir), args.source, records)
    print(f"{added} new note(s)")
    return EXIT_OK


def cmd_gaps(args) -> int:
    ledger = _open(args)
    rows = unrecorded_edits(ledger, Path(args.repo), pathspec=args.pathspec, since_days=args.since_days)
    if args.json:
        print(json.dumps(rows, indent=2))
        return EXIT_OK
    if not rows:
        print("every harness edit in the window has a ledger entry")
        return EXIT_OK
    for commit in rows:
        print(f"{commit['commit']}  {commit['subject'][:70]}")
        for path in commit["files"][:4]:
            print(f"    {path}")
    return EXIT_OK


def cmd_report(args) -> int:
    ledger = _open(args)
    data = report_mod.build(
        ledger,
        repo=Path(args.repo) if args.repo else None,
        pathspec=args.pathspec,
        stale_days=args.stale_days,
        gaps_days=args.gaps_days,
    )
    if args.json:
        print(json.dumps(data, indent=2))
        return EXIT_OK
    if report_mod.is_empty(data):
        if not args.quiet_if_empty:
            tail = " and no blind edits" if args.repo else ""
            print(f"ledger clean: no open problems, no unrecorded attempts{tail}")
        return EXIT_OK
    print(report_mod.render(data))
    return EXIT_OK


def cmd_health(args) -> int:
    ledger = _open(args)
    data = health_mod.build(ledger, days=args.days)
    if args.json:
        state, sentence = health_mod.verdict(data)
        print(json.dumps({**data, "state": state, "verdict": sentence}, indent=2))
        return EXIT_OK
    print(health_mod.render(data))
    return EXIT_OK


def cmd_export(args) -> int:
    ledger = _open(args)
    if args.format == "json":
        print(json.dumps(ledger.data, indent=2, ensure_ascii=False))
        return EXIT_OK
    blocks = [f"# SIM ledger ({ledger.data['schema_version']})", ""]
    for problem in ledger.data["problems"]:
        blocks.append(_render_problem(problem))
        blocks.append("")
    print("\n".join(blocks).rstrip())
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parent = argparse.ArgumentParser(add_help=False)
    parent.add_argument("--dir", default=os.environ.get("SIM_DIR", "."),
                        help="ledger directory (default: $SIM_DIR or .)")

    parser = argparse.ArgumentParser(prog="sim", description="Self-Improvement Memory ledger for agent harnesses.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", parents=[parent], help="create a ledger")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("note", parents=[parent], help="capture one line of friction (no other fields)")
    p.add_argument("text")
    p.add_argument("--session")
    p.add_argument("--tag", action="append")
    p.set_defaults(func=cmd_note)

    p = sub.add_parser("inbox", parents=[parent], help="list captured notes")
    p.add_argument("--json", action="store_true")
    p.add_argument("--all", action="store_true", help="include already-promoted notes")
    p.set_defaults(func=cmd_inbox)

    p = sub.add_parser("promote", parents=[parent], help="turn inbox lines into a problem entry")
    p.add_argument("lines", type=int, nargs="+")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--new", help="new root-cause hypothesis")
    group.add_argument("--problem", help="attach to an existing problem id")
    p.set_defaults(func=cmd_promote)

    p = sub.add_parser("dismiss", parents=[parent], help="mark inbox lines reviewed and not worth a problem")
    p.add_argument("lines", type=int, nargs="+")
    p.add_argument("--reason", default="")
    p.set_defaults(func=cmd_dismiss)

    p = sub.add_parser("propose", parents=[parent], help="declare a fix and its predictions BEFORE editing")
    p.add_argument("--problem", required=True)
    p.add_argument("--target-kind", required=True, choices=TARGET_KINDS)
    p.add_argument("--target", required=True, help="skill name, hook file, patch name, or rule file")
    p.add_argument("--what", required=True)
    p.add_argument("--predict", required=True, action="append", help="observable signal this should change")
    p.add_argument("--file", action="append", help="file the edit will touch (used by audit)")
    p.add_argument("--evidence", action="append", help="session id, cron run, or trace reference")
    p.add_argument("--domain", action="append", help="key=value, e.g. model=..., harness=...")
    p.set_defaults(func=cmd_propose)

    p = sub.add_parser("record", parents=[parent], help="record what actually happened")
    p.add_argument("attempt")
    p.add_argument("--fixed", action="append")
    p.add_argument("--missed", action="append")
    p.add_argument("--regressed", action="append")
    p.add_argument("--notes")
    p.add_argument("--domain", action="append")
    verdict = p.add_mutually_exclusive_group()
    verdict.add_argument("--accepted", dest="accepted", action="store_true", default=None)
    verdict.add_argument("--rejected", dest="accepted", action="store_false")
    p.set_defaults(func=cmd_record)

    p = sub.add_parser("show", parents=[parent], help="print problems and attempts")
    p.add_argument("problem", nargs="?")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("audit", parents=[parent], help="flag unrecorded attempts and backdated predictions")
    p.add_argument("--stale-days", type=int, default=14)
    p.add_argument("--repo", help="git repo to check commit timestamps against")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_audit)

    p = sub.add_parser("reaudit", parents=[parent], help="list edits tuned against another model/harness")
    p.add_argument("--model")
    p.add_argument("--harness")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_reaudit)

    p = sub.add_parser("export", parents=[parent], help="dump the ledger")
    p.add_argument("--format", choices=("md", "json"), default="md")
    p.set_defaults(func=cmd_export)

    p = sub.add_parser("ingest", parents=[parent], help="append deduplicated findings from a producer (JSONL)")
    p.add_argument("--source", required=True, help="producer name, e.g. cron-incidents")
    p.add_argument("--file", help="read JSONL from this file instead of stdin")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("gaps", parents=[parent], help="harness edits with no ledger entry")
    p.add_argument("--repo", required=True)
    p.add_argument("--pathspec", default="skills/")
    p.add_argument("--since-days", type=int, default=14)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_gaps)

    p = sub.add_parser("report", parents=[parent], help="open problems, unrecorded attempts, blind edits")
    p.add_argument("--repo")
    p.add_argument("--pathspec", default="skills/")
    p.add_argument("--stale-days", type=int, default=14)
    p.add_argument("--gaps-days", type=int, default=14)
    p.add_argument("--quiet-if-empty", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("health", parents=[parent], help="is the ledger earning its keep?")
    p.add_argument("--days", type=int, default=90)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_health)

    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:  # argparse exits on --help and on usage errors
        return int(exc.code or 0)
    try:
        return args.func(args)
    except LedgerError as exc:
        print(f"sim: {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
