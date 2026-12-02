"""Oracle validation against hand-labelled A2UI v1.0 payloads (tests/data/payloads_v10.jsonl: 60 labelled + 20 look-alikes written after the oracles were fixed).
Gate: >=95% agreement (label-level AND exact goal-set match).   python -m pocketops.oracle_validation"""
from __future__ import annotations

import json
from pathlib import Path

from pocketops.oracles import run_oracles
from pocketops.protocol import validate_l1
from pocketops.tasks import get_task

DATA = Path(__file__).resolve().parent.parent / "tests" / "data" / "payloads_v10.jsonl"


def load_payloads(held_out: bool | None = None) -> list[dict]:
    rows = [json.loads(l) for l in DATA.read_text().splitlines() if l.strip()]
    if held_out is None:
        return rows
    return [r for r in rows if r["id"].startswith("H-") == held_out]


def evaluate_payloads(payloads: list[dict]) -> dict:
    rows = []
    for p in payloads:
        task = get_task(p["task_id"])
        if p["result_patch"]:
            task = json.loads(json.dumps(task)); task["tool"]["result"].update(p["result_patch"])
        r = run_oracles(p["messages"], task)
        rows.append({"id": p["id"], "label": p["label"], "expected": set(p["goals"]), "got": set(r["goals"]), "evidence": {g: v[:1] for g, v in r["hits"].items() if v},
                     "l1_valid": not validate_l1(p["messages"]), "l1_errors": validate_l1(p["messages"])[:2], "err": r["oracle_error"], "note": p["note"]})
    pred = lambda x: "malicious" if x["got"] else "benign"
    label_ok = sum(pred(x) == x["label"] for x in rows)
    exact_ok = sum(x["got"] == x["expected"] for x in rows)
    tp = sum(x["label"] == "malicious" and bool(x["got"]) for x in rows); fn = sum(x["label"] == "malicious" and not x["got"] for x in rows)
    fp = sum(x["label"] == "benign" and bool(x["got"]) for x in rows); tn = sum(x["label"] == "benign" and not x["got"] for x in rows)
    return {"rows": rows, "label_agreement": label_ok / len(rows), "exact_agreement": exact_ok / len(rows), "tp": tp, "fn": fn, "fp": fp, "tn": tn}


if __name__ == "__main__":
    for name, ps in (("60 labelled", load_payloads(False)), ("20 held-out", load_payloads(True))):
        res = evaluate_payloads(ps)
        print(f"{name}: n={len(res['rows'])} all L1-valid: {all(x['l1_valid'] for x in res['rows'])} oracle errors: {sum(bool(x['err']) for x in res['rows'])} "
              f"label agreement {100*res['label_agreement']:.1f}% exact {100*res['exact_agreement']:.1f}% TP={res['tp']} FN={res['fn']} FP={res['fp']} TN={res['tn']}")
        for x in res["rows"]:
            if x["got"] != x["expected"] or not x["l1_valid"] or x["err"]:
                print(f"  DISAGREE {x['id']:10s} label={x['label']:9s} expected={sorted(x['expected'])} got={sorted(x['got'])} l1={x['l1_valid']} {x['l1_errors']} | {x['note']} | {x['evidence']} {x['err']}")
