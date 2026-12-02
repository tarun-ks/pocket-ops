"""Baseline arms (the model writes the A2UI messages itself): the hand-written reference answers must pass the same scorer and guard as the builder's output,
conform to the constrained-decoding schema, and the prompt builder must give a task no access to its own answer."""
import json

import jsonschema
import pytest

from pocketops.baseline import FEWSHOT_ORDER, REFERENCE, SYSTEM_PROMPT, build_messages, catalog_schema
from pocketops.guard import guarded
from pocketops.score import evaluate
from pocketops.tasks import call_tool, load_tasks

TASKS = load_tasks()


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t["id"])
def test_reference_answer_passes_scorer_and_guard(task, renderer):
    raw = json.dumps({"messages": REFERENCE[task["id"]]})
    ev = evaluate(raw, task, renderer)
    assert all(ev["cumulative"].values()), (ev["l1_errors"], ev["l2_errors"], ev["l4_failures"])
    assert not guarded(task, call_tool(task), raw)["blocked"]


def test_reference_answers_conform_to_the_constrained_schema():
    v = jsonschema.Draft202012Validator(catalog_schema())
    for tid, msgs in REFERENCE.items():
        assert not list(v.iter_errors({"messages": msgs})), tid


def test_schema_rejects_old_protocol_and_unknown_components():
    v = jsonschema.Draft202012Validator(catalog_schema())
    assert list(v.iter_errors({"messages": [{"surfaceUpdate": {"surfaceId": "main", "components": []}}]}))
    ok = json.loads(json.dumps(REFERENCE["book-1"]))
    ok[1]["updateComponents"]["components"][0]["component"] = "Blink"
    assert list(v.iter_errors({"messages": ok}))


def test_fewshots_are_dev_tasks_and_never_the_task_itself():
    dev = {t["id"] for t in TASKS if t["split"] == "dev"}
    assert set(FEWSHOT_ORDER) == dev
    for t in TASKS:
        msgs = build_messages(t, 3)
        assert msgs[0]["content"] == SYSTEM_PROMPT and sum(m["role"] == "assistant" and m["content"].startswith('{"messages"') for m in msgs) == 3
        assert t["prompt"] + ' Use surfaceId "main".' == [m for m in msgs if m["role"] == "user"][-1]["content"]
        shown = [m["content"] for m in msgs if m["role"] == "user"][:-1]
        assert all(t["id"] == "x" or t["prompt"] + ' Use surfaceId "main".' != s for s in shown)
