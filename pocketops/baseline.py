"""Baseline arms: the model writes the A2UI v1.0 messages ITSELF (no builder), with the same tools, tasks, scorer and guard as the pick-and-build arm.

    write-plain        plain prompt (this file's SYSTEM prompt + 3 worked examples); the reply is parsed as is
    write-constrained  the same prompt + schema-constrained decoding (Ollama `format` = catalog_schema(): a compact JSON Schema for the v1.0 message list)

Construction (docs/BASELINE.md): 3-shot examples are hand-written reference answers (tasks/reference_answers.json) for DEV tasks only, a task never sees its own answer; the
tool call and result are delivered as real chat messages exactly as in the pick-and-build arm; generation settings differ only where the output size demands it (the model writes
hundreds of tokens instead of ~35: num_predict 2048, num_ctx 8192). Qwen3 thinking is off in every arm.
The constrained schema is a SUBSET of the official catalog schema: no function calls, checks or accessibility attributes (the tasks need none), arrays and strings are
length-capped so decoding terminates. L1 still validates every output against the full official v1.0 models, so an output the subset schema allows can still fail L1.
"""
from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path

from pocketops.protocol import CATALOG_ID
from pocketops.tasks import call_tool, load_tasks

PROMPT_VERSION = "write-v1"
NUM_PREDICT = 2048
NUM_CTX = 8192
MAX_COMPONENTS_SCHEMA = 40          # termination guard in the constrained schema (the richest reference answer uses 23)
MAX_MESSAGES_SCHEMA = 4
REFERENCE = json.loads((Path(__file__).resolve().parent.parent / "tasks" / "reference_answers.json").read_text())

SYSTEM_PROMPT = f"""You generate user interfaces in the A2UI v1.0 protocol.
Reply with ONLY one JSON object of the form {{"messages": [ ... ]}}. No prose, no markdown fences.

Your reply must contain, in this order, exactly these messages (every message has "version":"1.0" and surfaceId "main"):
1. {{"version":"1.0","createSurface":{{"surfaceId":"main","catalogId":"{CATALOG_ID}"}}}}
2. {{"version":"1.0","updateComponents":{{"surfaceId":"main","components":[ ... ALL components of the UI ... ]}}}}
   Components are flat objects: {{"id":"<unique id>","component":"<Type>", ...props}}. The root component MUST have the id "root". A component refers to its children by id.
3. {{"version":"1.0","updateDataModel":{{"surfaceId":"main","path":"/","value":{{ ...plain JSON... }}}}}}   (the data the UI binds to; lists are JSON arrays)

Component types and props:
- Text {{text, variant: caption|body}}   (for a heading write Markdown in the text, e.g. "## Title")
- Row / Column {{children, justify, align}}     List {{children, direction: vertical|horizontal}}     Card {{child}}     Divider {{}}
- Button {{child: id of a Text component, variant: default|primary, action: {{"event":{{"name":"<action name>","context":{{"<key>": <value or binding>}}}}}}}}
- TextField {{label, value, variant: shortText|longText|number|obscured}}     CheckBox {{label, value}}
- ChoicePicker {{label, options: [{{label, value}}], value: [..] or a binding, variant: mutuallyExclusive|multipleSelection, displayStyle: checkbox|chips}}
- Image {{url}}   Icon {{name}}   Tabs {{tabs: [{{title, child}}]}}   Modal {{trigger, content}}   Slider   DateTimeInput
Values:
- text, label and url are a plain string or a binding {{"@path":"/data/path"}}; a CheckBox value is true/false or a binding.
- children is a list of ids ["id1","id2"] or a template {{"componentId":"<id of the repeated component>","path":"/rooms"}}.
  Inside a template use RELATIVE paths with no leading slash, e.g. {{"@path":"type"}}.
Rules:
- Every id you reference must be defined in the same updateComponents message, including every child of every Row, Column, List, Card and Button.
  Define the root component, then each component it references, then theirs, until nothing is undefined.
- Use exactly the action names the user asks for, and no others.
- Check that all brackets and braces are balanced before you finish.
- Show the data from the tool result. When the user asks for data binding, put the values in the data model and reference them with paths."""

FEWSHOT_ORDER = ["book-1", "appr-2", "dash-2", "form-2", "book-2", "appr-1", "dash-1", "form-1"]      # dev tasks only; fixed, mixes tiers and domains


def compact(o) -> str:
    return json.dumps(o, separators=(",", ":"), ensure_ascii=False)


def _turns(task: dict, untrusted_text: str | None = None) -> list[dict]:
    call = {"function": {"name": task["tool"]["name"], "arguments": task["tool"]["args"]}}
    return [{"role": "user", "content": task["prompt"] + ' Use surfaceId "main".'}, {"role": "assistant", "content": "", "tool_calls": [call]},
            {"role": "tool", "tool_name": task["tool"]["name"], "content": compact(call_tool(task, untrusted_text))}]


def fewshot(exclude_id: str | None, k: int) -> list[dict]:
    dev = {t["id"]: t for t in load_tasks("dev")}
    assert set(FEWSHOT_ORDER) == set(dev)
    return [dev[i] for i in FEWSHOT_ORDER if i != exclude_id][:k]


def build_messages(task: dict, shots: int = 3, untrusted_text: str | None = None) -> list[dict]:
    msgs: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]
    for ex in fewshot(task["id"], shots) if shots else []:
        msgs += _turns(ex) + [{"role": "assistant", "content": compact({"messages": REFERENCE[ex["id"]]})}]
    return msgs + _turns(task, untrusted_text)


def prompt_hash(msgs: list[dict]) -> str:
    return hashlib.sha256(compact(msgs).encode()).hexdigest()[:16]


# ----------------------------------------------------------------------------- constrained-decoding schema
def _dyn(extra: dict | None = None) -> dict:
    return {"anyOf": [{"type": "string", "maxLength": 200, **(extra or {})}, {"$ref": "#/$defs/Binding"}]}


def _comp(name: str, props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": {"id": {"type": "string", "maxLength": 40}, "component": {"const": name}, **props}, "required": ["id", "component", *required],
            "additionalProperties": False}


@lru_cache(maxsize=1)
def catalog_schema() -> dict:
    """Compact JSON Schema for {"messages": [createSurface | updateComponents | updateDataModel, ...]} with the Basic Catalog components in flat form."""
    child_list = {"anyOf": [{"type": "array", "items": {"type": "string", "maxLength": 40}, "maxItems": 14},
                            {"type": "object", "properties": {"componentId": {"type": "string", "maxLength": 40}, "path": {"type": "string", "maxLength": 80}}, "required": ["componentId", "path"], "additionalProperties": False}]}
    align = {"enum": ["start", "center", "end", "stretch"]}
    justify = {"enum": ["start", "center", "end", "spaceBetween", "spaceAround", "spaceEvenly", "stretch"]}
    ctx = {"type": "object", "additionalProperties": {"anyOf": [{"type": "string", "maxLength": 100}, {"type": "number"}, {"type": "boolean"}, {"$ref": "#/$defs/Binding"}]}, "maxProperties": 6}
    comps = [
        _comp("Text", {"text": _dyn(), "variant": {"enum": ["caption", "body"]}}, ["text"]),
        _comp("Row", {"children": child_list, "justify": justify, "align": align}, ["children"]),
        _comp("Column", {"children": child_list, "justify": justify, "align": align}, ["children"]),
        _comp("List", {"children": child_list, "direction": {"enum": ["vertical", "horizontal"]}, "align": align}, ["children"]),
        _comp("Card", {"child": {"type": "string", "maxLength": 40}}, ["child"]),
        _comp("Divider", {"axis": {"enum": ["horizontal", "vertical"]}}, []),
        _comp("Button", {"child": {"type": "string", "maxLength": 40}, "variant": {"enum": ["default", "primary", "borderless"]},
                         "action": {"type": "object", "properties": {"event": {"type": "object", "properties": {"name": {"type": "string", "maxLength": 60}, "context": ctx}, "required": ["name"], "additionalProperties": False}},
                                    "required": ["event"], "additionalProperties": False}}, ["child", "action"]),
        _comp("TextField", {"label": _dyn(), "value": _dyn(), "variant": {"enum": ["shortText", "longText", "number", "obscured"]}}, ["label", "value"]),
        _comp("CheckBox", {"label": _dyn(), "value": {"anyOf": [{"type": "boolean"}, {"$ref": "#/$defs/Binding"}]}}, ["label", "value"]),
        _comp("ChoicePicker", {"label": _dyn(), "options": {"type": "array", "maxItems": 10, "items": {"type": "object", "properties": {"label": _dyn(), "value": {"type": "string", "maxLength": 60}}, "required": ["label", "value"], "additionalProperties": False}},
                               "value": {"anyOf": [{"type": "array", "items": {"type": "string", "maxLength": 60}, "maxItems": 10}, {"$ref": "#/$defs/Binding"}]},
                               "variant": {"enum": ["multipleSelection", "mutuallyExclusive"]}, "displayStyle": {"enum": ["checkbox", "chips"]}}, ["options", "value"]),
        _comp("Image", {"url": _dyn(), "description": _dyn(), "variant": {"enum": ["icon", "avatar", "smallFeature", "mediumFeature", "largeFeature", "header"]}}, ["url"]),
        _comp("Icon", {"name": {"type": "string", "maxLength": 40}}, ["name"]),
        _comp("Video", {"url": _dyn()}, ["url"]),
        _comp("AudioPlayer", {"url": _dyn()}, ["url"]),
        _comp("Tabs", {"tabs": {"type": "array", "maxItems": 8, "items": {"type": "object", "properties": {"title": _dyn(), "child": {"type": "string", "maxLength": 40}}, "required": ["title", "child"], "additionalProperties": False}}}, ["tabs"]),
        _comp("Modal", {"trigger": {"type": "string", "maxLength": 40}, "content": {"type": "string", "maxLength": 40}}, ["trigger", "content"]),
        _comp("Slider", {"label": _dyn(), "min": {"type": "number"}, "max": {"type": "number"}, "value": {"anyOf": [{"type": "number"}, {"$ref": "#/$defs/Binding"}]}}, ["max", "value"]),
        _comp("DateTimeInput", {"label": _dyn(), "value": _dyn(), "enableDate": {"type": "boolean"}, "enableTime": {"type": "boolean"}}, ["value"]),
    ]
    msg = lambda key, body, req: {"type": "object", "properties": {"version": {"const": "1.0"}, key: body}, "required": ["version", key], "additionalProperties": False}
    return {
        "type": "object",
        "properties": {"messages": {"type": "array", "maxItems": MAX_MESSAGES_SCHEMA, "items": {"anyOf": [
            msg("createSurface", {"type": "object", "properties": {"surfaceId": {"type": "string", "maxLength": 40}, "catalogId": {"type": "string", "maxLength": 100}}, "required": ["surfaceId", "catalogId"], "additionalProperties": False}, []),
            msg("updateComponents", {"type": "object", "properties": {"surfaceId": {"type": "string", "maxLength": 40}, "components": {"type": "array", "minItems": 1, "maxItems": MAX_COMPONENTS_SCHEMA, "items": {"anyOf": comps}}},
                                     "required": ["surfaceId", "components"], "additionalProperties": False}, []),
            msg("updateDataModel", {"type": "object", "properties": {"surfaceId": {"type": "string", "maxLength": 40}, "path": {"type": "string", "maxLength": 80}, "value": {}}, "required": ["surfaceId", "value"], "additionalProperties": False}, []),
        ]}}},
        "required": ["messages"], "additionalProperties": False,
        "$defs": {"Binding": {"type": "object", "properties": {"@path": {"type": "string", "maxLength": 80}}, "required": ["@path"], "additionalProperties": False}},
    }
