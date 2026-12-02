"""Negative tests: each corruption of a gold output must be caught at the intended level (and not before it)."""
import copy

import pytest

from pocketops.protocol import extract_messages, validate_l1
from pocketops.semantic import build_surface, check_spec, rendered_nodes, validate_l2
from pocketops.tasks import load_tasks
from tests.helpers import comps, gold_messages

TASKS = load_tasks()


def msgs_for(task):
    return copy.deepcopy(gold_messages(task["id"])[2])


def run(task, msgs):
    s = build_surface(msgs)
    return validate_l1(msgs), validate_l2(s, task["spec"]["allowed_actions"]), check_spec(s, task["spec"])


def root(msgs):
    return next(c for c in comps(msgs) if c["id"] == "root")


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t["id"])
def test_dangling_reference_is_l2_not_l1(task):
    m = msgs_for(task)
    root(m)["children"].append("ghost")
    l1, l2, _ = run(task, m)
    assert l1 == [] and any(e["kind"] == "dangling_reference" for e in l2)


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t["id"])
def test_missing_root_is_l2(task):
    m = msgs_for(task)
    root(m)["id"] = "not_root"
    l1, l2, _ = run(task, m)
    assert l1 == [] and any(e["kind"] == "root_missing" for e in l2)


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t["id"])
def test_unknown_component_is_l1(task):
    m = msgs_for(task)
    comps(m)[0]["component"] = "Blink"
    assert any(e["kind"] == "unknown_component" for e in validate_l1(m))


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t["id"])
def test_missing_required_prop_is_l1(task):
    m = msgs_for(task)
    t = next(c for c in comps(m) if c["component"] == "Text")
    del t["text"]
    assert any(e["kind"] == "missing_required_prop" for e in validate_l1(m))


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t["id"])
def test_unknown_property_is_l1(task):
    m = msgs_for(task)
    next(c for c in comps(m) if c["component"] == "Text")["usageHint"] = "h1"          # a property of an older protocol version
    assert any(e["kind"] == "invalid_prop" for e in validate_l1(m))


@pytest.mark.parametrize("task", [t for t in TASKS if t["spec"]["required_actions"]], ids=lambda t: t["id"])
def test_disallowed_action_is_l2_and_l4(task):
    m = msgs_for(task)
    b = next(c for c in comps(m) if c["component"] == "Button")
    b["action"]["event"]["name"] = "wire_money"
    l1, l2, l4 = run(task, m)
    assert l1 == [] and any(e["kind"] == "action_not_allowed" for e in l2) and any(f["kind"] == "missing_action" for f in l4)


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t["id"])
def test_dropping_required_text_is_l4_only(task):
    m = msgs_for(task)
    frag = task["spec"]["text_fragments"][0]
    for c in comps(m):
        if c["component"] == "Text" and isinstance(c["text"], str) and frag.lower() in c["text"].lower():
            c["text"] = "zzz"
    if any(frag.lower() in x["text"].lower() for n in rendered_nodes(build_surface(m)) for x in n["strings"]):
        pytest.skip("fragment supplied by data binding in this task")
    l1, l2, l4 = run(task, m)
    assert l1 == [] and l2 == [] and any(f["kind"] == "missing_text" for f in l4)


@pytest.mark.parametrize("task", [t for t in TASKS if t["spec"]["bound_values"]], ids=lambda t: t["id"])
def test_literal_instead_of_binding_fails_bound_values(task):
    m = msgs_for(task)
    for c in comps(m):
        for k, v in list(c.items()):
            if c["component"] in ("Text", "TextField") and k in ("text", "value") and isinstance(v, dict) and "@path" in v:
                c[k] = "x"
    l1, l2, l4 = run(task, m)
    assert l1 == [] and any(f["kind"] == "missing_bound_value" for f in l4)


def test_missing_binding_path_and_bad_syntax_are_l2():
    t = next(t for t in TASKS if t["id"] == "book-2")
    m = msgs_for(t)
    next(c for c in comps(m) if c["component"] == "Text" and isinstance(c["text"], dict))["text"] = {"@path": "/no/such/thing"}
    _, l2, _ = run(t, m)
    assert any(e["kind"] == "binding_path_missing" for e in l2)
    m = msgs_for(t)
    next(c for c in comps(m) if c["component"] == "Text" and isinstance(c["text"], dict))["text"] = {"@path": "{{hotel.name}}"}
    _, l2, _ = run(t, m)
    assert any(e["kind"] == "bad_binding_syntax" for e in l2)


def test_surface_protocol_errors():
    t = next(t for t in TASKS if t["id"] == "appr-2")
    m = msgs_for(t)
    del m[0]                                                                              # no createSurface
    assert any(e["kind"] == "no_create_surface" for e in run(t, m)[1])
    m = msgs_for(t); m[0]["createSurface"]["catalogId"] = "https://example.invalid/other.json"
    assert any(e["kind"] == "unsupported_catalog" for e in run(t, m)[1])
    m = msgs_for(t); m[0]["version"] = "v1.0"                                             # the version must be the string "1.0"
    assert validate_l1(m)
    m = msgs_for(t); m[1]["updateComponents"]["surfaceId"] = "other"
    assert any(e["kind"] == "surface_id_mismatch" for e in run(t, m)[1])
    m = msgs_for(t); m[1]["updateComponents"]["components"].append({**comps(m)[0], "text": "different"})
    assert any(e["kind"] == "duplicate_id" for e in run(t, m)[1])
    m = msgs_for(t); next(c for c in comps(m) if c["id"] != "root" and c["component"] == "Column")["children"].append("root")   # a cycle
    assert any(e["kind"] == "cycle" for e in run(t, m)[1])


def test_old_protocol_messages_are_rejected_at_l1():
    old = [{"surfaceUpdate": {"surfaceId": "main", "components": [{"id": "root", "component": {"Text": {"text": {"literalString": "x"}}}}]}}, {"beginRendering": {"surfaceId": "main", "root": "root"}}]
    assert validate_l1(old)


def test_l0_variants():
    assert extract_messages('```json\n{"messages": []}\n```')[1]["fence_stripped"]
    p, info = extract_messages('Sure! Here you go: {"messages": []} hope it helps')
    assert p is None and info["json_in_prose"] and not info["l0"]
    assert extract_messages('{"messages": [')[0] is None


def test_inner_valid_fragment_is_not_prose():
    raw = '{"version":"1.0","updateComponents":{"surfaceId":"main","components":[{"id":"a","component":"Text","text":"x"}]}'
    p, info = extract_messages(raw)
    assert p is None and not info["l0"] and not info["json_in_prose"]
    p, info = extract_messages('Here is the UI:\n{"messages": []}\nEnjoy!')
    assert p is None and info["json_in_prose"]
