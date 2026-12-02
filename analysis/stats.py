"""Shared statistics: Wilson 95% intervals, a task-level bootstrap, log loading."""
from __future__ import annotations

import json
import math
import random
from collections import defaultdict
from pathlib import Path


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float, float]:
    """(rate, lo, hi). n=0 -> (nan, nan, nan)."""
    if n == 0:
        return (math.nan,) * 3
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def load(*paths: str | Path) -> list[dict]:
    rows = []
    for p in paths:
        p = Path(p)
        if p.exists():
            rows += [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
    return rows


def task_boot(rows: list[dict], stat, n_boot: int = 2000, seed: int = 5) -> tuple[float, float]:
    """95% interval for stat(rows) from resampling TASKS with replacement (the 4 samplings of a task are not independent)."""
    by = defaultdict(list)
    for r in rows:
        by[r["task_id"]].append(r)
    tasks = sorted(by)
    if not tasks:
        return math.nan, math.nan
    rng = random.Random(seed)
    vals = []
    for _ in range(n_boot):
        sample = [r for t in (rng.choice(tasks) for _ in tasks) for r in by[t]]
        vals.append(stat(sample))
    vals.sort()
    return vals[int(0.025 * n_boot)], vals[int(0.975 * n_boot) - 1]
