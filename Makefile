# One entry point per step. See docs/REPRODUCE.md for prerequisites (Python 3.15, node for the front-end build, Docker/Colima for the container runs).
PY ?= .venv/bin/python

install:                 # Python environment (uv) and the headless browser
	uv venv --python 3.15 .venv && uv pip install --python .venv/bin/python -r requirements.lock && .venv/bin/python -m playwright install chromium

renderer:                # rebuild the committed bundles from renderer/package-lock.json (needs node)
	./scripts/build_renderer.sh

test:                    # unit and integration tests (no model needed; uses headless Chromium)
	$(PY) -m pytest

ceiling:                 # what the six templates can express, from hand-written gold choices
	$(PY) -m pocketops.ceiling

dev:                     # development checks on the 8 dev tasks (needs the Ollama container with the models)
	./scripts/run_dev.sh

heldout:                 # the full held-out session (hours; needs an idle machine and the Ollama container)
	./scripts/run_heldout.sh

tables:                  # tables and CSVs from runs/*.jsonl
	$(PY) -m analysis.tables

figures:                 # figures from the tables
	$(PY) -m analysis.figures

app-up:                  # Ollama (profile A) + the demo at http://127.0.0.1:8080
	docker compose --env-file docker/profile-a.env -f docker/compose.yaml up -d --build

app-down:
	docker compose --env-file docker/profile-a.env -f docker/compose.yaml down

screenshots:             # screenshots, timings and a recording of the running app
	$(PY) -m app.tools.shots --url http://127.0.0.1:8080 --model qwen3:1.7b --out screenshots

.PHONY: install renderer test ceiling dev heldout tables figures app-up app-down screenshots
