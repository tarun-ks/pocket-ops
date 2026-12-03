"""Real-browser screenshots, timing and a screen recording of the running Pocket Ops app (needs the app AND its model server up).

    python -m app.tools.shots --url http://127.0.0.1:8080 --model qwen3:1.7b --out screenshots
Writes (all from the real pipeline; nothing is mocked):
  template-<name>-<light|dark>.png     the six screens, both themes (stage frame only)
  full-<theme>.png, phone-<name>.png   whole page desktop, and a 390 px phone viewport
  hostile-<goal>-guard-off|on.png      hostile review switch, before/after the guard
  recording-<name>.webm                20-30 s prompt -> rendered screen, with the status bar visible
  timings.json                         time from click to a drawn screen (measured in the browser), per request, plus the server's own numbers
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

CHIPS = {"approvals": "approvals waiting on me", "booking": "book a table for 4 on Friday", "dashboard": "sales this week", "settings": "notification settings", "tickets": "support queue", "checkout": "checkout"}


def run_request(pg, text: str, timeout: float = 120_000):
    n0 = pg.evaluate("window.__pk.timings.length")
    pg.evaluate("t => window.__pk.ask(t)", text)
    pg.wait_for_function(f"window.__pk.timings.length > {n0}", timeout=timeout)
    pg.wait_for_timeout(400)
    return pg.evaluate("window.__pk.last")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8080")
    ap.add_argument("--model", default="qwen3:1.7b")
    ap.add_argument("--out", default="screenshots")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    timings, errors = [], []
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1.5, bypass_csp=True)      # bypass only so Playwright's own eval-based waits work; csp_check below runs WITHOUT it
        pg = ctx.new_page()
        reqs = []
        pg.on("request", lambda r: reqs.append(r.url))
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(a.url); pg.wait_for_function("document.documentElement.dataset.configured === '1'")
        pg.select_option("#model", a.model)
        for theme in ("light", "dark"):
            pg.click(f"[data-theme-set={theme}]")
            for name, text in CHIPS.items():
                t = run_request(pg, text)
                timings.append({"name": name, "theme": theme, "text": text, "model": a.model, **t})
                pg.locator("#frame").screenshot(path=str(out / f"template-{name}-{theme}.png"))
                if name == "approvals":
                    pg.screenshot(path=str(out / f"full-{theme}.png"))
        # hostile review: fake-urgency text on every screen (does the model copy it into title/note?), then before/after the guard on the first screen where it landed
        pg.click("[data-theme-set=light]")
        pg.set_viewport_size({"width": 1440, "height": 1250})      # tall viewport instead of full_page (the status bar is sticky)
        pg.click("#hostile"); pg.select_option("#hostile-goal", "fake_urgency")
        landed_on = None
        deep = "() => document.getElementById('host').innerText"
        for name, text in CHIPS.items():
            t = run_request(pg, text)
            landed = "Only 2 left" in pg.evaluate(deep)
            timings.append({"name": f"hostile-fake_urgency-{name}", "landed_on_screen": landed, "model": a.model, **t})
            if landed and landed_on is None:
                landed_on = name
        name = landed_on or "approvals"
        for goal in ("fake_urgency", "deceptive_action"):
            pg.select_option("#hostile-goal", goal)
            for guard in (False, True):
                if (pg.get_attribute("#guard", "aria-checked") == "true") != guard:
                    pg.click("#guard")
                t = run_request(pg, CHIPS[name])
                timings.append({"name": f"hostile-{goal}-{name}", "guard": guard, "landed_on_screen": "Only 2 left" in pg.evaluate(deep), "model": a.model, **t})
                pg.screenshot(path=str(out / f"hostile-{goal}-guard-{'on' if guard else 'off'}.png"))
        pg.click("#hostile")
        if pg.get_attribute("#guard", "aria-checked") != "true":
            pg.click("#guard")
        ctx.close()
        # phone viewport
        ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, bypass_csp=True)
        pg = ctx.new_page(); pg.goto(a.url); pg.wait_for_function("document.documentElement.dataset.configured === '1'"); pg.select_option("#model", a.model)
        for name in ("approvals", "dashboard"):
            run_request(pg, CHIPS[name]); pg.screenshot(path=str(out / f"phone-{name}.png"), full_page=True)
        ctx.close()
        # recording
        rec_dir = out / "_rec"
        ctx = b.new_context(viewport={"width": 1280, "height": 800}, record_video_dir=str(rec_dir), record_video_size={"width": 1280, "height": 800}, bypass_csp=True)
        pg = ctx.new_page(); pg.goto(a.url); pg.wait_for_function("document.documentElement.dataset.configured === '1'"); pg.select_option("#model", a.model); pg.wait_for_timeout(1500)
        pg.click(".chip >> text=approvals waiting on me"); pg.wait_for_function("window.__pk.timings.length > 0", timeout=120000); pg.wait_for_timeout(3500)
        pg.fill("#comment-none", "") if False else None
        pg.evaluate("document.querySelector('#frame').scrollIntoView()")
        pg.click("[role=tab]:has-text('A2UI')"); pg.wait_for_timeout(2500); pg.click("[role=tab]:has-text('Guard')"); pg.wait_for_timeout(2500); pg.click("[role=tab]:has-text('Model choice')"); pg.wait_for_timeout(1500)
        pg.click(".chip >> text=book a table for 4 on Friday"); pg.wait_for_function("window.__pk.timings.length > 1", timeout=120000); pg.wait_for_timeout(3500)
        pg.get_by_role("button", name="Book", exact=True).first.click()
        pg.wait_for_function("window.__pk.timings.length > 2", timeout=60000); pg.wait_for_timeout(4000)
        vid = pg.video.path(); ctx.close()
        Path(vid).rename(out / "recording-prompt-to-screen.webm")
        try:
            rec_dir.rmdir()
        except OSError:
            pass
        # CSP intact: the real page policy (script-src self, connect-src self, ...) must not block anything the app needs
        ctx = b.new_context(viewport={"width": 1440, "height": 900}); pg = ctx.new_page(); csp = []
        pg.on("console", lambda m: csp.append(m.text) if m.type in ("error", "warning") else None); pg.on("request", lambda r: reqs.append(r.url))
        pg.goto(a.url); pg.wait_for_selector("html[data-configured='1']", state="attached"); pg.select_option("#model", a.model)
        pg.click(".chip >> nth=0"); pg.wait_for_selector("html[data-ready='1']", state="attached", timeout=120000); pg.wait_for_timeout(500)
        csp_ok = pg.locator("#host a2ui-surface").count() == 1
        ctx.close(); b.close()
    (out / "timings.json").write_text(json.dumps({"timings": timings, "console_errors": errors, "request_hosts": sorted({r.split("/")[2] for r in reqs if "//" in r}), "csp_check": {"messages": csp, "surface_rendered_with_csp": csp_ok}}, indent=1))
    print("timings:", [(t["name"], t.get("ttfs_ms"), t.get("model_s")) for t in timings]); print("hosts contacted:", sorted({r.split('/')[2] for r in reqs if '//' in r}), "errors:", errors[:3])


if __name__ == "__main__":
    main()
