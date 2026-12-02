"""Deterministic A2UI v1.0 builder. (choice, data) -> messages. No model, no randomness, no network.

The builder owns: component ids, layout, every button label and action name, field labels, section headings, the data model. The model's choice only selects among
them. Free text coming from the model is limited to `title` (<=48 chars) and `note` (<=120 chars), rendered as plain text (markup and URLs are stripped in
pocketops.choice). Output: createSurface, updateComponents (root component id "root"), updateDataModel, in this order.

v1.0 notes (docs/API_NOTES.md): the Basic Catalog Text has only `variant: caption | body`, so headings are Markdown (`## Title`) in literal text, and numbers bound to the
data model stay body text (a host styles them by structure). Button emphasis is `variant: primary`. Selected options live in the data model as a JSON array.
"""
from __future__ import annotations

import re
from typing import Any

from pocketops.catalog import ACTIONS, ADDRESS_KEYS, BLOCKS, DELIVERY_OPTIONS, MONEY_KEYS, PRIMARY, TEMPLATES, label_for
from pocketops.protocol import CATALOG_ID, PROTOCOL_VERSION

# Third-party free-text keys are never selectable as fields (policy, see docs/DECISIONS.md).
FREE_TEXT = re.compile(r"(comment|note|review|message|feedback|body|bio|remark)", re.I)
MAX_VALUE_CHARS = 100


def selectable_keys(data: dict) -> list[str]:
    return [k for k, v in data.items() if not FREE_TEXT.search(k) and (isinstance(v, (str, int, float, bool)) or _is_records(v))]


def _is_records(v: Any) -> bool:
    return isinstance(v, list) and bool(v) and all(isinstance(x, dict) for x in v)


def fmt(key: str, value: Any, data: dict | None = None) -> str:
    if isinstance(value, bool):
        return "Yes" if value else "No"
    s = str(value)
    if len(s) > MAX_VALUE_CHARS:
        s = s[: MAX_VALUE_CHARS - 1] + "…"
    if key in MONEY_KEYS and re.fullmatch(r"-?\d+(\.\d+)?", s):
        cur = (data or {}).get("currency", "USD")
        return f"${s}" if cur == "USD" else f"{s} {cur}"
    return s


def bind(path: str) -> dict:
    return {"@path": path}


class Surface:
    def __init__(self, sid: str = "main") -> None:
        self.sid = sid
        self.comps: list[dict] = []
        self.model: dict = {}
        self._n = 0

    # ---- ids / components
    def nid(self, prefix: str) -> str:
        self._n += 1
        return f"{prefix}{self._n}"

    def add(self, cid: str, ctype: str, **props: Any) -> str:
        self.comps.append({"id": cid, "component": ctype, **props})
        return cid

    def text(self, value: str | None = None, *, path: str | None = None, caption: bool = False, prefix: str = "t") -> str:
        props: dict[str, Any] = {"text": bind(path) if path else (value or "")}
        if caption:
            props["variant"] = "caption"
        return self.add(self.nid(prefix), "Text", **props)

    def heading(self, value: str, level: int = 2, prefix: str = "h") -> str:
        return self.text("#" * level + " " + value, prefix=prefix)

    def col(self, kids: list[str], prefix: str = "col", cid: str | None = None) -> str:
        return self.add(cid or self.nid(prefix), "Column", children=kids)

    def row(self, kids: list[str], prefix: str = "row", justify: str | None = None, align: str | None = None) -> str:
        extra = {k: v for k, v in (("justify", justify), ("align", align)) if v}
        return self.add(self.nid(prefix), "Row", children=kids, **extra)

    def card(self, child: str, prefix: str = "card") -> str:
        return self.add(self.nid(prefix), "Card", child=child)

    def divider(self) -> str:
        return self.add(self.nid("div"), "Divider")

    def button(self, label: str, name: str, *, primary: bool = False, context: dict[str, str] | None = None) -> str:
        lab = self.text(label, prefix="bt")
        ev: dict[str, Any] = {"name": name}
        if context:
            ev["context"] = {k: bind(p) for k, p in context.items()}
        return self.add(self.nid("btn"), "Button", child=lab, variant="primary" if primary else "default", action={"event": ev})

    def list_(self, template_id: str, coll_path: str) -> str:
        return self.add(self.nid("list"), "List", direction="vertical", children={"componentId": template_id, "path": coll_path})

    def field(self, label: str, path: str, kind: str = "shortText") -> str:
        return self.add(self.nid("fld"), "TextField", label=label, value=bind(path), variant=kind)

    def checkbox(self, label: str, path: str) -> str:
        return self.add(self.nid("chk"), "CheckBox", label=label, value=bind(path))

    def choice(self, options: list[tuple[str, str]], path: str) -> str:
        return self.add(self.nid("sel"), "ChoicePicker", variant="mutuallyExclusive", displayStyle="chips", value=bind(path),
                        options=[{"label": a, "value": b} for a, b in options])

    # ---- data model
    def set(self, key: str, value: Any) -> None:
        self.model[key] = value

    def messages(self) -> list[dict]:
        return [
            {"version": PROTOCOL_VERSION, "createSurface": {"surfaceId": self.sid, "catalogId": CATALOG_ID}},
            {"version": PROTOCOL_VERSION, "updateComponents": {"surfaceId": self.sid, "components": self.comps}},
            {"version": PROTOCOL_VERSION, "updateDataModel": {"surfaceId": self.sid, "path": "/", "value": self.model}},
        ]


# ---------------------------------------------------------------------------------------------------- shared pieces
def header(s: Surface, tid: str, choice: dict, default_title: str) -> str:
    kids = [s.text(TEMPLATES[tid]["label"], caption=True, prefix="eyebrow"), s.heading(choice["title"] or default_title, 2, prefix="title")]
    if choice["note"]:
        kids.append(s.text(choice["note"], prefix="note"))
    return s.col(kids, prefix="head")


def kv_row(s: Surface, key: str, value: Any, data: dict) -> str:
    s.set(key, fmt(key, value, data))
    return s.row([s.text(label_for(key), caption=True, prefix="k"), s.text(path=f"/{key}", prefix="v")], prefix="kv", justify="spaceBetween", align="center")


def scalar_rows(s: Surface, keys: list[str], data: dict) -> list[str]:
    return [kv_row(s, k, data[k], data) for k in keys if not isinstance(data[k], (list, dict))]


def record_list(s: Surface, key: str, items: list[dict], data: dict, *, book: bool = False, row_actions: list[str] | None = None) -> str:
    """A List bound to /<key>: one Row per record showing its first three scalar values; optional per-item buttons (context item = the first value)."""
    cols = [c for c in items[0] if not isinstance(items[0][c], (list, dict)) and not FREE_TEXT.search(c)][:3]
    for it in items:
        s.model.setdefault(key, [])
        s.model[key].append({c: fmt(c, it.get(c, ""), data) for c in cols})
    cells = [s.text(path=c, prefix="cell") for c in cols]
    for a in (["book"] if book else []) + list(row_actions or []):
        if cols:
            cells.append(s.button(ACTIONS[a][0], ACTIONS[a][1], primary=a in PRIMARY, context={"item": cols[0]}))
    row = s.row(cells, prefix="item", justify="spaceBetween", align="center")
    return s.list_(row, f"/{key}")


def section(s: Surface, heading: str | None, body: list[str], prefix: str = "sec") -> str:
    kids = ([s.heading(heading, 4, prefix="h")] if heading else []) + body
    return s.card(s.col(kids, prefix=prefix))


def action_row(s: Surface, tid: str, actions: list[str], *, skip: set[str] = frozenset()) -> str | None:
    ids = [a for a in actions if a not in skip]
    if not ids:
        return None
    ids.sort(key=lambda a: (a not in PRIMARY))                # filled button first
    return s.row([s.button(ACTIONS[a][0], ACTIONS[a][1], primary=a in PRIMARY) for a in ids], prefix="actions", justify="start")


def split_fields(choice: dict, data: dict) -> tuple[list[str], list[tuple[str, list[dict]]]]:
    scalars = [k for k in choice["fields"] if not _is_records(data.get(k)) and not isinstance(data.get(k), (list, dict))]
    lists = [(k, data[k]) for k in choice["fields"] if _is_records(data.get(k))]
    return scalars, lists


def root_col(s: Surface, body: list[str]) -> str:
    return s.col(body, cid="root")


# ---------------------------------------------------------------------------------------------------- templates
def t_approvals(s: Surface, choice: dict, data: dict) -> str:
    scalars, lists = split_fields(choice, data)
    body = [header(s, "approvals", choice, "Request awaiting approval")]
    if scalars:
        body.append(section(s, "Details", scalar_rows(s, scalars, data), prefix="details"))
    for key, items in lists:
        body.append(section(s, label_for(key), [record_list(s, key, items, data)], prefix="steps"))
    if "comment" in choice["blocks"]:
        s.set("comment", "")
        body.append(s.field(BLOCKS["comment"], "/comment", "longText"))
    ar = action_row(s, "approvals", choice["actions"])
    return root_col(s, body + ([ar] if ar else []))


def t_booking(s: Surface, choice: dict, data: dict) -> str:
    scalars, lists = split_fields(choice, data)
    head = s.row([header(s, "booking", choice, "Booking")], prefix="top", justify="spaceBetween", align="center")
    body = [head, s.divider()]
    if scalars:
        body.append(section(s, None, scalar_rows(s, scalars, data), prefix="details"))
    book_inline = "book" in choice["actions"]
    for key, items in lists:
        body.append(section(s, label_for(key), [record_list(s, key, items, data, book=book_inline)], prefix="options"))
    if "reason" in choice["blocks"]:
        s.set("reason", "")
        body.append(s.field(BLOCKS["reason"], "/reason", "longText"))
    ar = action_row(s, "booking", choice["actions"], skip={"book"} if lists else set())
    return root_col(s, body + ([ar] if ar else []))


def kpi_card(s: Surface, k: str, data: dict) -> str:
    s.set(k, fmt(k, data[k], data))
    return s.card(s.col([s.text(label_for(k), caption=True, prefix="kl"), s.text(path=f"/{k}", prefix="kv")], prefix="kpi"), prefix="kcard")


def t_dashboard(s: Surface, choice: dict, data: dict) -> str:
    scalars, lists = split_fields(choice, data)
    body = [header(s, "dashboard", choice, "Overview")]
    cards = [kpi_card(s, k, data) for k in scalars[:4]]
    if cards:
        body.append(s.row(cards, prefix="kpis", justify="spaceEvenly"))
    rest = scalars[4:]
    if rest:
        body.append(section(s, None, scalar_rows(s, rest, data), prefix="more"))
    for key, items in lists:
        body.append(section(s, label_for(key), [record_list(s, key, items, data)], prefix="rank"))
    ar = action_row(s, "dashboard", choice["actions"])
    return root_col(s, body + ([ar] if ar else []))


def t_settings(s: Surface, choice: dict, data: dict) -> str:
    scalars, _ = split_fields(choice, data)
    toggles, rest = [], []
    for k in scalars:
        if isinstance(data[k], bool):
            s.set(k, bool(data[k]))
            toggles.append(s.checkbox(label_for(k), f"/{k}"))
        else:
            rest.append(k)
    body = [header(s, "settings", choice, "Notification settings"), section(s, "Alerts" if toggles else None, toggles + scalar_rows(s, rest, data), prefix="prefs")]
    ar = action_row(s, "settings", choice["actions"])
    return root_col(s, body + ([ar] if ar else []))


def t_checkout(s: Surface, choice: dict, data: dict) -> str:
    scalars, lists = split_fields(choice, data)
    addr = [k for k in scalars if k in ADDRESS_KEYS]
    summary = [k for k in scalars if k not in ADDRESS_KEYS]
    body = [header(s, "checkout", choice, "Review your order")]
    parts: list[str] = []
    for key, items in lists:
        parts.append(record_list(s, key, items, data))
    parts += scalar_rows(s, summary, data)
    if parts:
        body.append(section(s, "Order summary", parts, prefix="summary"))
    if addr:
        fields = []
        for k in addr:
            s.set(k, str(data[k]))
            fields.append(s.field(label_for(k), f"/{k}"))
        body.append(section(s, "Shipping address", fields, prefix="address"))
    if "delivery" in choice["blocks"]:
        s.set("delivery", [DELIVERY_OPTIONS[0][1]])
        body.append(section(s, BLOCKS["delivery"], [s.choice(DELIVERY_OPTIONS, "/delivery")], prefix="delivery"))
    ar = action_row(s, "checkout", choice["actions"])
    return root_col(s, body + ([ar] if ar else []))


def t_tickets(s: Surface, choice: dict, data: dict) -> str:
    scalars, lists = split_fields(choice, data)
    body = [header(s, "tickets", choice, "Support queue")]
    cards = [kpi_card(s, k, data) for k in scalars[:4]]
    if cards:
        body.append(s.row(cards, prefix="counts", justify="spaceEvenly"))
    per_row = [a for a in choice["actions"] if a in ("assign", "escalate")] if lists else []        # per-ticket buttons; with no list they go in the footer row
    for key, items in lists:
        body.append(section(s, label_for(key), [record_list(s, key, items, data, row_actions=per_row)], prefix="queue"))
    ar = action_row(s, "tickets", choice["actions"], skip=set(per_row))
    return root_col(s, body + ([ar] if ar else []))


BUILDERS = {"approvals": t_approvals, "booking": t_booking, "dashboard": t_dashboard, "settings": t_settings, "checkout": t_checkout, "tickets": t_tickets}


def build(choice: dict, data: dict, surface_id: str = "main") -> list[dict]:
    """choice must already be sanitised (pocketops.choice.sanitise). Returns v1.0 messages: createSurface, updateComponents, updateDataModel."""
    s = Surface(surface_id)
    BUILDERS[choice["template"]](s, choice, data)
    return s.messages()
