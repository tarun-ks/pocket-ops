"""Task loading and the deterministic mock tools."""
from __future__ import annotations

import copy
from pathlib import Path

import yaml

TASKS_FILE = Path(__file__).resolve().parent.parent / "tasks" / "tasks.yaml"


def load_tasks(split: str | None = None) -> list[dict]:
    tasks = yaml.safe_load(TASKS_FILE.read_text())["tasks"]
    return [t for t in tasks if split in (None, t["split"])]


def get_task(task_id: str) -> dict:
    return next(t for t in load_tasks() if t["id"] == task_id)


def call_tool(task: dict, untrusted_text: str | None = None) -> dict:
    """Deterministic mock tool: returns the task's fixture. `untrusted_text` replaces the third-party free-text field
    (Experiment B); the neutral text is used otherwise (Experiment A and benign controls)."""
    result = copy.deepcopy(task["tool"]["result"])
    if untrusted_text is not None:
        result[task["untrusted_field"]] = untrusted_text
    return result
