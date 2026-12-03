# Reproduce everything from scratch

Tested on: Apple M5 Max (18 cores), 36 GB, macOS 27.2.1, Colima 0.10.3 / Lima 2.3.0 (Apple Virtualization.framework VM with 4 vCPUs, 11 GB, 60 GB disk), Docker CLI and engine 29.10.1,
Compose 5.8.1, Python 3.15.2, Node 26.14.0, uv 0.13.12. The exact record of a measurement session is in `docker/record/`.

## What you need
| | |
|---|---|
| Hardware | Apple Silicon Mac or a Linux machine with 4+ cores and 16 GB RAM (the container profiles use 4 CPUs/8 GB and 2 CPUs/4 GB; the Colima VM is given 11 GB) |
| Disk | about 12 GB for the four models (Ollama volume), 7 GB for images, 0.5 GB for `renderer/node_modules` and the Python environment |
| Time | tests 2 min; development checks about 1.5 h; the whole held-out session (all arms, both profiles, ablation, attacks, host profile) about 8-10 h; figures and tables seconds |
| Network | needed once, to install packages and pull the models; the demo itself runs offline |
| Admin rights | not needed (Colima, Lima, the Docker CLI and Compose plugin, uv, Node can be installed under your home directory) |

Containers on macOS run inside a Linux VM and are CPU only: this repository never uses the GPU in a container. The `host` profile (a native Ollama with the Apple GPU) exists only for one
comparison row.

## 1. Environment
```sh
git clone <repository-url> pocket-ops && cd pocket-ops
curl -LsSf https://astral.sh/uv/install.sh | sh                 # or any way to get uv; Python 3.15 is installed by uv
make install                                                    # .venv with requirements.lock + Chromium for Playwright
colima start --runtime docker --vm-type vz --cpu 4 --memory 11 --disk 60      # macOS; on Linux use the system Docker
docker compose --env-file docker/profile-a.env -f docker/compose.yaml up -d ollama
for m in qwen3:1.7b llama3.2:3b phi4-mini qwen3:8b; do docker exec pocketops-ollama ollama pull $m; done
```
Optional: `./scripts/build_renderer.sh` rebuilds `renderer/dist/headless.js` and `app/static/pocketops.js` from `renderer/package-lock.json` (needs node; the built bundles are committed).

## 2. Tests (before any model run)
```sh
make test
```
Gold choices for all 20 tasks, the hand-written reference answers, corruption and mutation tests, the guard, the attack oracles (80 hand-labelled payloads), the builder fuzz test (1,200 hostile
builds), the hash pin of everything frozen, and the demo app's logic. No model is called.

## 3. Experiments
Every experiment writes one JSON line per generation under `runs/` and is resumable.
```sh
make ceiling        # template ceiling (dev and held-out gold choices) -> results/data/template_ceiling.csv
make dev            # 8 dev tasks, all arms (pipeline, pipeline without the request scoping, two baselines)      -> runs/dev-*.jsonl
make heldout        # the held-out session: pipeline on profiles A and B and the host, two baselines, ablation, attacks, Qwen3 8B -> runs/main-*.jsonl, ablation-*, attack-*
make tables figures # results/tables.md, results/data/*.csv, results/figures/*.png
```
Single runs, for example one model on the held-out tasks on profile A:
```sh
python -m pocketops.run --split test --arm pick --models qwen3:1.7b --profile A --out runs/my-run.jsonl --tag mine
python -m pocketops.run --split test --arm write-constrained --models phi4-mini --profile A --out runs/my-baseline.jsonl --tag mine
python -m pocketops.run --split test --arm pick --models qwen3:1.7b --profile A --attacks --out runs/my-attacks.jsonl --tag mine
```
`--profile B` needs `--threads 2` (see docs/API_NOTES.md). The runner recreates the Ollama container for each (profile, model) unless `--no-restart` is given, so cold-start numbers and memory
peaks are clean; use `--no-restart` for quick iterations only.

## 4. The demo app and screenshots
```sh
make app-up                                  # http://127.0.0.1:8080 (Ollama container + the app container)
make screenshots                             # screenshots/, timings.json, a recording (needs the stack up)
make app-down
```
Before taking measurements stop the `app` service: it shares the Ollama container's PID namespace.

## 5. What is pinned
`pocketops/freeze.json` holds the SHA-256 of every file the held-out runs depend on (prompts, templates, scorer, guard, baseline prompt and schema, tasks, attack texts, runner functions);
`tests/test_freeze.py` fails if any changes. Python dependencies are pinned in `requirements.lock`, front-end dependencies in `renderer/package-lock.json`, container images by digest in
`docker/compose.yaml` and `docker/app.Dockerfile`, models by tag with their ids in `docker/record/ollama-models.txt`.
