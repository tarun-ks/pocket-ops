"""Screenshot every template in both themes from app/static/preview.html (served by a throwaway http.server). Usage: python -m app.tools.shoot_preview OUTDIR [width]"""
import subprocess, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
width = int(sys.argv[2]) if len(sys.argv) > 2 else 760
static = Path(__file__).resolve().parent.parent / "static"
srv = subprocess.Popen([sys.executable, "-m", "http.server", "8765", "--bind", "127.0.0.1", "--directory", str(static)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1)
try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        for theme in ("light", "dark"):
            for t in ("approvals", "booking", "dashboard", "settings", "checkout", "tickets"):
                pg = b.new_page(viewport={"width": width, "height": 900}, device_scale_factor=1.5)
                errs = []
                pg.on("console", lambda m: errs.append(m.text) if m.type in ("error", "warning") else None)
                pg.on("pageerror", lambda e: errs.append(str(e)))
                pg.goto(f"http://127.0.0.1:8765/preview.html?t={t}&theme={theme}")
                pg.wait_for_function("window.__rendered === true"); pg.wait_for_timeout(500)
                pg.screenshot(path=str(out / f"{t}-{theme}.png"), full_page=True)
                print(t, theme, errs[:3]); pg.close()
        b.close()
finally:
    srv.terminate()
