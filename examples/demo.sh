#!/usr/bin/env bash
# Build a small ledger end to end. Assumes `sim` is installed, else uses the source tree.
set -euo pipefail

SIM="${SIM:-sim}"
if ! command -v "$SIM" >/dev/null 2>&1; then
  export PYTHONPATH="$(cd "$(dirname "$0")/.." && pwd)/src"
  SIM="python3 -m sim_ledger.cli"
fi
sim() { $SIM "$@"; }

DIR="${1:-$(mktemp -d)}"
echo "ledger: $DIR"
echo

sim init --dir "$DIR"
sim note "cron timed out at 300s on qmd refresh" --dir "$DIR"
sim note "same timeout again on the nightly refresh" --dir "$DIR"
sim promote 1 2 --new "qmd refresh exceeds the 300s cron budget" --dir "$DIR"

sim propose --dir "$DIR" \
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

sim record --dir "$DIR" A1 \
  --fixed "qmd refresh completes under 300s" \
  --missed "no overlapping refresh runs" \
  --accepted

echo
sim show --dir "$DIR"
echo
sim reaudit --dir "$DIR" --model claude-opus-5
echo
sim audit --dir "$DIR"
echo
echo "--- ledger.json ---"
cat "$DIR/ledger.json"
