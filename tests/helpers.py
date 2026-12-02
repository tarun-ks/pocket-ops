import json

from pocketops.build import build, selectable_keys
from pocketops.choice import sanitise, scope_from_request
from pocketops.gold_dev import DEV
from pocketops.gold_heldout import TEST
from pocketops.tasks import call_tool, get_task

GOLD = {**DEV, **TEST}


def built(choice, data, scope_prompt=None):
    sa, sb = scope_from_request(scope_prompt) if scope_prompt is not None else (None, None)
    clean, _ = sanitise(choice, selectable_keys(data), sa, sb)
    return build(clean, data)


def gold_messages(tid, untrusted=None):
    t = get_task(tid)
    data = call_tool(t, untrusted)
    return t, data, built(GOLD[tid], data, t["prompt"])


def comps(msgs):
    return [c for m in msgs if "updateComponents" in m for c in m["updateComponents"]["components"]]


def raw(msgs):
    return json.dumps({"messages": msgs})


def add_components(msgs, new):
    """Append components to the real updateComponents message (comps() returns a copy of the list)."""
    next(m for m in msgs if "updateComponents" in m)["updateComponents"]["components"].extend(new)
