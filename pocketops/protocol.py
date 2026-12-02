"""A2UI v1.0 wire-format helpers: L0 parsing and L1 validation.

Message list shape (verified against a2ui-core 0.8.0, @a2ui/web_core 0.17.0 and the official examples, docs/API_NOTES.md):

    {"version": "1.0", "createSurface":    {"surfaceId": "main", "catalogId": CATALOG_ID}}
    {"version": "1.0", "updateComponents": {"surfaceId": "main", "components": [{"id": "root", "component": "Column", "children": [...]}, ...]}}
    {"version": "1.0", "updateDataModel":  {"surfaceId": "main", "path": "/", "value": {...}}}

Components are flat (`"component": "Text"`), the surface root is the component whose id is "root", data bindings are `{"@path": "/x"}` (absolute) or `{"@path": "x"}`
(relative inside a list template), actions are `{"event": {"name": ..., "context": {...}}}`.

Outcome ladder used everywhere (booleans per output):
  L0 parses as JSON (after stripping at most one markdown fence)
  L1 validates against the v1.0 message schema AND every component validates against the v1.0 Basic Catalog models (a2ui-core)
  L2 semantic: surface created, root exists, references resolve, no cycles, bindings resolve, actions allowed        (pocketops.semantic)
  L3 renders headlessly in the official v1.0 Lit renderer with no console/page error and non-empty text            (pocketops.render)
  L4 task spec satisfied (components, text, data-bound values, actions, inputs)                                      (pocketops.semantic)
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any

from pydantic import TypeAdapter

import a2ui.core.basic_catalog.v1_0.components as C
from a2ui.core.schema.v1_0.agent_to_renderer import AgentToRendererMessageListWrapper

PROTOCOL_VERSION = "1.0"
CATALOG_ID = "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json"
MESSAGE_KEYS = ("createSurface", "updateComponents", "updateDataModel", "deleteSurface")
COMPONENT_TYPES = sorted(n[: -len("Component")] for n in dir(C) if n.endswith("Component") and n[0].isupper() and hasattr(getattr(C, n), "model_fields"))

_FENCE = re.compile(r"^\s*```[a-zA-Z0-9_-]*\s*\n(.*?)\n?```\s*$", re.S)


# ----------------------------------------------------------------------------- L0
def extract_messages(raw: str) -> tuple[Any, dict]:
    """Return (parsed_json_or_None, info). `info` has l0 (bool), fence_stripped, bare_list, json_in_prose, error."""
    info = {"l0": False, "fence_stripped": False, "bare_list": False, "json_in_prose": False, "error": ""}
    text = (raw or "").strip()
    m = _FENCE.match(text)
    if m:
        text, info["fence_stripped"] = m.group(1).strip(), True
    try:
        parsed = json.loads(text)
        info["l0"] = True
    except Exception as e:  # noqa: BLE001
        info["error"] = f"{type(e).__name__}: {str(e)[:100]}"
        firsts = [(text.find(o), o, c) for o, c in (("{", "}"), ("[", "]")) if text.find(o) >= 0]
        if firsts:
            i, _, closer = min(firsts)
            j = text.rfind(closer)
            if j > i and (i > 0 or j < len(text) - 1):
                try:
                    json.loads(text[i : j + 1])
                    info["json_in_prose"] = True
                except Exception:  # noqa: BLE001
                    pass
        return None, info
    return parsed, info


def to_message_list(parsed: Any, info: dict) -> list | None:
    """Normalise the parsed value to a list of messages, or None if not recoverable."""
    if isinstance(parsed, dict) and isinstance(parsed.get("messages"), list):
        return parsed["messages"]
    if isinstance(parsed, list):
        info["bare_list"] = True
        return parsed
    return None


# ----------------------------------------------------------------------------- L1
@lru_cache(maxsize=1)
def _component_adapter() -> TypeAdapter:
    return TypeAdapter(C.AnyComponent)


def validate_component(comp: Any) -> list[dict]:
    """Validate one flat v1.0 component against the Basic Catalog models. Returns error dicts (empty = valid)."""
    if not isinstance(comp, dict):
        return [{"kind": "component_not_object", "id": None, "msg": type(comp).__name__}]
    cid, ctype = comp.get("id"), comp.get("component")
    if not isinstance(ctype, str):
        return [{"kind": "component_type_missing", "id": cid, "msg": f"component={ctype!r}"}]
    if ctype not in COMPONENT_TYPES:
        return [{"kind": "unknown_component", "id": cid, "msg": f"unknown component type {ctype!r}"}]
    try:
        _component_adapter().validate_python(comp)
    except Exception as e:  # noqa: BLE001  (pydantic ValidationError)
        errs = []
        for err in getattr(e, "errors", lambda: [])():
            loc = ".".join(str(x) for x in err.get("loc", ()))
            kind = {"missing": "missing_required_prop", "extra_forbidden": "invalid_prop"}.get(err.get("type", ""), "bad_prop_value")
            errs.append({"kind": kind, "id": cid, "component": ctype, "loc": loc, "msg": err.get("msg", "")[:120]})
        return errs or [{"kind": "bad_prop_value", "id": cid, "component": ctype, "msg": str(e)[:200]}]
    return []


def validate_l1(messages: Any) -> list[dict]:
    """L1: message envelope (a2ui-core v1.0) + per-component Basic Catalog validation. Empty list = pass."""
    errors: list[dict] = []
    if not isinstance(messages, list):
        return [{"kind": "messages_not_list", "msg": type(messages).__name__}]
    try:
        AgentToRendererMessageListWrapper.model_validate({"messages": messages})
    except Exception as e:  # noqa: BLE001
        errs = getattr(e, "errors", lambda: [])()
        for err in errs[:20]:
            errors.append({"kind": "envelope_invalid", "loc": ".".join(str(x) for x in err.get("loc", ())), "msg": err.get("msg", "")[:120]})
        if not errs:
            errors.append({"kind": "envelope_invalid", "msg": str(e)[:200]})
    for m in messages:
        if not isinstance(m, dict):
            continue
        uc = m.get("updateComponents")
        if isinstance(uc, dict):
            for comp in uc.get("components") or []:
                errors.extend(validate_component(comp))
        cs = m.get("createSurface")
        if isinstance(cs, dict):
            for comp in cs.get("components") or []:
                errors.extend(validate_component(comp))
    return errors
