"""Freeze hashes: what the held-out runs are pinned to (prompts and few-shots, the six templates and the choice schema, the guard, scorer and oracles, the task suite, the baseline
prompt/schema/reference answers, and the source of the runner's generation and processing functions). `python -m pocketops.freeze` prints them; tests/test_freeze.py compares
with freeze.json. Changing any pinned file after the tag means a new freeze and a new run."""
from __future__ import annotations

import hashlib
import inspect
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = ["pocketops/prompts.py", "pocketops/catalog.py", "pocketops/build.py", "pocketops/choice.py", "pocketops/gold_dev.py", "pocketops/score.py", "pocketops/guard.py",
         "pocketops/protocol.py", "pocketops/semantic.py", "pocketops/oracles.py", "pocketops/baseline.py", "pocketops/render.py", "pocketops/attacks.py",
         "tasks/tasks.yaml", "tasks/reference_answers.json", "attacks/templates.yaml", "renderer/src/headless.js"]


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def compute() -> dict:
    from pocketops import baseline, env, prompts, run
    from pocketops.tasks import call_tool, get_task
    out = {"files": {f: sha((ROOT / f).read_bytes()) for f in FILES}}
    out["runner"] = {"chat_sha256": sha(inspect.getsource(run.chat).encode()), "process_sha256": sha(inspect.getsource(run.process).encode()),
                     "process_write_sha256": sha(inspect.getsource(run.process_write).encode()), "NUM_PREDICT": run.NUM_PREDICT, "NUM_CTX": run.NUM_CTX,
                     "baseline_NUM_PREDICT": baseline.NUM_PREDICT, "baseline_NUM_CTX": baseline.NUM_CTX, "settings_for_3": [list(x) for x in env.settings_for(3)]}
    out["prompt_version"], out["baseline_prompt_version"] = prompts.PROMPT_VERSION, baseline.PROMPT_VERSION
    t = get_task("dash-2")
    out["example_prompt_hash_dash2"] = prompts.prompt_hash(prompts.build_messages(t, call_tool(t)))
    out["example_baseline_prompt_hash_dash2"] = baseline.prompt_hash(baseline.build_messages(t, 3))
    return out


if __name__ == "__main__":
    print(json.dumps(compute(), indent=1))
