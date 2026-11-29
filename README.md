# sim-ledger

A small ledger for harness changes: what problem you were fixing, what you predicted the edit would do, and what it actually did. Built as an independent implementation of the record structure in ["Self-Improvement Memory Enables Continual Recursive Self-Improvement"](https://arxiv.org/abs/2611.18856) (arXiv:2611.18856).

The point is narrow. Agent harnesses accumulate edits — a line in a skill, a rule in a prompt, a hook, a patch — and the reasoning behind each edit is usually gone within a week. When a model or a tool changes, nobody can say which of those edits were tuned to the thing that changed. This keeps that history in one file, keyed by problem rather than by date.

## What it is not

- **Not a benchmark.** `fixed` and `missed` are declared by the operator. There is no scorer and no eval harness. A number you get from this tool is only as good as the check behind it.
- **Not a memory store for facts.** It records attempted changes to the harness, including the ones that failed. Facts about the world belong somewhere else.
- **Not a gate.** Nothing is blocked. `sim audit` reports; you decide.

## Install

```
git clone https://github.com/buelowa/sim-ledger.git
cd sim-ledger
python3 -m unittest discover -s tests -v      # 44 tests, no dependencies
```

Put `sim` on your PATH however you prefer: `pipx install .`, `pip install -e .`, or a two-line wrapper that sets `PYTHONPATH` to `src/`. Requires Python 3.11+. No third-party packages, runtime or test.

## Quickstart

```bash
sim init                                   # creates ./ledger.json
sim note "cron timed out at 300s on qmd refresh"
sim note "same timeout again on the nightly refresh"
sim promote 1 2 --new "qmd refresh exceeds the 300s cron budget"

sim propose --problem P1 \
  --target-kind skill \
  --target devops/qmd \
  --what "add a timeout guard and skip when the index lock is held" \
  --predict "qmd refresh completes under 300s" \
  --predict "no overlapping refresh runs" \
  --domain model=deepseek-v4.1-flash --domain harness=0.23.3 \
  --file skills/devops/qmd/SKILL.md
# → A1

sim record A1 --fixed "qmd refresh completes under 300s" \
              --missed "no overlapping refresh runs" --accepted
```

`examples/demo.sh` runs that sequence in a temp directory and prints the result.

## Commands

| Command | Purpose |
|---|---|
| `init` | Create `ledger.json` in `--dir` (default `.`, or `$SIM_DIR`). |
| `note TEXT` | Append one line to `inbox.jsonl`. No other fields; prints nothing. Intended to be called mid-task. |
| `inbox` | List unpromoted notes, numbered. |
| `promote LINES --new NAME` | Turn notes into a problem, or `--problem P1` to attach them to an existing one. |
| `propose` | Record the intended fix and its predictions **before** editing. Prints the attempt id. |
| `record ATTEMPT` | Record outcomes. Refuses to run twice, and refuses labels that do not match a declared prediction. |
| `show [P]` | Print problems, attempts, predictions, outcomes, domain. |
| `audit` | Flag attempts with no outcome, and predictions stamped after the commit they describe. Exit 1 when it finds something. |
| `reaudit --model M` | List attempts tuned against a different model (or `--harness`). |
| `ingest --source S` | Append deduplicated findings from a producer (JSONL with `id` and `note`). |
| `dismiss LINES` | Mark notes reviewed and not worth a problem; drops them from the pending count. |
| `gaps --repo R` | Harness commits in the window that no attempt covers. |
| `report` | Open problems, attempts without an outcome, blind edits. `--quiet-if-empty` for cron. |
| `health` | Meta-audit: is the ledger being used, are predictions informative, is the intake noise? |
| `export --format md\|json` | Dump the ledger. |

Global: `--dir PATH` on every subcommand, or `SIM_DIR`.

## The record

A problem is a root-cause hypothesis. Attempts under it are edits, and every attempt carries:

| Field | Meaning |
|---|---|
| `target_kind` | `skill`, `hook`, `patch`, `rule`, or `none`. The routing decision, recorded — an instruction the model must follow, versus code that runs regardless. |
| `target`, `what`, `files` | What was changed, in one line, and which files it touched. |
| `predicted` | Observable signals this edit should change. Written before the edit. |
| `proposed_at` | Stamped by the tool. Never editable. |
| `domain` | `model`, `harness`, `setting` — the conditions the measurement was taken under. |
| `observed` | `fixed`, `missed`, `regressed` — each bound to a declared prediction. |
| `accepted` | Whether the edit was kept. |

Problems with the same normalised root cause merge; attempts are never superseded or deleted.

## Why predictions

Recording only the root cause is measurably worse than recording the outcome. In the paper's ablation, a root-cause-only memory underperformed the full record in every setting; the outcomes are what make the history transferable to a new model or benchmark. Predictions written after the fact reproduce the same failure in a different form — they rationalise whatever happened. So `proposed_at` is stamped at `propose` time, and `sim audit` compares it against the commit timestamp of the files listed.

The time tolerates 120 seconds by default to absorb `git commit` lag.

## Reaudit

```bash
sim reaudit --model claude-opus-5
```

Prints every open problem whose attempts were measured under a different model, with the original predictions and outcomes. This is the operation for the day you switch models: it tells you which edits were tuned to the old one, so they get re-checked instead of silently inherited. The paper's cross-model experiment is the argument — a harness evolved on one model scored *below the seed* on another before the memory was carried across.

## Intake: where the work comes from

A ledger nobody fills is a diary. `sim ingest` lets existing machinery feed it: a producer emits one JSON object per line on stdout with a stable `id` and a `note` naming the finding, and the tool appends only ones it has not seen for that source. Running the producer every week is safe.

```
python3 producer.py | sim ingest --source cron-incidents
```

Intake writes **problems only** — evidence with a source and a timestamp. It never writes predictions or outcomes, because a system that both finds the work and grades the fix is grading itself. Anything ingested still has to be promoted to a problem, proposed, and recorded by hand.

Two producers ship in the companion install rather than here, since they read Hermes-owned state: open cron incidents that have not been followed by a successful run, and skills whose patch count dwarfs their use count. `gaps` closes the loop from the other side — it lists harness commits that no attempt mentions, which is the measure of how many edits are still being made blind.

## Is it worth keeping?

A ledger that nobody reads is worse than none, because it looks like rigor. `sim health` asks whether this one is earning its keep, from the ledger's own data: how many attempts were proposed, how many came back with an outcome, how predictions split between fixed and missed, which `target_kind` dominates, how many problems opened versus closed, and whether the intake is being promoted or dismissed. It ends with one of six verdicts — `no-data`, `unused`, `noisy`, `uninformative`, `not-converging`, `working` — and no score.

The verdict is a prompt to change the ledger, not a grade. `noisy` means raise the producer thresholds or drop a producer. `unused` means the proposal step costs more than it returns, so shrink it. `uninformative` means the predictions are too easy to be evidence. `not-converging` means stop opening problems until some close.

## Relationship to a memory store

Two different questions:

- *"Is this true about the world?"* — a fact. Keep it in a memory store, where newer claims supersede older ones.
- *"Have we tried this before, and did it work?"* — a ledger entry. It must survive supersession, because a failed attempt is evidence.

`sim-ledger` answers only the second.

## License

MIT. See `NOTICE` for attribution: this is an independent implementation, not affiliated with Google. The `target_kind`, inbox, `audit` and `reaudit` mechanisms are additions the paper does not describe.
