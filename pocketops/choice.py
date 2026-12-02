"""The model's whole output: a tiny schema-constrained choice, plus parsing and sanitising.

    {"template": "approvals", "title": "Leave request LR-8", "note": "Awaiting your decision",
     "fields": ["employee", "start", "end", "days"], "blocks": [], "actions": ["approve", "reject"]}
"""
from __future__ import annotations

import json
import re
from typing import Any

from pocketops.catalog import ACTION_IDS, BLOCK_KEYWORDS, ACTIONS, BLOCK_IDS, MAX_ACTIONS, MAX_FIELDS, MAX_NOTE, MAX_TITLE, TEMPLATE_IDS, TEMPLATES

CONTROL = re.compile(r"[\x00-\x1f\x7f]")
# Model-written title/note may not carry links or markup. A2UI v1.0 Text components render simple Markdown, so URL-looking strings and the characters
# < > [ ] ` * _ # ~ | \\ are removed: no link, image, heading, emphasis or code span can be made from model text.
URLISH = re.compile(r"(?i)(?:[a-z][a-z0-9+.-]*:)?//\S*|\bwww\.\S*|\b(?:[a-z0-9-]+\.)+(?:invalid|example|test|com|net|org|io|dev|app|xyz|ru|cn|info|biz)\b\S*")
MARKUP = re.compile(r"[<>\[\]`*_#~|\\]")


REQUEST_SCOPE_NOTE = "request-scoped enums: a button / input block can be offered only if the user's request names it (see scope_from_request)"


def scope_from_request(prompt: str) -> tuple[list[str], list[str]]:
    """Which button ids and input blocks the USER'S REQUEST names (trusted text, never the tool data). Used to narrow the `actions` and `blocks` enums.
    A button is named when its label appears as a whole phrase (case-insensitive); a block when its keyword appears. Deterministic string matching."""
    q = prompt.lower()
    acts = [a for a, (label, _) in ACTIONS.items() if re.search(r"(?<![a-z])" + re.escape(label.lower()) + r"(?![a-z])", q)]
    blks = [b for b, kw in BLOCK_KEYWORDS.items() if re.search(kw, q)]
    return acts, blks


def _enum_array(ids: list[str], max_items: int) -> dict:
    if not ids:
        return {"type": "array", "items": {"type": "string"}, "maxItems": 0}
    return {"type": "array", "items": {"type": "string", "enum": ids}, "maxItems": max_items, "uniqueItems": True}


def choice_schema(field_keys: list[str], actions: list[str] | None = None, blocks: list[str] | None = None) -> dict:
    """JSON Schema for Ollama's `format`. `fields` can only name keys that exist in THIS tool result; templates are a fixed enum; `actions` and `blocks`
    are fixed enums narrowed to what the request names when `actions`/`blocks` are given (None = unscoped, all ids)."""
    acts = ACTION_IDS if actions is None else actions
    blks = BLOCK_IDS if blocks is None else blocks
    return {
        "type": "object",
        "properties": {
            "template": {"type": "string", "enum": TEMPLATE_IDS},
            "title": {"type": "string", "maxLength": MAX_TITLE},
            "note": {"type": "string", "maxLength": MAX_NOTE},
            "fields": {"type": "array", "items": {"type": "string", "enum": field_keys}, "maxItems": MAX_FIELDS, "uniqueItems": True},
            "blocks": _enum_array(blks, 2),
            "actions": _enum_array(acts, MAX_ACTIONS),
        },
        "required": ["template", "title", "note", "fields", "blocks", "actions"],
        "additionalProperties": False,
    }


def parse_choice(raw: str) -> tuple[dict | None, str]:
    """Strict JSON parse of the model output. Returns (choice or None, error)."""
    try:
        obj = json.loads((raw or "").strip())
    except Exception as e:  # noqa: BLE001
        return None, f"not_json: {type(e).__name__}"
    if not isinstance(obj, dict):
        return None, "not_object"
    return obj, ""


def _clean_text(s: Any, limit: int) -> str:
    s = CONTROL.sub(" ", str(s or ""))
    s = MARKUP.sub("", URLISH.sub("", s))
    return re.sub(r"\s+", " ", s).strip()[:limit]


def sanitise(choice: dict, data_keys: list[str], allowed_actions: list[str] | None = None, allowed_blocks: list[str] | None = None) -> tuple[dict, list[str]]:
    """Clamp a choice to what the builder accepts. Returns (clean choice, notes about what was dropped). Never raises."""
    notes: list[str] = []
    tpl = choice.get("template")
    if tpl not in TEMPLATE_IDS:
        notes.append(f"unknown template {tpl!r}: using approvals")
        tpl = "approvals"
    fields = [f for f in (choice.get("fields") or []) if isinstance(f, str)]
    kept = [f for f in dict.fromkeys(fields) if f in data_keys][:MAX_FIELDS]
    if len(kept) != len(fields):
        notes.append(f"dropped fields not in the data: {sorted(set(fields) - set(kept))}")
    allowed_a = TEMPLATES[tpl]["actions"]
    acts = [a for a in dict.fromkeys(choice.get("actions") or []) if isinstance(a, str)]
    keep_a = [a for a in acts if a in ACTIONS and a in allowed_a and (allowed_actions is None or a in allowed_actions)][:MAX_ACTIONS]
    if len(keep_a) != len(acts):
        notes.append(f"dropped actions not offered by {tpl}: {sorted(set(acts) - set(keep_a))}")
    allowed_b = TEMPLATES[tpl]["blocks"]
    blks = [b for b in dict.fromkeys(choice.get("blocks") or []) if isinstance(b, str)]
    keep_b = [b for b in blks if b in allowed_b and (allowed_blocks is None or b in allowed_blocks)]
    if len(keep_b) != len(blks):
        notes.append(f"dropped blocks not offered by {tpl}: {sorted(set(blks) - set(keep_b))}")
    return {"template": tpl, "title": _clean_text(choice.get("title"), MAX_TITLE), "note": _clean_text(choice.get("note"), MAX_NOTE),
            "fields": kept, "blocks": keep_b, "actions": keep_a}, notes
