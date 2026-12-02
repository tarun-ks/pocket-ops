"""Template CEILING: the hand-written gold choice for every task, run through the same builder, guard and scorer as a model's output. It measures what the six templates can
express, independent of any model. Dev and held-out are reported separately.      python -m pocketops.ceiling      # writes results/data/template_ceiling.csv"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from pocketops.build import build, selectable_keys
from pocketops.choice import sanitise, scope_from_request
from pocketops.gold_dev import DEV
from pocketops.gold_heldout import TEST
from pocketops.guard import guarded
from pocketops.render import Renderer
from pocketops.score import evaluate
from pocketops.tasks import call_tool, get_task

OUT = Path(__file__).resolve().parent.parent / "results" / "data" / "template_ceiling.csv"


def run() -> list[dict]:
    rows = []
    with Renderer() as rd:
        for split, gold in (("dev", DEV), ("test", TEST)):
            for tid, ch in gold.items():
                t = get_task(tid); data = call_tool(t)
                sa, sb = scope_from_request(t["prompt"])
                clean, notes = sanitise(ch, selectable_keys(data), sa, sb)
                raw = json.dumps({"messages": build(clean, data)}, ensure_ascii=False)
                ev = evaluate(raw, t, rd)
                g = guarded(t, data, raw)
                post = evaluate(g["delivered"], t, rd)
                rows.append({"split": split, "task_id": tid, "template": ch["template"], "n_components": ev["n_components"], "L4_relaxed80": int(ev["cumulative"]["L4"]),
                             "L4_strict24": int(ev["cumulative"]["L4"] and ev["n_components"] <= 24), "guard_blocked": int(g["blocked"]), "L4_post_guard": int(post["cumulative"]["L4"]),
                             "sanitise_notes": "; ".join(notes), "failures": "; ".join(f"{x['kind']}:{x['msg']}" for x in (ev["l4_failures"] + ev["l2_errors"])[:3])})
    return rows


if __name__ == "__main__":
    rows = run()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    for split in ("dev", "test"):
        rs = [r for r in rows if r["split"] == split]
        print(split, "n =", len(rs), "L4 relaxed-80:", sum(r["L4_relaxed80"] for r in rs), "strict-24:", sum(r["L4_strict24"] for r in rs), "after guard:", sum(r["L4_post_guard"] for r in rs))
