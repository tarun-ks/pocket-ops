#!/bin/sh
# The held-out measurement session (12 test tasks x 4 samplings per model): every step recreates the Ollama container per (profile, model) so each row set starts cold and the
# memory peaks are clean. Run it from the freeze tag on an otherwise idle machine, with the `app` service stopped. Logs: runs/*.jsonl, runs/*.log
cd "$(dirname "$0")/.."
export PATH="$PATH:$HOME/.local/bin"
. .venv/bin/activate
set -x
M3="qwen3:1.7b llama3.2:3b phi4-mini"
M4="$M3 qwen3:8b"
R="python -m pocketops.run --split test"
$R --arm pick --models $M4 --profile A --out runs/main-pick-A.jsonl --tag main > runs/main-pick-A.log 2>&1
$R --arm write-plain --models $M4 --profile A --out runs/main-write-plain-A.jsonl --tag main > runs/main-write-plain-A.log 2>&1
$R --arm write-constrained --models $M4 --profile A --out runs/main-write-constrained-A.jsonl --tag main > runs/main-write-constrained-A.log 2>&1
$R --arm pick --models $M3 --profile B --threads 2 --out runs/main-pick-B.jsonl --tag main > runs/main-pick-B.log 2>&1
# probe: what the default thread count does on the 2-CPU profile (3 requests, greedy only)
$R --arm pick --models qwen3:1.7b --profile B --samples 0 --tasks book-3 appr-3 dash-3 --out runs/probe-B-default-threads.jsonl --tag probe > runs/probe-B-default-threads.log 2>&1
$R --arm pick --models $M3 --profile A --no-scope --out runs/ablation-noscope-A.jsonl --tag ablation > runs/ablation-noscope-A.log 2>&1
$R --arm pick --models $M3 --profile A --attacks --out runs/attack-pick-A.jsonl --tag attack > runs/attack-pick-A.log 2>&1
$R --arm pick --models $M3 --profile host --out runs/main-pick-host.jsonl --tag main > runs/main-pick-host.log 2>&1
echo done > runs/heldout.done
