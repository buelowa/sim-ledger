#!/usr/bin/env bash
# Build a small ledger end to end. Prefers an installed `sim`; falls back to the
# source tree. The command is held in an array, never a shell function named
# after the binary — a function called `sim` that runs `sim` recurses.
set -euo pipefail

if command -v sim >/dev/null 2>&1; then
  SIM=(sim)
else
  export PYTHONPATH="$(cd "$(dirname "$0")/.." && pwd)/src"
  SIM=(python3 -m sim_ledger.cli)
fi

DIR="${1:-$(mktemp -d)}"
echo "ledger: $DIR"
echo

"${SIM[@]}" init --dir "$DIR"
"${SIM[@]}" note "cron timed out at 300s on qmd refresh" --dir "$DIR"
"${SIM[@]}" note "same timeout again on the nightly refresh" --dir "$DIR"
"${SIM[@]}" promote 1 2 --new "qmd refresh exceeds the 300s cron budget" --dir "$DIR"

"${SIM[@]}" propose --dir "$DIR" \
  --problem P1 \
  --target-kind skill \
  --target devops/qmd \
  --what "add a timeout guard and skip when the index lock is held" \
  --predict "qmd refresh completes under 300s" \
  --predict "no overlapping refresh runs" \
  --evidence "cron run 68379bfb4410" \
  --domain model=deepseek-v4.1-flash \
  --domain harness=0.23.3 \
  --file skills/devops/qmd/SKILL.md

"${SIM[@]}" record --dir "$DIR" A1 \
  --fixed "qmd refresh completes under 300s" \
  --missed "no overlapping refresh runs" \
  --accepted

echo
"${SIM[@]}" show --dir "$DIR"
echo
"${SIM[@]}" reaudit --dir "$DIR" --model claude-opus-5
echo
"${SIM[@]}" audit --dir "$DIR"
echo
echo "--- ledger.json ---"
cat "$DIR/ledger.json"
