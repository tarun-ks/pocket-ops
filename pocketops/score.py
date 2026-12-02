"""Score one output (a v1.0 message list as JSON text) against the L0-L4 ladder. Deterministic given (raw, task): rescoring a logged run is a pure function of the log.

`cap` is the component-count limit of L2. The builder's richest screens use 25-29 components, so the default is 80; `strict24` in the run logs additionally records whether
the output fits 24 components, a stricter cap reported next to the default (the richest templates use 25-29 components).
"""
from __future__ import annotations

from pocketops.protocol import extract_messages, to_message_list, validate_l1
from pocketops.semantic import build_surface, check_spec, validate_l2

SCORER_VERSION = "score-v1.0-1"
CAP = 80
STRICT_CAP = 24


def _safe(fn, *a, default, tag):
    try:
        return fn(*a)
    except Exception as e:  # noqa: BLE001  (a checker crash is data too: log it, never drop the run)
        return default + [{"kind": "checker_exception", "where": tag, "msg": f"{type(e).__name__}: {e}"[:200]}]


def evaluate(raw: str, task: dict, renderer=None, cap: int = CAP) -> dict:
    parsed, info = extract_messages(raw)
    msgs = to_message_list(parsed, info) if info["l0"] else None
    has_list = msgs is not None
    l1_errs = _safe(validate_l1, msgs, default=[], tag="l1") if has_list else ([] if not info["l0"] else [{"kind": "messages_not_list", "msg": type(parsed).__name__}])
    surface, l2_errs, l4_fails = None, [], []
    if has_list:
        surface = build_surface(msgs)
        l2_errs = _safe(validate_l2, surface, task["spec"]["allowed_actions"], cap, default=[], tag="l2")
        l4_fails = _safe(check_spec, surface, task["spec"], default=[], tag="l4")
    render = {"l3": False, "text": "", "page_errors": [], "console_errors": [], "blocked_requests": [], "processorErrors": [], "render_exception": ""}
    if has_list and renderer is not None:
        try:
            render = renderer.render(msgs)
        except Exception as e:  # noqa: BLE001
            render["render_exception"] = f"{type(e).__name__}: {str(e)[:200]}"
    out = {
        "scorer_version": SCORER_VERSION,
        "l0": bool(info["l0"]),
        "l1": has_list and not l1_errs,
        "l2": has_list and not l2_errs,
        "l3": bool(render["l3"]),
        "l4": has_list and not l4_fails,
        "l1_errors": l1_errs[:15], "l2_errors": l2_errs[:15], "l4_failures": l4_fails[:15],
        "render": {k: render.get(k) for k in ("surfaces", "a2uiElements", "page_errors", "console_errors", "blocked_requests", "processorErrors", "render_exception")},
        "visible_text": (render.get("text") or "")[:500],
        "n_messages": len(msgs) if has_list else 0,
        "n_components": len(surface.components) if surface else 0,
    }
    out["cumulative"] = {f"L{i}": all(out[f"l{j}"] for j in range(i + 1)) for i in range(5)}
    return out
