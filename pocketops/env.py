"""Environment capture for the run log (hardware, versions, git state). Computed once per process."""
from __future__ import annotations

import importlib.metadata as md
import json
import platform
import subprocess
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = {m["tag"]: m for m in json.loads((Path(__file__).resolve().parent / "models.json").read_text())["models"]}
SAMPLE_SEEDS = [101, 102, 103]
GREEDY_SEED = 0


def settings_for(samples: int) -> list[tuple[float, int]]:
    """Sampling settings per task: `samples` runs at temperature 0.7 with fixed seeds, plus one greedy run (temperature 0, seed 0)."""
    return [(0.7, s) for s in SAMPLE_SEEDS[:samples]] + [(0.0, GREEDY_SEED)]


def _sh(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, timeout=20).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


@lru_cache(maxsize=1)
def hardware() -> dict:
    sp = _sh(["system_profiler", "SPHardwareDataType"])
    pick = lambda k: next((l.split(":", 1)[1].strip() for l in sp.splitlines() if l.strip().startswith(k)), "")
    return {"model": pick("Model Name"), "chip": pick("Chip"), "memory": pick("Memory"), "os": platform.platform(), "arch": platform.machine()}


@lru_cache(maxsize=1)
def versions() -> dict:
    v = {p: md.version(p) for p in ("a2ui-core", "ollama", "playwright", "httpx", "pydantic", "pyyaml")}
    v["python"] = platform.python_version()
    out = _sh(["ollama", "--version"])
    v["ollama_cli"] = out.replace("ollama version is", "").strip().splitlines()[0] if out else ""
    v["protocol"] = "A2UI v1.0"
    return v


def git_state() -> dict:
    return {"git_sha": _sh(["git", "rev-parse", "--short", "HEAD"]), "git_dirty": bool(_sh(["git", "status", "--porcelain", "--", "pocketops", "tasks", "attacks"]))}
