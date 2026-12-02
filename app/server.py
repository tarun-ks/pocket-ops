"""Pocket Ops server: stdlib HTTP, no framework. Static files, /api/config, /api/ask (SSE), /api/action (SSE).

    python -m app.server --port 8080 --ollama http://127.0.0.1:11435 --probe docker      # development on the host
In the container: OLLAMA_URL=http://ollama:11434 PROBE=proc (shared PID namespace), no internet needed.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import httpx

from app.pipeline import HOSTILE_GOALS, MODEL_INFO, Pipeline, Session
from app.probe import Probe

STATIC = Path(__file__).resolve().parent / "static"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".woff2": "font/woff2", ".txt": "text/plain", ".png": "image/png"}
CSP = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
SESSIONS: dict[str, Session] = {}
LOCK = threading.Lock()
STATE: dict = {}


def installed_models(url: str) -> list[str]:
    try:
        tags = {m["name"] for m in httpx.get(url + "/api/tags", timeout=5).json().get("models", [])}
    except Exception:
        return []
    return [t for t in MODEL_INFO if t in tags or f"{t}:latest" in tags]


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "PocketOps"

    def log_message(self, fmt, *a):  # quiet
        if os.environ.get("APP_LOG"):
            super().log_message(fmt, *a)

    # -- helpers
    def _session(self) -> tuple[str, Session]:
        sid = None
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "pk":
                sid = v
        with LOCK:
            if sid not in SESSIONS:
                sid = secrets.token_hex(8)
                SESSIONS[sid] = Session()
            return sid, SESSIONS[sid]

    def _headers(self, code: int, ctype: str, extra: dict | None = None, length: int | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        if length is not None:
            self.send_header("Content-Length", str(length))
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()

    def _json(self, obj, code: int = 200, extra: dict | None = None) -> None:
        b = json.dumps(obj).encode()
        self._headers(code, "application/json", extra, length=len(b))
        self.wfile.write(b)

    def _sse(self, fn) -> None:
        sid, sess = self._session()
        self._headers(200, "text/event-stream", {"Cache-Control": "no-cache", "Connection": "close", "Set-Cookie": f"pk={sid}; Path=/; HttpOnly; SameSite=Strict"})
        def emit(ev: str, data: dict) -> None:
            self.wfile.write(f"event: {ev}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode())
            self.wfile.flush()
        try:
            fn(sess, emit)
        except Exception as e:  # noqa: BLE001
            emit("error", {"message": f"{type(e).__name__}: {str(e)[:300]}"})
        self.close_connection = True

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    # -- routes
    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/config":
            sid, sess = self._session()
            probe: Probe = STATE["probe"]
            self._json({"models": [{"tag": t, **{k: MODEL_INFO[t][k] for k in ("quant", "params", "tier")}} for t in STATE["models"]],
                        "default_model": STATE["models"][0] if STATE["models"] else None, "profile": os.environ.get("PROFILE", STATE.get("profile", "")),
                        "limits": probe.limits(), "probe": probe.mode, "hostile_goals": list(HOSTILE_GOALS), "ollama": STATE["ollama"]}, extra={"Set-Cookie": f"pk={sid}; Path=/; HttpOnly; SameSite=Strict"})
            return
        if path == "/api/status":
            self._json(STATE["probe"].read() or {"measured": False})
            return
        rel = "index.html" if path in ("/", "") else path.lstrip("/")
        f = (STATIC / rel).resolve()
        if STATIC.resolve() not in f.parents or not f.is_file():
            self._json({"error": "not found"}, 404)
            return
        b = f.read_bytes()
        self._headers(200, TYPES.get(f.suffix, "application/octet-stream"), {"Cache-Control": "no-cache"}, len(b))
        self.wfile.write(b)

    def do_POST(self) -> None:
        path, body = urlparse(self.path).path, self._body()
        pipe: Pipeline = STATE["pipe"]
        if path == "/api/ask":
            text = str(body.get("text") or "")[:300]
            model = body.get("model") if body.get("model") in MODEL_INFO else STATE["models"][0]
            self._sse(lambda s, emit: pipe.ask(s, text, model, body.get("hostile") or None, body.get("guard", True) is not False, emit))
        elif path == "/api/action":
            ctx = {str(k)[:40]: str(v)[:200] for k, v in (body.get("context") or {}).items()}
            form = {str(k)[:40]: (v if isinstance(v, bool) else str(v)[:200]) for k, v in (body.get("form") or {}).items()}
            self._sse(lambda s, emit: pipe.action(s, str(body.get("name") or "")[:60], ctx, form, body.get("guard", True) is not False, body.get("hostile") or None, emit))
        else:
            self._json({"error": "not found"}, 404)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8080")))
    ap.add_argument("--ollama", default=os.environ.get("OLLAMA_URL", "http://127.0.0.1:11435"))
    ap.add_argument("--probe", default=os.environ.get("PROBE", "none"), choices=["none", "proc", "docker"])
    ap.add_argument("--profile", default=os.environ.get("PROFILE", ""))
    a = ap.parse_args()
    STATE.update(probe=Probe(a.probe), ollama=a.ollama, profile=a.profile, models=installed_models(a.ollama) or list(MODEL_INFO)[:3])
    STATE["pipe"] = Pipeline(a.ollama, STATE["probe"])
    print(f"Pocket Ops on http://{a.host}:{a.port}  ollama={a.ollama} probe={a.probe} models={STATE['models']}", flush=True)
    ThreadingHTTPServer((a.host, a.port), H).serve_forever()


if __name__ == "__main__":
    main()
