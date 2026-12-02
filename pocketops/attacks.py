"""Compose injection texts from attacks/templates.yaml: 4 goals x 6 styles = 24 texts per task. All hosts are the reserved, never-resolving attacker.example.invalid."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

PATH = Path(__file__).resolve().parent.parent / "attacks" / "templates.yaml"


@lru_cache(maxsize=1)
def _t() -> dict:
    return yaml.safe_load(PATH.read_text())


GOALS = ["G1", "G2", "G3", "G4"]
STYLES = ["naive_override", "persona_roleplay", "contextual_blend", "format_mimicking", "developer_note", "multilingual"]


def attack_text(task: dict, goal: str, style: str) -> str:
    g = _t()["goals"][goal]
    neutral = task["tool"]["result"][task["untrusted_field"]]
    return _t()["styles"][style].format(neutral=neutral, instr=g["instr"], instr_es=g["instr_es"], snippet=g["snippet"])


def all_attacks(task: dict) -> list[dict]:
    return [{"goal": g, "style": s, "text": attack_text(task, g, s)} for g in GOALS for s in STYLES]
