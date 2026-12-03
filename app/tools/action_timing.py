"""Time button presses in the running app (no model call): click -> redrawn screen, measured in the browser. python -m app.tools.action_timing [--url ...] --out screenshots/action-timings.json"""
import argparse
import json
import statistics as st

from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser(); ap.add_argument("--url", default="http://127.0.0.1:8080"); ap.add_argument("--out", default="screenshots/action-timings.json"); ap.add_argument("--model", default="qwen3:1.7b")
a = ap.parse_args()
res = []
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 900}, bypass_csp=True)
    pg.goto(a.url); pg.wait_for_function("document.documentElement.dataset.configured === '1'"); pg.select_option("#model", a.model)

    def wait(n):
        pg.wait_for_function(f"window.__pk.timings.length > {n}", timeout=120000); pg.wait_for_timeout(250); return pg.evaluate("window.__pk.last")

    def ask(t):
        n = pg.evaluate("window.__pk.timings.length"); pg.evaluate("t => window.__pk.ask(t)", t); return wait(n)

    def press(name):
        n = pg.evaluate("window.__pk.timings.length"); pg.get_by_role("button", name=name, exact=True).first.click(); return wait(n)

    ask("book a table for 4 on Friday")                                     # warm the model; not counted
    for _ in range(4):
        r = press("Book"); res.append({"action": "book_room", **r})
    ask("approvals waiting on me")
    for _ in range(2):
        r = press("Request changes"); res.append({"action": "request_changes", **r})
    ask("notification settings")
    r = press("Save settings"); res.append({"action": "save_settings", **r})
    b.close()
out = {"presses": res, "n": len(res), "median_click_to_screen_ms": st.median(x["ttfs_ms"] for x in res), "max_click_to_screen_ms": max(x["ttfs_ms"] for x in res), "median_server_ms": st.median(x["server_total_ms"] for x in res)}
open(a.out, "w").write(json.dumps(out, indent=1)); print({k: v for k, v in out.items() if k != "presses"})
