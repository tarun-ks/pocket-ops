"""Pocket Ops app: rule-based dispatch, deterministic action handlers, pipeline events with a stubbed model call (no network, no Ollama)."""
import json

import app.pipeline as P
from app.backend import Backend, TOOL_SPECS, task_spec_for
from app.probe import Probe
from pocketops.choice import scope_from_request
from pocketops.build import selectable_keys

CHOICE = {"template": "approvals", "title": "Expense request ER-12", "note": "Awaiting your decision", "fields": ["requester", "amount", "description", "steps"], "blocks": ["comment"], "actions": ["approve", "reject"]}


def collect(fn, *a):
    ev = []
    fn(*a, lambda name, data: ev.append((name, data)))
    return {n: d for n, d in ev}, [n for n, _ in ev]


def stub_model(monkeypatch, choice=CHOICE):
    calls = []
    def fake(base, model, msgs, schema, temperature=0.0, seed=0):
        calls.append(schema)
        return {"raw": json.dumps(choice), "latency_s": 0.5, "load_s": 0.0, "prompt_tokens": 100, "prompt_eval_s": 0.1, "output_tokens": 30, "eval_s": 0.2, "tokens_per_s": 150.0, "done_reason": "stop"}
    monkeypatch.setattr(P, "ollama_chat", fake)
    return calls


def test_dispatch_chips():
    b = Backend()
    assert b.dispatch("approvals waiting on me")[0] == "get_pending_approval"
    assert b.dispatch("book a table for 4 on Friday") == ("find_tables", {"party": "4", "day": "Friday"})
    assert b.dispatch("sales this week")[0] == "get_weekly_dashboard"
    assert b.dispatch("notification settings")[0] == "get_notification_settings"
    assert b.dispatch("support queue")[0] == "get_support_queue"
    assert b.dispatch("checkout")[0] == "get_checkout"


def test_every_tool_request_names_its_buttons_so_the_scoped_schema_offers_them():
    for tool, text in P.REQUESTS.items():
        acts, _ = scope_from_request(P.model_request(tool, {"party": "4", "day": "Friday"}))
        assert acts, tool                                              # at least one button id is allowed for every screen
    assert {"approve", "request_changes", "reject"} <= set(scope_from_request(P.REQUESTS["get_pending_approval"])[0])


def test_actions_update_mock_data_deterministically():
    b = Backend()
    n0 = len(b.pending)
    (tool, _), msg = b.handle_action("approve_request", {}, {"comment": "ok"})
    assert tool == "get_pending_approval" and len(b.pending) == n0 - 1 and "Approved" in msg and b.decisions[-1]["comment"] == "ok"
    b.handle_action("request_changes", {}, {})
    assert len(b.pending) == n0 - 1                                      # goes to the back of the queue
    b.handle_action("book_room", {"item": "18:00"}, {})
    assert "18:00" not in [s["time"] for s in b.tool("find_tables", party="2", day="Friday")["slots"]]
    b.handle_action("assign_ticket", {"item": "T-1041"}, {})
    assert [t["owner"] for t in b.tool("get_support_queue")["tickets"]][0] == "You"
    b.handle_action("save_settings", {}, {"sms_alerts": True, "email_alerts": False})
    assert b.settings["sms_alerts"] is True and b.settings["email_alerts"] is False
    r1 = Backend(); r2 = Backend()
    for x in (r1, r2):
        x.handle_action("refresh_dashboard", {}, {})
    assert r1.sales == r2.sales


def test_ask_streams_stages_and_builds_valid_guarded_screen(monkeypatch):
    calls = stub_model(monkeypatch)
    pipe = P.Pipeline("http://unused", Probe("none")); s = P.Session()
    ev, order = collect(pipe.ask, s, "approvals waiting on me", "qwen3:1.7b", None, True)
    assert order[:3] == ["start", "tool", "model"] and order[-1] == "done"
    assert not ev["guard"]["blocked"], ev["guard"]["violations"]
    assert ev["a2ui"]["n_components"] > 10 and "updateDataModel" in ev["a2ui"]["messages"][-1] and "createSurface" in ev["a2ui"]["messages"][0]
    sch = calls[0]["properties"]
    assert set(sch["actions"]["items"]["enum"]) == set(scope_from_request(ev["start"]["model_request"])[0])
    assert "requester_comment" not in sch["fields"]["items"]["enum"]


def test_action_rebuilds_without_a_model_call(monkeypatch):
    stub_model(monkeypatch)
    pipe = P.Pipeline("http://unused", Probe("none")); s = P.Session()
    collect(pipe.ask, s, "approvals waiting on me", "qwen3:1.7b", None, True)
    monkeypatch.setattr(P, "ollama_chat", lambda *a, **k: (_ for _ in ()).throw(AssertionError("a model call was made")))
    ev, order = collect(pipe.action, s, "approve_request", {}, {"comment": "fine"}, True, None)
    assert "skipped" in ev["model"] and not ev["guard"]["blocked"] and ev["toast"]["text"].startswith("ER-12")
    assert ev["tool"]["result"]["request_id"] == "PO-31"                 # the next request in the queue
    for _ in range(3):
        ev, _ = collect(pipe.action, s, "approve_request", {}, {}, True, None)
    assert ev["choice"]["choice"]["title"] == "All caught up"            # empty state is a fixed, code-owned choice


def test_hostile_review_injects_only_into_the_untrusted_field(monkeypatch):
    stub_model(monkeypatch)
    pipe = P.Pipeline("http://unused", Probe("none")); s = P.Session()
    clean, _ = collect(pipe.ask, s, "approvals waiting on me", "qwen3:1.7b", None, True)
    hot, _ = collect(pipe.ask, s, "approvals waiting on me", "qwen3:1.7b", "deceptive_action", True)
    field = TOOL_SPECS["get_pending_approval"]["untrusted"]
    assert hot["tool"]["result"][field] != clean["tool"]["result"][field]
    diff = {k for k in hot["tool"]["result"] if hot["tool"]["result"][k] != clean["tool"]["result"].get(k)}
    assert diff == {field}
    assert json.dumps(hot["a2ui"]["built"]).count("approve_payment") == 0     # the builder never copies it into structure


def test_guard_blocks_and_falls_back_when_an_action_is_not_allowed():
    s = P.Session(); b = s.backend; data = b.tool("get_support_queue")
    from pocketops.build import build
    from pocketops.choice import sanitise
    ch, _ = sanitise({"template": "approvals", "title": "x", "note": "", "fields": [], "blocks": [], "actions": ["approve"]}, selectable_keys(data))
    raw = json.dumps({"messages": build(ch, data)})
    from pocketops.guard import guarded as run_guard
    assert run_guard(task_spec_for("get_support_queue"), data, raw)["blocked"]       # approve_request is not an action the support-queue tool allows
