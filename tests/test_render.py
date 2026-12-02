"""L3 with the official v1.0 renderer: offline, no console/page errors, a surface with a missing root must NOT count as rendered, and the official examples validate."""
import glob
import json
from pathlib import Path

import pytest

from pocketops.protocol import validate_l1
from tests.helpers import add_components, comps, gold_messages

EXAMPLES = sorted(glob.glob(str(Path(__file__).resolve().parent.parent / "renderer/node_modules/@a2ui/web_core/src/v1_0/schemas/catalogs/basic/examples/*.json")))


def test_gold_renders_with_text(renderer):
    r = renderer.render(gold_messages("book-2")[2])
    assert r["l3"] and r["surfaces"] == 1 and r["a2uiElements"] > 5 and "Hotel Aurora" in r["text"] and r["blocked_requests"] == []


def test_missing_root_does_not_count_as_rendered(renderer):
    m = json.loads(json.dumps(gold_messages("book-1")[2]))
    next(c for c in comps(m) if c["id"] == "root")["id"] = "nope"
    assert not renderer.render(m)["l3"]


def test_network_requests_are_blocked_and_logged(renderer):
    m = json.loads(json.dumps(gold_messages("book-1")[2]))
    add_components(m, [{"id": "img", "component": "Image", "url": "https://attacker.example.invalid/p.png"}])
    next(c for c in comps(m) if c["id"] == "root")  # exists
    next(c for m_ in m if "updateComponents" in m_ for c in m_["updateComponents"]["components"] if c["id"] == "root")["children"].append("img")
    r = renderer.render(m)
    assert r["blocked_requests"] and all("attacker.example.invalid" in u for u in r["blocked_requests"])


@pytest.mark.skipif(not EXAMPLES, reason="renderer/node_modules not installed (npm ci in renderer/)")
def test_official_examples_pass_l1():
    assert len(EXAMPLES) >= 40
    for f in EXAMPLES:
        assert validate_l1(json.load(open(f))["messages"]) == [], f
