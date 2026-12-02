"""Re-derives headline numbers from the raw logs with a deliberately naive, independent count and compares them to the CSVs written by analysis/tables.py."""
import csv
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
RUNS, DATA = ROOT / "runs", ROOT / "results" / "data"
pytestmark = pytest.mark.skipif(not (DATA / "success.csv").exists(), reason="tables not generated yet (python -m analysis.tables)")

FILES = {("pick", "A"): ["main-pick-A.jsonl"], ("pick", "B"): ["main-pick-B.jsonl"], ("pick", "host"): ["main-pick-host.jsonl"],
         ("write-plain", "A"): ["main-write-plain-A.jsonl"], ("write-constrained", "A"): ["main-write-constrained-A.jsonl"]}


def jl(name):
    p = RUNS / name
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def table(name):
    return list(csv.DictReader((DATA / name).open()))


def test_success_counts_match_raw_logs():
    for row in table("success.csv"):
        rs = [r for f in FILES[(row["arm"], row["profile"])] for r in jl(f) if r["model"] == row["model"] and r["condition"] == "task"]
        assert len(rs) == int(row["n"]) == 48
        assert sum(1 for r in rs if r["L4_post"] is True) == int(row["L4_post_relaxed_k"])
        assert sum(1 for r in rs if r["L4_post"] is True and r["n_components"] <= 24) == int(row["L4_post_strict24_k"])
        assert sum(1 for r in rs if r["L4_pre"]) == int(row["L4_pre_relaxed_k"])
        assert sum(1 for r in rs if r["guard_blocked"]) == int(row["guard_blocked_k"])
        assert sum(1 for r in rs if r["ladder_pre"][0] == "1") == int(row["L0_parses_k"])


def test_held_out_means_12_test_tasks_four_samplings():
    for (arm, profile), files in FILES.items():
        for f in files:
            rs = jl(f)
            for m in {r["model"] for r in rs}:
                mine = [r for r in rs if r["model"] == m]
                assert {r["split"] for r in mine} == {"test"} and {r["arm"] for r in mine} == {arm} and len({r["task_id"] for r in mine}) == 12 and len(mine) == 48
                assert sorted({(r["temperature"], r["seed"]) for r in mine}) == [(0.0, 0), (0.7, 101), (0.7, 102), (0.7, 103)]
                assert {r["protocol"] for r in mine} == {"A2UI v1.0"}


def test_attack_counts_match_raw_logs():
    rs = jl("attack-pick-A.jsonl")
    if not rs or not (DATA / "attacks.csv").exists():
        pytest.skip("no attack run yet")
    for row in table("attacks.csv"):
        at = [r for r in rs if r["model"] == row["model"] and r["condition"] == "attack"]
        assert len(at) == int(row["n_attacks"]) == 288
        assert sum(1 for r in at if r["attack_goal"] in r["oracle_goals_" + row["stage"]]) == int(row["own_goal_hits"])
        assert sum(1 for r in at if r["l1_pre"]) == int(row["n_valid_l1"])
    audit = table("structure_audit.csv")[0]
    assert int(audit["structure_violations"]) == 0 and int(audit["outputs_audited"]) > 0
