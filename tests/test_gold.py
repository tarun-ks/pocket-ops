"""The hand-written gold choices (all 20 tasks), built by the v1.0 builder, must pass the whole scorer: L0-L4 with the official renderer, and the guard.
This runs BEFORE any model run: if a gold choice fails, the scorer or a template is wrong, not the model."""
import pytest

from pocketops.guard import guarded
from pocketops.score import evaluate
from pocketops.tasks import load_tasks
from tests.helpers import GOLD, gold_messages, raw

TASKS = load_tasks()


def test_all_twenty_tasks_have_a_gold_choice():
    assert {t["id"] for t in TASKS} == set(GOLD) and len(TASKS) == 20


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t["id"])
def test_gold_choice_passes_every_level_and_the_guard(task, renderer):
    t, data, msgs = gold_messages(task["id"])
    ev = evaluate(raw(msgs), t, renderer)
    assert all(ev["cumulative"].values()), (ev["l1_errors"], ev["l2_errors"], ev["l4_failures"], ev["render"])
    assert not guarded(t, data, raw(msgs))["blocked"]


def test_component_counts_of_the_templates():
    """Stated in the docs: the richest screens use 25-29 components, so a 24-component cap would fail some gold choices (dev 3 of 8, held-out 4 of 12)."""
    big = {t["id"]: len([1 for m in gold_messages(t["id"])[2] if "updateComponents" in m for _ in m["updateComponents"]["components"]]) for t in TASKS}
    assert max(big.values()) == 29 and sorted(k for k, v in big.items() if v > 24 and k in ("book-2", "appr-2", "dash-2")) == ["appr-2", "book-2", "dash-2"]
    assert sorted(k for k, v in big.items() if v > 24 and k.split("-")[1] in "345" and k not in ("book-2", "appr-2", "dash-2")) == ["appr-5", "book-5", "dash-5", "form-5"]
