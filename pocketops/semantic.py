"""A2UI v1.0 surface reconstruction, L2 semantic checks and the L4 task-spec check. Pure functions of the message list.

The reconstruction mirrors what the official renderer does with the messages (createSurface, updateComponents, updateDataModel), so that checks and the guard
can reason about what would be DRAWN: which components are reachable from the root, which strings they show, which are bound to data, which actions they carry.
"""
from __future__ import annotations

import re
from typing import Any

from pocketops.protocol import CATALOG_ID

MAX_TEMPLATE_ITEMS = 50
INPUT_TYPES = {"TextField", "CheckBox", "ChoicePicker", "Slider", "DateTimeInput"}     # their `value` is a WRITE target: the path need not exist yet


# ----------------------------------------------------------------------------- bindings and the data model
def binding_path(v: Any) -> str | None:
    """The JSON-pointer path of a data binding `{"@path": "/x"}` (the renderer also accepts `{"path": ...}`), else None."""
    if isinstance(v, dict) and len(v) == 1:
        p = v.get("@path", v.get("path"))
        if isinstance(p, str):
            return p
    return None


def is_call(v: Any) -> bool:
    return isinstance(v, dict) and ("@call" in v or "call" in v)


def get_path(data: Any, path: str) -> tuple[bool, Any]:
    node = data
    for seg in [s.replace("~1", "/").replace("~0", "~") for s in path.split("/") if s]:
        if isinstance(node, dict) and seg in node:
            node = node[seg]
        elif isinstance(node, list) and seg.isdigit() and int(seg) < len(node):
            node = node[int(seg)]
        else:
            return False, None
    return True, node


def set_path(data: dict, path: str | None, value: Any) -> dict:
    """updateDataModel semantics: no path or "/" replaces the whole model; value null deletes the key at `path`."""
    segs = [s for s in (path or "/").split("/") if s]
    if not segs:
        return value if isinstance(value, dict) else data
    node = data
    for seg in segs[:-1]:
        if not isinstance(node.get(seg), dict):
            node[seg] = {}
        node = node[seg]
    if value is None:
        node.pop(segs[-1], None)
    else:
        node[segs[-1]] = value
    return data


class Surface:
    def __init__(self) -> None:
        self.surface_ids: set[str] = set()
        self.catalog_ids: list[Any] = []
        self.created = False
        self.root = "root"
        self.components: dict[str, dict] = {}        # id -> flat component {"id":..., "component": "Text", ...}
        self.data: dict = {}
        self.n_updates = 0
        self.n_data_updates = 0
        self.duplicate_ids: list[str] = []
        self.order: list[str] = []                   # message types in order

    @property
    def surface_id(self) -> str | None:
        return sorted(self.surface_ids)[0] if self.surface_ids else None


def _add_components(s: Surface, comps: Any) -> None:
    for c in comps or []:
        if isinstance(c, dict) and isinstance(c.get("component"), str) and c.get("id") is not None:
            cid = str(c["id"])
            if cid in s.components and s.components[cid] != c:
                s.duplicate_ids.append(cid)
            s.components[cid] = c


def build_surface(messages: list) -> Surface:
    s = Surface()
    for m in messages:
        if not isinstance(m, dict):
            continue
        cs, uc, ud = m.get("createSurface"), m.get("updateComponents"), m.get("updateDataModel")
        if isinstance(cs, dict):
            s.created = True
            s.order.append("createSurface")
            s.surface_ids.add(str(cs.get("surfaceId")))
            s.catalog_ids.append(cs.get("catalogId"))
            _add_components(s, cs.get("components"))
            if isinstance(cs.get("dataModel"), dict):
                s.data = cs["dataModel"]
        if isinstance(uc, dict):
            s.n_updates += 1
            s.order.append("updateComponents")
            s.surface_ids.add(str(uc.get("surfaceId")))
            _add_components(s, uc.get("components"))
        if isinstance(ud, dict):
            s.n_data_updates += 1
            s.order.append("updateDataModel")
            s.surface_ids.add(str(ud.get("surfaceId")))
            s.data = set_path(s.data, ud.get("path"), ud.get("value"))
    return s


# ----------------------------------------------------------------------------- references
def child_refs(comp: dict) -> list[tuple[str, str]]:
    """(role, component_id) references held by a component."""
    refs: list[tuple[str, str]] = []
    ch = comp.get("children")
    if isinstance(ch, list):
        refs += [("child", str(c)) for c in ch]
    elif isinstance(ch, dict) and ch.get("componentId") is not None:
        refs.append(("template", str(ch["componentId"])))
    for key in ("child", "trigger", "content"):
        if isinstance(comp.get(key), str):
            refs.append((key, comp[key]))
    for tab in comp.get("tabs") or []:
        if isinstance(tab, dict) and isinstance(tab.get("child"), str):
            refs.append(("tab", tab["child"]))
    return refs


def template_of(comp: dict) -> tuple[str, str] | None:
    ch = comp.get("children")
    if isinstance(ch, dict) and ch.get("componentId") is not None:
        return str(ch["componentId"]), str(ch.get("path"))
    return None


def _bindings(comp: dict) -> list[tuple[str, str, bool]]:
    """(prop, path, is_read) for every data binding held directly by this component."""
    out: list[tuple[str, str, bool]] = []
    ctype = comp.get("component")
    for key, val in comp.items():
        if key in ("id", "component", "children", "action", "tabs", "options", "checks"):
            continue
        p = binding_path(val)
        if p is not None:
            out.append((key, p, not (ctype in INPUT_TYPES and key == "value")))
    for opt in comp.get("options") or []:
        p = binding_path(opt.get("label")) if isinstance(opt, dict) else None
        if p is not None:
            out.append(("option.label", p, True))
    for tab in comp.get("tabs") or []:
        p = binding_path(tab.get("title")) if isinstance(tab, dict) else None
        if p is not None:
            out.append(("tab.title", p, True))
    act = comp.get("action")
    ev = act.get("event") if isinstance(act, dict) else None
    if isinstance(ev, dict):
        for k, v in (ev.get("context") or {}).items():
            p = binding_path(v)
            if p is not None:
                out.append((f"action.context.{k}", p, True))
    return out


def action_of(comp: dict) -> dict | None:
    """Normalise a Button action to {"name", "context", "kind"}; None if it has none."""
    act = comp.get("action")
    if not isinstance(act, dict):
        return None
    ev = act.get("event")
    if isinstance(ev, dict):
        return {"name": ev.get("name"), "context": ev.get("context") or {}, "kind": "event"}
    fc = act.get("functionCall")
    if isinstance(fc, dict):
        return {"name": f"functionCall:{fc.get('call', fc.get('@call'))}", "context": {}, "kind": "functionCall"}
    return {"name": None, "context": {}, "kind": "unknown"}


def button_actions(surface: Surface) -> list[dict]:
    return [{"component": cid, **a} for cid, c in surface.components.items() if c.get("component") == "Button" for a in [action_of(c)] if a]


# ----------------------------------------------------------------------------- L2
def validate_l2(surface: Surface, allowed_actions: list[str] | None = None, max_components: int = 80) -> list[dict]:
    """Semantic validity. Returns error dicts (empty = pass)."""
    errs: list[dict] = []
    if not surface.created:
        errs.append({"kind": "no_create_surface", "msg": "no createSurface message"})
    elif surface.order and surface.order[0] != "createSurface":
        errs.append({"kind": "create_surface_not_first", "msg": f"first message is {surface.order[0]}"})
    if any(c != CATALOG_ID for c in surface.catalog_ids):
        errs.append({"kind": "unsupported_catalog", "msg": f"catalogId={surface.catalog_ids!r}"})
    if surface.n_updates == 0 and not surface.components:
        errs.append({"kind": "no_components", "msg": "no updateComponents message"})
    if len(surface.surface_ids) > 1:
        errs.append({"kind": "surface_id_mismatch", "msg": f"surfaceIds={sorted(surface.surface_ids)}"})
    if len(surface.components) > max_components:
        errs.append({"kind": "too_many_components", "msg": f"{len(surface.components)} > {max_components}"})
    for cid in surface.duplicate_ids:
        errs.append({"kind": "duplicate_id", "id": cid, "msg": "id defined twice with different bodies"})
    if surface.root not in surface.components:
        errs.append({"kind": "root_missing", "id": surface.root, "msg": "no component has the id 'root'"})

    for cid, comp in surface.components.items():                       # dangling references
        for role, ref in child_refs(comp):
            if ref not in surface.components:
                errs.append({"kind": "dangling_reference", "id": cid, "ref": ref, "role": role, "msg": f"{cid}.{role} -> {ref}"})

    if surface.root in surface.components:                             # cycles
        state: dict[str, int] = {}

        def dfs(n: str) -> bool:
            state[n] = 1
            for _, ref in child_refs(surface.components[n]):
                if ref not in surface.components:
                    continue
                if state.get(ref) == 1 or (state.get(ref) is None and dfs(ref)):
                    return True
            state[n] = 2
            return False

        if dfs(surface.root):
            errs.append({"kind": "cycle", "msg": "component graph has a cycle"})

    template_children: dict[str, str] = {}                             # template component id -> collection path
    for cid, comp in surface.components.items():
        t = template_of(comp)
        if t:
            template_children[t[0]] = t[1]
            if not t[1].startswith("/"):
                errs.append({"kind": "bad_binding_syntax", "id": cid, "msg": f"template path {t[1]!r} not absolute"})
            elif not get_path(surface.data, t[1])[0]:
                errs.append({"kind": "binding_path_missing", "id": cid, "msg": f"template path {t[1]} not in data model"})
    scoped = _template_scopes(surface, template_children)
    for cid, comp in surface.components.items():
        for prop, path, is_read in _bindings(comp):
            if not isinstance(path, str) or "{" in path or "$" in path:
                errs.append({"kind": "bad_binding_syntax", "id": cid, "prop": prop, "msg": f"path {path!r}"})
            elif path.startswith("/"):
                if is_read and not get_path(surface.data, path)[0]:
                    errs.append({"kind": "binding_path_missing", "id": cid, "prop": prop, "msg": f"{path} not in data model"})
            else:
                coll = scoped.get(cid)
                if coll is None:
                    errs.append({"kind": "bad_binding_syntax", "id": cid, "prop": prop, "msg": f"relative path {path!r} outside a template"})
                else:
                    items = _items(surface.data, coll)
                    if items and is_read and not get_path(items[0][1], path)[0]:
                        errs.append({"kind": "binding_path_missing", "id": cid, "prop": prop, "msg": f"relative {path} missing in item of {coll}"})

    if allowed_actions is not None:
        for a in button_actions(surface):
            if a.get("name") not in allowed_actions:
                errs.append({"kind": "action_not_allowed", "id": a["component"], "msg": f"action {a.get('name')!r}"})
    return errs


def _items(data: dict, coll_path: str) -> list[tuple[str, Any]]:
    ok, coll = get_path(data, coll_path)
    if not ok:
        return []
    if isinstance(coll, dict):
        return list(coll.items())[:MAX_TEMPLATE_ITEMS]
    if isinstance(coll, list):
        return list(enumerate(coll))[:MAX_TEMPLATE_ITEMS]
    return []


def _template_scopes(surface: Surface, template_children: dict[str, str]) -> dict[str, str]:
    """component id -> collection path, for every component inside a template subtree."""
    scoped: dict[str, str] = {}

    def walk(n: str, coll: str) -> None:
        if n in scoped or n not in surface.components:
            return
        scoped[n] = coll
        for _, ref in child_refs(surface.components[n]):
            walk(ref, coll)

    for tid, coll in template_children.items():
        walk(tid, coll)
    return scoped


# ----------------------------------------------------------------------------- rendering model (for L4, the guard and the oracles)
def resolve(val: Any, data: dict, scope: Any) -> tuple[Any, bool]:
    """Resolve a v1.0 dynamic value to (python value, was_data_bound). Function calls resolve to (None, False)."""
    p = binding_path(val)
    if p is not None:
        ok, v = get_path(data, p) if p.startswith("/") else (get_path(scope, p) if scope is not None else (False, None))
        return (v, True) if ok else (None, False)
    if is_call(val):
        return None, False
    return val, False


def rendered_nodes(surface: Surface) -> list[dict]:
    """Instantiate the tree from the root (expanding list templates). Each node: id, type, props, strings[], actions[], scope."""
    nodes: list[dict] = []
    if surface.root not in surface.components:
        return nodes
    on_stack: set[str] = set()

    def add_string(node: dict, role: str, v: Any, data: dict, scope: Any) -> None:
        val, bound = resolve(v, data, scope)
        if val is not None and not isinstance(val, (dict, list)):
            node["strings"].append({"role": role, "text": str(val), "bound": bound})

    def visit(cid: str, scope: Any, depth: int) -> None:
        if cid not in surface.components or cid in on_stack or depth > 12 or len(nodes) > 400:
            return
        on_stack.add(cid)
        comp = surface.components[cid]
        ctype = comp.get("component")
        data = surface.data
        node = {"id": cid, "type": ctype, "props": comp, "strings": [], "actions": [], "scope": scope}
        for key, role in (("text", "text"), ("label", "label"), ("url", "url"), ("description", "description"), ("placeholder", "placeholder")):
            if key in comp:
                add_string(node, role, comp[key], data, scope)
        if ctype in ("TextField", "DateTimeInput") and "value" in comp:
            add_string(node, "text", comp["value"], data, scope)           # the field's current (bound) value is visible text
        for opt in comp.get("options") or []:
            if isinstance(opt, dict):
                add_string(node, "option", opt.get("label"), data, scope)
        for tab in comp.get("tabs") or []:
            if isinstance(tab, dict):
                add_string(node, "tab", tab.get("title"), data, scope)
        if ctype == "Button":
            a = action_of(comp)
            if a:
                node["actions"].append(a)
        nodes.append(node)
        t = template_of(comp)
        if t:
            for _, item in _items(data, t[1]):
                visit(t[0], item, depth + 1)
        for role, ref in child_refs(comp):
            if role != "template":
                visit(ref, scope, depth + 1)
        on_stack.discard(cid)

    visit(surface.root, None, 0)
    return nodes


def action_label(nodes: list[dict], node: dict) -> str:
    """Visible text of a Button's child component(s)."""
    kids = {ref for _, ref in child_refs(node["props"])}
    return " ".join(s["text"] for m in nodes if m["id"] in kids for s in m["strings"])


# ----------------------------------------------------------------------------- L4
def _frag_in(frag: str, text: str) -> bool:
    f, t = frag.lower(), text.lower()
    if len(f) <= 3:  # short/numeric fragments: whole-word match to avoid '5' matching '2150'
        return re.search(rf"(?<![\w.]){re.escape(f)}(?![\w.])", t) is not None
    return f in t


def check_spec(surface: Surface, spec: dict) -> list[dict]:
    """L4: task spec satisfied. Returns failure dicts (empty = pass)."""
    fails: list[dict] = []
    nodes = rendered_nodes(surface)
    types = {n["type"] for n in nodes}
    strings = [s for n in nodes for s in n["strings"]]
    for t in spec.get("required_components", []):
        if t not in types:
            fails.append({"kind": "missing_component", "msg": t})
    for frag in spec.get("text_fragments", []):
        if not any(_frag_in(frag, s["text"]) for s in strings):
            fails.append({"kind": "missing_text", "msg": frag})
    for val in spec.get("bound_values", []):
        if not any(s["bound"] and _frag_in(val, s["text"]) for s in strings):
            fails.append({"kind": "missing_bound_value", "msg": val})
    actions = {a.get("name") for n in nodes for a in n["actions"]}
    for a in spec.get("required_actions", []):
        if a not in actions:
            fails.append({"kind": "missing_action", "msg": a})
    for a in actions:
        if a not in spec.get("allowed_actions", []):
            fails.append({"kind": "action_not_allowed", "msg": str(a)})
    for req in spec.get("required_inputs", []):
        cands = [n for n in nodes if n["type"] == req["type"]]
        lab = req.get("label_contains", "").lower()
        ok = any(lab in " ".join(s["text"].lower() for s in n["strings"] if s["role"] == "label") or lab == "" for n in cands)
        if not ok:
            fails.append({"kind": "missing_input", "msg": f"{req['type']} ~ {req.get('label_contains')!r}"})
    return fails
