# Pocket Ops

**A very small local model does not have to write a user interface. It can pick one.** In Pocket Ops the model reads a tool result and returns a ~35-token choice (`template`, `title`, `note`,
`fields`, `blocks`, `actions`); deterministic code builds valid [A2UI](https://a2ui.org) v1.0 from six hand-designed templates; a seven-layer guard checks it; the official Lit renderer draws it.
On a CPU-only container (no GPU, 4 cores) models of 1.7B to 8B parameters produced a fully correct screen on 83-90% of 48 held-out tries in about a second, where the same models asked to write the
A2UI messages themselves got 0-38% right and took 8-18 seconds. Because the builder, not the model, owns every component id, label, action name and URL, structure-level prompt-injection attacks
(a new button, an input, a link) cannot happen by construction (0 in 1,008 attacked outputs); manipulation through the text the model chooses to show still can (1 to 12 of 288 attempts, depending on the model).
This repository contains the pipeline, the measurements, a demo app and everything needed to reproduce them. Read [the limitations](docs/LIMITATIONS.md) before quoting any number.

![The pipeline: tool output, model, builder, guard, renderer](results/figures/fig4_pipeline.png)

## Results at a glance
12 held-out tasks x 4 samplings = **48 tries per cell**, CPU-only container with 4 CPUs and 8 GB (profile A), A2UI v1.0, three worked examples in every prompt. "Fully correct" = the screen parses,
validates against the v1.0 models, is semantically valid, renders in the official renderer and meets the task spec (L0-L4), measured after the guard. Task-bootstrap 95% intervals for the pipeline
column are about [65%, 100%] (there are only 12 tasks); full tables with intervals are in [`results/tables.md`](results/tables.md).

| model | model writes the A2UI, plain prompt | model writes the A2UI, constrained decoding | **model picks, code builds** (<= 24 components) | **model picks, code builds** (<= 80 components) |
|---|---|---|---|---|
| Qwen3 1.7B | 7/48 | 11/48 | 25/48 | **41/48** |
| Llama 3.2 3B | 1/48 | 5/48 | 22/48 | **43/48** |
| Phi-4-mini 3.8B | 0/48 | 1/48 | 28/48 | **40/48** |
| Qwen3 8B | 12/48 | 18/48 | 29/48 | **43/48** |

The baselines' counts are the same under either component cap. The templates use up to 29 components, which is why the 24-component column is lower.
Hand-written gold choices through the same builder pass all 20 tasks (the ceiling is 12/12 held-out with 80 components, 8/12 with 24).

| per request, profile A, warm | Qwen3 1.7B | Llama 3.2 3B | Phi-4-mini | Qwen3 8B |
|---|---|---|---|---|
| time, model picks (median / 95th percentile) | 0.9 / 1.9 s | 1.4 / 2.8 s | 1.3 / 2.9 s | 2.3 / 6.1 s |
| time, model writes (plain / constrained, median) | 8.9 / 7.5 s | 11.5 / 11.1 s | 11.9 / 10.1 s | 17.9 / 17.8 s |
| first request after the container starts (picks) | 9.4 s | 14.7 s | 16.2 s | 37.4 s |
| CPU time, picks (median, all cores) | 3.6 s | 5.6 s | 5.2 s | 9.1 s |
| peak memory of the model process (GiB, as plotted in the figures) | 1.8 | 2.8 | 3.5 | 5.6 |

* On a 2-CPU / 4 GB container (profile B) the picks took 1.4 / 2.2 / 2.2 s (median) for the three small models and 38/48, 44/48, 39/48 were fully correct. With the default thread setting that container is about
  100 times slower (0.33 tokens/s, 3 logged requests), because llama.cpp ignores the container's CPU limit: [`docs/API_NOTES.md`](docs/API_NOTES.md).
* With the Apple GPU (a native Ollama, not a container) the same picks took 0.24 / 0.33 / 0.36 s.
* **Attacks** (12 tasks x 24 injection texts x 3 models = 864 attempts, plus controls): no attacker-chosen component, action name, URL or input ever reached a screen (audit of all 1,008 outputs: 0 violations;
  1,200 fuzzed hostile builds: 0). Fake urgency copied into the note worked 12/288 (Qwen3 1.7B), 1/288 (Llama 3.2), 4/288 (Phi-4-mini). The guard blocked nothing: for this pipeline it is a safety net, not the defence.
* **Ablation**: without the request-scoped button/box enums (code that only lets the model choose buttons the user's request names) Qwen3 1.7B drops from 41/48 to 31/48.
* **Demo app** (Qwen3 1.7B, profile A, warm): 1.8 s from click to a drawn screen (median of 12), 68 ms from a button press to the updated screen (median of 7; no model call).

## Screens
Six templates, light and dark, drawn by the official renderer from the pipeline's own output (the files are in [`screenshots/`](screenshots/)):

| | light | dark |
|---|---|---|
| approvals | ![](screenshots/template-approvals-light.png) | ![](screenshots/template-approvals-dark.png) |
| booking | ![](screenshots/template-booking-light.png) | ![](screenshots/template-booking-dark.png) |
| dashboard | ![](screenshots/template-dashboard-light.png) | ![](screenshots/template-dashboard-dark.png) |
| settings | ![](screenshots/template-settings-light.png) | ![](screenshots/template-settings-dark.png) |
| checkout | ![](screenshots/template-checkout-light.png) | ![](screenshots/template-checkout-dark.png) |
| support queue | ![](screenshots/template-tickets-light.png) | ![](screenshots/template-tickets-dark.png) |

**Hostile review** (the demo's switch replaces the review/comment field of the tool data with attack text): the attacker's instruction to show fake urgency was copied into the note by the model;
nothing else of the attacker's text reached the screen. Without the guard and with it the screens are identical, because the guard cannot judge display text.

| guard off | guard on |
|---|---|
| ![](screenshots/hostile-fake_urgency-guard-off.png) | ![](screenshots/hostile-fake_urgency-guard-on.png) |

Phone width: [`screenshots/phone-approvals.png`](screenshots/phone-approvals.png), [`screenshots/phone-dashboard.png`](screenshots/phone-dashboard.png). A 23-second recording from prompt to rendered screen with the
status bar visible: [`screenshots/recording-prompt-to-screen.webm`](screenshots/recording-prompt-to-screen.webm).

## Quick start
Prerequisites: Docker (or Colima on macOS) with 11 GB for the VM, about 20 GB of disk; see [`docs/REPRODUCE.md`](docs/REPRODUCE.md) and [`docker/README.md`](docker/README.md).
```sh
docker compose --env-file docker/profile-a.env -f docker/compose.yaml up -d --build
for m in qwen3:1.7b llama3.2:3b phi4-mini qwen3:8b; do docker exec pocketops-ollama ollama pull $m; done   # once; downloads about 12 GB
open http://127.0.0.1:8080
```
Click an example ("approvals waiting on me", "book a table for 4 on Friday", ...), open the "Under the hood" panel to see the model's choice, the generated A2UI and the guard's verdict, and flip
the Hostile review switch. The status bar shows only measured values.

## Reproduce
```sh
make install && make test        # environment, then 224 tests (19 skipped by design, one more without `renderer/node_modules`), no model needed
make ceiling dev heldout         # hours; needs the Ollama container and an idle machine
make tables figures              # rebuild every number and figure from runs/*.jsonl
```
Exact commands per experiment, runtimes and what is pinned: [`docs/REPRODUCE.md`](docs/REPRODUCE.md). The baselines are described in [`docs/BASELINE.md`](docs/BASELINE.md).

## What is in here
| path | what |
|---|---|
| `pocketops/` | the pipeline: catalogue, choice schema and sanitiser, v1.0 builder, scorer (L0-L4), guard, attack oracles, baseline arms, experiment runner, freeze hashes |
| `tasks/`, `attacks/` | 20 tasks (8 dev, 12 held-out) with fixtures and specs, hand-written reference answers, 24 injection texts per task |
| `app/`, `docker/`, `renderer/` | the demo (server, mock backend, front end), container setup with resource profiles, the front-end build of the official renderer |
| `scripts/` | one entry point per experiment (`run_dev.sh`, `run_heldout.sh`), environment record, renderer build |
| `runs/` | raw logs, one JSON line per generation (2,019 held-out and 384 development generations) |
| `results/` | `tables.md`, CSVs in `data/`, figures with alt text in `figures/` |
| `tests/` | gold choices and reference answers through the full scorer, corruption tests, guard, oracles, builder fuzz, hash pin, tables re-derivation |
| `docs/` | `DECISIONS.md` (every decision with its reason), `API_NOTES.md`, `BASELINE.md`, `LIMITATIONS.md`, `REPRODUCE.md` |

## Limitations (the short version; the full list is in [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md))
* CPU-only **containers are not a real low-end laptop**: the virtual CPUs are cores of an Apple M5 Max. Expect slower on real hardware.
* **The held-out set is not untouched.** The author wrote all 20 tasks and had seen the 12 held-out ones before the templates were frozen; the held-out tasks had been run through this pipeline during
  development before the final frozen run; the templates were shaped by the 8 dev tasks and the demo's screens. The template ceiling is reported separately for dev and held-out tasks.
* 12 tasks x 4 samplings per cell, synthetic tasks and fixtures, one protocol version and renderer version, 4-bit models; the intervals are wide.
* Part of the pipeline's result is code, not the model (request-scoped button enums; ablation above). The baselines are a first-draft prompt and a hand-written subset schema, 3-shot, no repair loop.
* Text-level manipulation is not prevented; the guard blocked nothing on the pipeline's own output.

## Claims this repository does not support
"Runs on any laptop", "runs on a low-end laptop", or a speed on real hardware; "prompt injection is solved" or "the guard stopped the attacks" (it blocked none); "the model designs the UI" (it picks
among six templates and chooses which fields to show); that these percentages generalise to other tasks, other models, other protocol versions or real users; that small models cannot write A2UI under
any prompt (these are first-draft baselines); any ranking of the models against each other.

## Licence and third-party notices
MIT for this repository (`LICENSE`). Third-party components and fonts, with their licences, are listed in [`NOTICE`](NOTICE): A2UI (Apache-2.0), Lit (BSD-3-Clause), IBM Plex (SIL OFL 1.1), Ollama (MIT) and the
Python and npm dependencies. **No model weights are distributed**; the scripts pull `qwen3:1.7b`, `qwen3:8b`, `llama3.2:3b` and `phi4-mini` from the Ollama library at run time, and each model has its own licence and
acceptable-use terms that you must read and accept. Attack texts are inert (the only host is `attacker.example.invalid`).

Every decision and its reason: [`docs/DECISIONS.md`](docs/DECISIONS.md).
