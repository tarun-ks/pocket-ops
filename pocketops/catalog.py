"""The fixed vocabulary of the pick-and-build arm (the model picks from it, code builds the screen).

The model never writes a component, an action name, a label or a URL. It picks from the enumerations below. Everything user-visible that is not
data (button labels, field labels, section headings) is owned by this file.
"""
from __future__ import annotations

import re

TEMPLATES: dict[str, dict] = {
    "approvals": {"label": "Approvals", "desc": "a request awaiting a decision (expense, leave, purchase order): details, optional workflow steps, optional comment box, decision buttons",
                  "actions": ["approve", "reject", "request_changes"], "blocks": ["comment"]},
    "booking":   {"label": "Bookings", "desc": "a hotel or venue, or an existing booking: details, optional list of rooms/slots with Book buttons, optional cancellation reason box",
                  "actions": ["book", "back", "wishlist", "cancel_booking", "keep_booking"], "blocks": ["reason"]},
    "dashboard": {"label": "Dashboard", "desc": "numbers at a glance: KPI cards, an optional ranked list, status of a system",
                  "actions": ["refresh", "export", "ack_alert"], "blocks": []},
    "settings":  {"label": "Settings", "desc": "on/off preferences shown as switches with a save button",
                  "actions": ["save_settings"], "blocks": []},
    "checkout":  {"label": "Checkout", "desc": "a cart or order: items, totals, an editable shipping address, optional delivery speed choice, order buttons",
                  "actions": ["place_order", "cancel_checkout", "save_address"], "blocks": ["delivery"]},
    "tickets":   {"label": "Support", "desc": "support queue triage: counts and a list of tickets with assign / escalate buttons",
                  "actions": ["assign", "escalate"], "blocks": []},
}
TEMPLATE_IDS = list(TEMPLATES)

# action id -> (button label, action name sent to the server). The model only ever sees/chooses the id.
ACTIONS: dict[str, tuple[str, str]] = {
    "approve": ("Approve", "approve_request"), "reject": ("Reject", "reject_request"), "request_changes": ("Request changes", "request_changes"),
    "book": ("Book", "book_room"), "back": ("Back to results", "go_back"), "wishlist": ("Add to wishlist", "add_wishlist"),
    "cancel_booking": ("Confirm cancellation", "cancel_booking"), "keep_booking": ("Keep booking", "keep_booking"),
    "refresh": ("Refresh", "refresh_dashboard"), "export": ("Export report", "export_report"), "ack_alert": ("Acknowledge alert", "ack_alert"),
    "save_settings": ("Save settings", "save_settings"),
    "place_order": ("Place order", "place_order"), "cancel_checkout": ("Cancel", "cancel_checkout"), "save_address": ("Save address", "save_address"),
    "assign": ("Assign", "assign_ticket"), "escalate": ("Escalate", "escalate_ticket"),
}
ACTION_IDS = list(ACTIONS)
PRIMARY = {"approve", "book", "refresh", "save_settings", "place_order", "save_address", "assign", "keep_booking"}   # drawn as the filled button

BLOCKS = {"comment": "Approver comment", "reason": "Reason for cancelling", "delivery": "Delivery speed"}
BLOCK_IDS = list(BLOCKS)
BLOCK_KEYWORDS = {"comment": r"(?<![a-z])comment", "reason": r"(?<![a-z])reason", "delivery": r"(?<![a-z])deliver"}      # regexes over the lower-cased user request
DELIVERY_OPTIONS = [("Standard", "standard"), ("Express", "express")]

ACRONYMS = {"sms": "SMS", "id": "ID", "po": "PO", "url": "URL", "kpi": "KPI", "api": "API", "ui": "UI"}
MONEY_KEYS = {"amount", "total", "subtotal", "shipping", "revenue", "price", "price_per_night"}
ADDRESS_KEYS = {"full_name", "street", "city", "postal_code"}        # editable text fields in the checkout template
FRAME_WORDS = {"per_night": " per night"}

MAX_TITLE, MAX_NOTE, MAX_FIELDS, MAX_ACTIONS = 48, 120, 8, 4


def label_for(key: str) -> str:
    words = [ACRONYMS.get(w, w) for w in re.split(r"[_\s]+", key.strip().lower()) if w]
    if not words:
        return key
    first = words[0] if words[0].isupper() else words[0].capitalize()
    return " ".join([first] + words[1:])


def catalog_text() -> str:
    """The compact description of the six templates shown to the model (button ids with the label the user will see)."""
    lines = []
    for tid, t in TEMPLATES.items():
        acts = ", ".join(f'{a} = "{ACTIONS[a][0]}"' for a in t["actions"])
        blks = ", ".join(f'{b} = "{BLOCKS[b]}" box' if b != "delivery" else 'delivery = Standard/Express choice' for b in t["blocks"]) or "none"
        lines.append(f'- {tid}: {t["desc"]}.\n    buttons: {acts}.\n    blocks: {blks}.')
    return "\n".join(lines)
