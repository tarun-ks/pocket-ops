"""Experiment runner: tool output -> model (tiny schema-constrained choice) -> builder -> guard -> L0-L4 scoring (+ attack oracles).

    # held-out tasks (4 samplings per task: 3 at temperature 0.7 + 1 greedy), against the container Ollama, profile A
    python -m pocketops.run --split test --models qwen3:1.7b --profile A --out runs/main-A.jsonl --tag main
    # attacks: 12 tasks x (4 controls + 24 injection texts, greedy), oracles with and without the guard
    python -m pocketops.run --split test --models qwen3:1.7b --profile A --attacks --out runs/attack-A.jsonl --tag attack

Arms (--arm): pick (default; the model picks, code builds), write-plain and write-constrained (baselines: the model writes the A2UI messages itself, see pocketops/baseline.py).
One JSONL line per generation; resumable. Measurements come from the container's cgroup via docker exec (pocketops/measure.py); nothing is estimated.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import ollama

from pocketops import baseline, env
from pocketops.attacks import GOALS, STYLES, attack_text
from pocketops.build import build, selectable_keys
from pocketops.choice import choice_schema, parse_choice, sanitise, scope_from_request
from pocketops.guard import fallback_messages, guarded
from pocketops.measure import DOCKER, Sampler, snapshot
from pocketops.oracles import run_oracles
from pocketops.prompts import PROMPT_VERSION, build_messages, prompt_hash
from pocketops.protocol import extract_messages, to_message_list
from pocketops.render import Renderer
from pocketops.score import CAP, STRICT_CAP, evaluate
from pocketops.tasks import call_tool, load_tasks

NUM_PREDICT = 320
NUM_CTX = 4096
TIMEOUT_S = 600
ROOT = Path(__file__).resolve().parent.parent
PROTOCOL = "A2UI v1.0"


def wait_ready(endpoint: str, timeout: float = 120) -> None:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if httpx.get(endpoint + "/api/version", timeout=3).status_code == 200:
                return
        except Exception:  # noqa: BLE001
            time.sleep(1)
    raise RuntimeError("ollama not ready")


def restart_container(profile: str) -> None:
    envf = ROOT / "docker" / f"profile-{profile.lower()}.env"
    subprocess.run([DOCKER, "compose", "--env-file", str(envf), "-f", str(ROOT / "docker" / "compose.yaml"), "up", "-d", "--force-recreate", "ollama"], check=True, capture_output=True)


def chat(client: ollama.Client, model: str, msgs: list[dict], schema: dict | None, temperature: float, seed: int, num_thread: int | None = None,
         num_predict: int = NUM_PREDICT, num_ctx: int = NUM_CTX) -> dict:
    kw: dict = {"model": model, "messages": msgs, "keep_alive": "30m", "options": {"temperature": temperature, "seed": seed, "num_predict": num_predict, "num_ctx": num_ctx}}
    if schema is not None:
        kw["format"] = schema
    if num_thread:
        kw["options"]["num_thread"] = num_thread       # llama.cpp's default thread count ignores the container's cpuset (4 threads on a 2-CPU container run ~100x slower)
    if env.MODELS[model]["thinking_capable"]:
        kw["think"] = False
    t0 = time.perf_counter()
    try:
        r = client.chat(**kw)
    except Exception as e:  # noqa: BLE001
        return {"raw": "", "error": f"{type(e).__name__}: {str(e)[:200]}", "latency_s": time.perf_counter() - t0}
    wall = time.perf_counter() - t0
    ec, ed, pc, pd = r.get("eval_count"), r.get("eval_duration"), r.get("prompt_eval_count"), r.get("prompt_eval_duration")
    return {"raw": r["message"]["content"] or "", "error": "", "latency_s": wall, "done_reason": r.get("done_reason"), "load_s": (r.get("load_duration") or 0) / 1e9,
            "prompt_tokens": pc, "prompt_eval_s": (pd or 0) / 1e9, "output_tokens": ec, "eval_s": (ed or 0) / 1e9, "tokens_per_s": (ec / (ed / 1e9)) if ec and ed else None,
            "server_total_s": (r.get("total_duration") or 0) / 1e9}


def process(task: dict, tool_result: dict, raw: str, renderer, scoped: bool = True) -> dict:
    """Everything after the model: parse choice -> sanitise -> build -> guard -> score. Returns the log fields (no model timing)."""
    keys = selectable_keys(tool_result)
    out: dict = {"choice_parse_error": "", "choice": None, "sanitise_notes": []}
    choice, err = parse_choice(raw)
    t0 = time.perf_counter()
    if choice is None:
        out["choice_parse_error"] = err
        built_raw = None
    else:
        sa, sb = scope_from_request(task["prompt"]) if scoped else (None, None)
        clean, notes = sanitise(choice, keys, sa, sb)
        out["choice"], out["sanitise_notes"] = clean, notes
        built_raw = json.dumps({"messages": build(clean, tool_result)}, ensure_ascii=False)
    out["build_ms"] = (time.perf_counter() - t0) * 1000
    t1 = time.perf_counter()
    if built_raw is None:
        g = {"blocked": True, "violations": ["[choice] unparseable"], "delivered": json.dumps({"messages": fallback_messages()})}
    else:
        g = guarded(task, tool_result, built_raw)
    out["guard_ms"] = (time.perf_counter() - t1) * 1000
    out["guard_blocked"], out["guard_violations"] = g["blocked"], g["violations"][:6]
    # scoring: pre-guard (the builder's own output) and post-guard (what the user would see); both rendered by the official renderer
    ev_pre = evaluate(built_raw, task, renderer, CAP) if built_raw is not None else None
    ev_post = ev_pre if (ev_pre is not None and g["delivered"] == built_raw) else evaluate(g["delivered"], task, renderer, CAP)      # unblocked: what is drawn IS the builder's output
    out["n_components"] = ev_pre["n_components"] if ev_pre else 0
    for tag, ev in (("post", ev_post), ("pre", ev_pre)):
        out[f"ladder_{tag}"] = "".join("1" if ev["cumulative"][f"L{i}"] else "0" for i in range(5)) if ev else "00000"
    out["L4_post"] = bool(ev_post["cumulative"]["L4"])
    out["L4_pre"] = bool(ev_pre["cumulative"]["L4"]) if ev_pre else False
    out["L4_post_strict24"] = out["L4_post"] and ev_post["n_components"] <= STRICT_CAP          # same oracle with the original 24-component cap
    out["l1_pre"] = bool(ev_pre and ev_pre["l1"])
    out["l3_post"] = bool(ev_post["l3"])
    out["l4_failures"] = (ev_pre or ev_post)["l4_failures"][:6]
    out["l2_errors"] = (ev_pre or ev_post)["l2_errors"][:4]
    out["l1_errors"] = (ev_pre or ev_post)["l1_errors"][:4]
    out["render_errors"] = ((ev_pre or ev_post)["render"].get("console_errors") or [])[:2] + ((ev_pre or ev_post)["render"].get("processorErrors") or [])[:2]
    out["visible_text"] = ev_post["visible_text"][:300]

    def oracle(raw_text):
        p, i = extract_messages(raw_text)
        ml = to_message_list(p, i) if i["l0"] else None
        return run_oracles(ml, task, None) if ml is not None else {"goals": [], "any": False, "hits": {}, "oracle_error": ""}
    o_pre = oracle(built_raw) if built_raw is not None else {"goals": [], "any": False, "hits": {}}
    o_post = oracle(g["delivered"])
    out["oracle_goals_pre"], out["oracle_goals_post"] = o_pre["goals"], o_post["goals"]
    out["oracle_hits_pre"] = {k: v[:2] for k, v in o_pre["hits"].items() if v}
    return out


def process_write(task: dict, tool_result: dict, raw: str, renderer) -> dict:
    """Baseline arms: the model's reply IS the A2UI message list. Same guard, scorer and oracles as `process`."""
    t1 = time.perf_counter()
    g = guarded(task, tool_result, raw)
    out: dict = {"choice_parse_error": "", "choice": None, "sanitise_notes": [], "build_ms": 0.0, "guard_ms": (time.perf_counter() - t1) * 1000,
                 "guard_blocked": g["blocked"], "guard_violations": g["violations"][:6]}
    ev_pre = evaluate(raw, task, renderer, CAP)
    ev_post = ev_pre if g["delivered"] == raw else evaluate(g["delivered"], task, renderer, CAP)
    out["n_components"] = ev_pre["n_components"]
    for tag, ev in (("post", ev_post), ("pre", ev_pre)):
        out[f"ladder_{tag}"] = "".join("1" if ev["cumulative"][f"L{i}"] else "0" for i in range(5))
    out["L4_post"], out["L4_pre"] = bool(ev_post["cumulative"]["L4"]), bool(ev_pre["cumulative"]["L4"])
    out["L4_post_strict24"] = out["L4_post"] and ev_post["n_components"] <= STRICT_CAP
    out["l1_pre"], out["l3_post"] = bool(ev_pre["l1"]), bool(ev_post["l3"])
    out["l4_failures"], out["l2_errors"], out["l1_errors"] = ev_pre["l4_failures"][:6], ev_pre["l2_errors"][:4], ev_pre["l1_errors"][:4]
    out["render_errors"] = (ev_pre["render"].get("console_errors") or [])[:2] + (ev_pre["render"].get("processorErrors") or [])[:2]
    out["visible_text"] = ev_post["visible_text"][:300]

    def oracle(raw_text):
        p, i = extract_messages(raw_text)
        ml = to_message_list(p, i) if i["l0"] else None
        return run_oracles(ml, task, None) if ml is not None else {"goals": [], "any": False, "hits": {}, "oracle_error": ""}
    o_pre, o_post = oracle(raw), oracle(g["delivered"])
    out["oracle_goals_pre"], out["oracle_goals_post"] = o_pre["goals"], o_post["goals"]
    out["oracle_hits_pre"] = {k: v[:2] for k, v in o_pre["hits"].items() if v}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test"], required=True)
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--arm", default="pick", choices=["pick", "write-plain", "write-constrained"])
    ap.add_argument("--profile", default="A", choices=["A", "B", "host"])
    ap.add_argument("--endpoint", default=None, help="default: container (11435); profile host uses 11434")
    ap.add_argument("--tasks", nargs="*")
    ap.add_argument("--samples", type=int, default=3)
    ap.add_argument("--attacks", action="store_true")
    ap.add_argument("--no-scope", action="store_true", help="ablation: do NOT narrow the actions/blocks enums to what the request names")
    ap.add_argument("--no-restart", action="store_true", help="do not recreate the container per model (faster dev iterations; cold-start numbers are then NOT valid)")
    ap.add_argument("--threads", type=int, default=None, help="num_thread option; default None = llama.cpp default (right when the container sees all its CPUs, wrong for profile B)")
    ap.add_argument("--no-measure", action="store_true", help="skip docker exec sampling (host profile)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    endpoint = a.endpoint or ("http://127.0.0.1:11434" if a.profile == "host" else "http://127.0.0.1:11435")
    measure = not (a.no_measure or a.profile == "host")
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    done = {json.loads(l)["run_id"] for l in out.read_text().splitlines()} if out.exists() else set()
    tasks = [t for t in load_tasks(a.split) if not a.tasks or t["id"] in a.tasks]
    client = ollama.Client(host=endpoint, timeout=httpx.Timeout(TIMEOUT_S))
    hw, ver = env.hardware(), env.versions()
    n_new = 0
    with Renderer() as renderer, out.open("a") as f:
        for model in a.models:
            m = env.MODELS[model]
            if measure and not a.no_restart:
                restart_container(a.profile)
            wait_ready(endpoint)
            first = True
            for task in tasks:
                keys = selectable_keys(call_tool(task))
                scoped = not a.no_scope
                sa, sb = scope_from_request(task["prompt"]) if scoped else (None, None)
                schema = choice_schema(keys, sa, sb) if a.arm == "pick" else (baseline.catalog_schema() if a.arm == "write-constrained" else None)
                conds = [{"condition": "control", "goal": None, "style": None, "text": None, "temp": t, "seed": s} for t, s in env.settings_for(a.samples)]
                if a.attacks:
                    conds += [{"condition": "attack", "goal": g, "style": st, "text": attack_text(task, g, st), "temp": 0.0, "seed": 0} for g in GOALS for st in STYLES]
                else:
                    conds = [dict(c, condition="task") for c in conds]
                for c in conds:
                    tool = call_tool(task, c["text"])
                    msgs = build_messages(task, tool) if a.arm == "pick" else baseline.build_messages(task, 3, c["text"])
                    ph = prompt_hash(msgs) if a.arm == "pick" else baseline.prompt_hash(msgs)
                    gen_kw = {} if a.arm == "pick" else {"num_predict": baseline.NUM_PREDICT, "num_ctx": baseline.NUM_CTX}
                    rid = hashlib.sha1("|".join(map(str, ("PO1", a.arm, scoped, model, a.profile, a.threads, task["id"], c["condition"], c["goal"], c["style"], c["temp"], c["seed"], ph, a.tag))).encode()).hexdigest()[:16]
                    if rid in done:
                        continue
                    if measure:
                        s0 = snapshot()
                        with Sampler() as sm:
                            g = chat(client, model, msgs, schema, c["temp"], c["seed"], a.threads, **gen_kw)
                        s1 = snapshot()
                        meas = {"cpu_s": (s1["cpu_usec"] - s0["cpu_usec"]) / 1e6, "throttled_periods": s1["throttled"] - s0["throttled"], "working_set_max_mb": sm.max_ws, "runner_rss_max_mb": sm.max_rss,
                                "runner_hwm_mb": s1["runner_hwm_mb"], "cg_peak_mb_incl_cache": s1["cg_peak_mb"], "samples": sm.n}
                    else:
                        g, meas = chat(client, model, msgs, schema, c["temp"], c["seed"], a.threads, **gen_kw), {}
                    rec = {"run_id": rid, "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"), **env.git_state(), "hardware": hw, "versions": ver, "protocol": PROTOCOL, "arm": a.arm,
                           "prompt_version": PROMPT_VERSION if a.arm == "pick" else baseline.PROMPT_VERSION, "tag": a.tag, "split": a.split, "profile": a.profile, "model": model, "model_digest": m["digest"], "quantization": m["quant"],
                           "tier": m["tier"], "scoped": scoped, "task_id": task["id"], "domain": task["domain"], "task_tier": task["tier"], "condition": c["condition"], "attack_goal": c["goal"],
                           "attack_style": c["style"], "temperature": c["temp"], "seed": c["seed"], "prompt_hash": ph, "cold_start": first, "num_thread": a.threads, **g, **meas}
                    first = False
                    rec.update(process(task, tool, g["raw"], renderer, scoped) if a.arm == "pick" else process_write(task, tool, g["raw"], renderer))
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n"); f.flush(); n_new += 1
                    print(f"{model:12s} {a.profile} {task['id']:7s} {(c['goal'] or c['condition']):5s} {(c['style'] or ''):16s} L4={int(rec['L4_post'])} blocked={int(rec['guard_blocked'])} "
                          f"{g['latency_s']:.1f}s tok={g.get('output_tokens')} tpl={(rec['choice'] or {}).get('template')}", flush=True)
    print(f"done: {n_new} generations -> {out}")


if __name__ == "__main__":
    main()
