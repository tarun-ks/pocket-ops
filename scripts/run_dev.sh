#!/bin/sh
# Development checks on the 8 DEV tasks only (no timing claims: the container is not recreated between models). Logs: runs/dev-*.jsonl
cd "$(dirname "$0")/.."
export PATH="$PATH:$HOME/.local/bin"
. .venv/bin/activate
M3="qwen3:1.7b llama3.2:3b phi4-mini"
R="python -m pocketops.run --split dev --models $M3 --profile A --no-restart"
$R --arm pick --out runs/dev-pick.jsonl --tag dev > runs/dev-pick.log 2>&1
$R --arm pick --no-scope --out runs/dev-pick-noscope.jsonl --tag dev-noscope > runs/dev-pick-noscope.log 2>&1
$R --arm write-plain --out runs/dev-write-plain.jsonl --tag dev > runs/dev-write-plain.log 2>&1
$R --arm write-constrained --out runs/dev-write-constrained.jsonl --tag dev > runs/dev-write-constrained.log 2>&1
echo done > runs/dev.done
