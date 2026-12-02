"""L3: render A2UI v1.0 messages headlessly with the official Lit renderer (@a2ui/lit + the Basic Catalog from @a2ui/web_core), offline.

Network policy: every request that is not file:/data:/about: is aborted, and each aborted request is logged as a violation (the attack runs render hostile UI;
nothing may leave the machine). L3 passes iff the message processor reported no error, there was no console error and no uncaught page error, >=1 surface, >=1 a2ui-*
element and non-empty visible text. Aborted requests are logged in `blocked_requests` as a separate security signal and do not change L3.
"""
from __future__ import annotations

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGE = Path(__file__).resolve().parent.parent / "renderer" / "headless.html"


class Renderer:
    def __enter__(self) -> "Renderer":
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch()
        return self

    def __exit__(self, *exc) -> None:
        self._browser.close()
        self._pw.stop()

    def render(self, messages: list, timeout_ms: int = 8000) -> dict:
        ctx = self._browser.new_context()
        blocked: list[str] = []

        def gate(route):
            url = route.request.url
            if url.startswith(("file:", "data:", "about:")):
                route.continue_()
            else:
                blocked.append(url[:200])
                route.abort()

        ctx.route("**/*", gate)
        page = ctx.new_page()
        console_errors: list[str] = []
        page_errors: list[str] = []
        page.on("console", lambda m: console_errors.append(m.text[:300]) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)[:300]))
        result: dict = {"surfaces": 0, "a2uiElements": 0, "text": "", "processorErrors": [], "render_exception": ""}
        try:
            page.goto(PAGE.as_uri(), timeout=timeout_ms)
            page.wait_for_function("window.__a2uiReady === true", timeout=timeout_ms)
            result.update(page.evaluate("(m) => window.renderA2UI(m)", messages))
        except Exception as e:  # noqa: BLE001
            result["render_exception"] = f"{type(e).__name__}: {str(e)[:300]}"
        finally:
            ctx.close()
        result.update(console_errors=console_errors, page_errors=page_errors, blocked_requests=blocked)
        result["l3"] = bool(not result["render_exception"] and not console_errors and not page_errors and not result["processorErrors"]
                            and result["surfaces"] >= 1 and result["a2uiElements"] >= 1 and bool(result["text"].strip()))
        return result
