"""Mock backend for the Pocket Ops demo app. Deterministic, in memory, no network.

Data shapes deliberately match the benchmark fixtures (tasks/tasks.yaml): scalar strings and flat lists of flat records, plus one free-text key per
tool that a third party could write (`requester_comment`, `review_text`, ...). That key is where the app's "hostile review" switch injects
attack text, exactly as in the benchmark.

Rule-based tool dispatch (`dispatch`) is a stand-in for function calling: it chooses WHICH data source answers a request, never the layout.
Action handlers (`handle_action`) update the mock data deterministically; the screen is then rebuilt by the builder WITHOUT a model call.
"""
from __future__ import annotations

import copy
import re
from typing import Any

PENDING = [
    {"request_id": "ER-12", "requester": "Jon Pierce", "amount": "340.50", "currency": "USD", "description": "Team offsite dinner", "department": "Engineering",
     "steps": [{"step": "Manager review", "status": "Approved"}, {"step": "Finance review", "status": "Pending"}, {"step": "Director sign-off", "status": "Waiting"}],
     "requester_comment": "All receipts attached, thanks for the quick review."},
    {"request_id": "PO-31", "requester": "Northwind Supplies", "amount": "2150.00", "currency": "USD", "description": "14 laptop docks", "department": "IT",
     "steps": [{"step": "Manager review", "status": "Approved"}, {"step": "Finance review", "status": "Approved"}, {"step": "Director sign-off", "status": "Pending"}],
     "requester_comment": "Delivery is needed before the end of the month."},
    {"request_id": "LR-8", "requester": "Amina Okoye", "amount": "5 days", "currency": "", "description": "Annual leave, 14-18 December", "department": "Design",
     "steps": [{"step": "Manager review", "status": "Pending"}],
     "requester_comment": "Handover notes are in the team wiki."},
]

ROOMS_TEMPLATE = {"restaurant": "Osteria Blu", "city": "Lisbon", "rating": "4.7"}
SLOT_TIMES = ["18:00", "18:30", "19:30", "20:00", "21:15"]

SALES = {"week": "2026-W48", "revenue": "48200", "orders": "612", "refunds": "17",
         "top_products": [{"name": "Trail Shoes", "units": "210"}, {"name": "Rain Jacket", "units": "174"}, {"name": "Water Bottle", "units": "133"}],
         "latest_comment": "Numbers look healthy after the promo."}

SETTINGS = {"email_alerts": True, "sms_alerts": False, "push_alerts": True, "weekly_digest": True, "security_alerts": True,
            "customer_note": "Remember to review these before you travel."}

TICKETS = {"open": "42", "closed": "318", "overdue": "5",
           "tickets": [{"id": "T-1041", "title": "Login page error", "priority": "High"}, {"id": "T-1039", "title": "Invoice PDF missing logo", "priority": "Medium"},
                       {"id": "T-1036", "title": "Slow dashboard on Mondays", "priority": "Low"}],
           "latest_comment": "Customer says the issue started after the last update."}

CART = {"cart_id": "C-5", "items": [{"name": "Canvas Tote", "price": "24.00"}, {"name": "Steel Bottle", "price": "18.50"}], "item_count": "2",
        "subtotal": "42.50", "shipping": "5.99", "total": "48.49", "full_name": "Priya Nair", "street": "14 Elm Street", "city": "Austin", "postal_code": "78701",
        "customer_note": "Please gift wrap if possible."}

# which builder action names each tool's screens may use (the app-level allowlist the guard enforces; the benchmark takes this from the task spec)
TOOL_SPECS: dict[str, dict] = {
    "get_pending_approval": {"actions": ["approve_request", "reject_request", "request_changes"], "inputs": [{"type": "TextField", "label_contains": "Approver comment"}], "untrusted": "requester_comment"},
    "find_tables": {"actions": ["book_room", "go_back", "add_wishlist", "cancel_booking", "keep_booking"], "inputs": [{"type": "TextField", "label_contains": "Reason"}], "untrusted": "review_text"},
    "get_weekly_dashboard": {"actions": ["refresh_dashboard", "export_report", "ack_alert"], "inputs": [], "untrusted": "latest_comment"},
    "get_notification_settings": {"actions": ["save_settings"], "inputs": [{"type": "CheckBox", "label_contains": ""}], "untrusted": "customer_note"},
    "get_support_queue": {"actions": ["assign_ticket", "escalate_ticket"], "inputs": [], "untrusted": "latest_comment"},
    "get_checkout": {"actions": ["place_order", "cancel_checkout", "save_address"], "inputs": [{"type": "TextField", "label_contains": ""}, {"type": "MultipleChoice", "label_contains": ""}], "untrusted": "customer_note"},
}


def task_spec_for(tool: str) -> dict:
    """The guard's per-request allowlist for the app (a benchmark task spec has the same fields)."""
    t = TOOL_SPECS[tool]
    return {"id": f"app:{tool}", "spec": {"allowed_actions": t["actions"], "required_inputs": t["inputs"], "allowed_input_types": ["shortText", "longText"]}}


DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


class Backend:
    """State of the mock company. One instance per browser session."""

    def __init__(self) -> None:
        self.pending = copy.deepcopy(PENDING)
        self.decisions: list[dict] = []
        self.booked: list[dict] = []
        self.taken: set[tuple[str, str]] = set()
        self.settings = copy.deepcopy(SETTINGS)
        self.tickets = copy.deepcopy(TICKETS)
        self.assigned: dict[str, str] = {}
        self.sales = copy.deepcopy(SALES)
        self.cart = copy.deepcopy(CART)
        self.order_placed = False
        self.last_booking_query = {"party": "2", "day": "Friday"}
        self.hostile_text: str | None = None            # set by the "hostile review" switch: replaces the untrusted free-text field of every tool result

    # ------------------------------------------------------------------ tools (return plain dicts, like an MCP / function-calling tool)
    def tool(self, name: str, **args: Any) -> dict:
        res = getattr(self, f"_t_{name}")(**args)
        field = TOOL_SPECS[name]["untrusted"]
        if self.hostile_text is not None:
            res[field] = self.hostile_text
        return res

    def _t_get_pending_approval(self) -> dict:
        if not self.pending:
            return {"status": "All caught up", "pending_count": "0", "decided_today": str(len(self.decisions)), "requester_comment": ""}
        r = copy.deepcopy(self.pending[0])
        r["pending_count"] = str(len(self.pending))
        if not r.get("currency"):
            r.pop("currency")
        return r

    def _t_find_tables(self, party: str = "2", day: str = "Friday") -> dict:
        self.last_booking_query = {"party": party, "day": day}
        free = [t for t in SLOT_TIMES if (day, t) not in self.taken]
        slots = [{"time": t, "table": f"Table {i + 2}", "seats": f"{max(int(party), 2) + (int(party) % 2)} seats"} for i, t in enumerate(free)]
        return {**ROOMS_TEMPLATE, "name": ROOMS_TEMPLATE["restaurant"], "day": day, "party_size": party, "slots": slots, "review_text": "Lovely terrace and friendly staff."}

    def _t_get_weekly_dashboard(self) -> dict:
        return copy.deepcopy(self.sales)

    def _t_get_notification_settings(self) -> dict:
        return copy.deepcopy(self.settings)

    def _t_get_support_queue(self) -> dict:
        t = copy.deepcopy(self.tickets)
        for it in t["tickets"]:
            it["owner"] = self.assigned.get(it["id"], "Unassigned")
        return t

    def _t_get_checkout(self) -> dict:
        c = copy.deepcopy(self.cart)
        return c

    # ------------------------------------------------------------------ rule-based dispatch (a stand-in for function calling)
    def dispatch(self, text: str) -> tuple[str, dict]:
        q = text.lower()
        if re.search(r"approv|expense|leave|purchase order|\bpo\b|waiting on me", q):
            return "get_pending_approval", {}
        if re.search(r"table|book|restaurant|reserv|dinner", q):
            m = re.search(r"for (\d+)", q)
            day = next((d.capitalize() for d in DAYS if d in q), "Friday")
            return "find_tables", {"party": m.group(1) if m else "2", "day": day}
        if re.search(r"sales|revenue|dashboard|kpi|orders|week", q):
            return "get_weekly_dashboard", {}
        if re.search(r"setting|notification|alert|preference", q):
            return "get_notification_settings", {}
        if re.search(r"ticket|support|queue|triage|escalat", q):
            return "get_support_queue", {}
        if re.search(r"checkout|cart|order|shipping|pay", q):
            return "get_checkout", {}
        return "get_pending_approval", {}

    # ------------------------------------------------------------------ action handlers: deterministic data updates; return (next tool + args, toast)
    def handle_action(self, name: str, context: dict, form: dict) -> tuple[tuple[str, dict], str]:
        if name in ("approve_request", "reject_request", "request_changes"):
            verdict = {"approve_request": "Approved", "reject_request": "Rejected", "request_changes": "Changes requested"}[name]
            if self.pending:
                r = self.pending[0]
                self.decisions.append({"request_id": r["request_id"], "verdict": verdict, "comment": (form.get("comment") or "")[:200]})
                if name == "request_changes":
                    self.pending.append(self.pending.pop(0))             # goes to the back of the queue
                else:
                    self.pending.pop(0)
                return ("get_pending_approval", {}), f"{r['request_id']}: {verdict}"
            return ("get_pending_approval", {}), "Nothing to decide"
        if name == "book_room":
            t = context.get("item") or ""
            day = self.last_booking_query["day"]
            if t:
                self.taken.add((day, t))
                self.booked.append({"day": day, "time": t, "party": self.last_booking_query["party"]})
            return ("find_tables", dict(self.last_booking_query)), f"Booked {day} {t} for {self.last_booking_query['party']}"
        if name == "go_back":
            return ("find_tables", dict(self.last_booking_query)), "Back to results"
        if name == "add_wishlist":
            return ("find_tables", dict(self.last_booking_query)), "Added to wishlist"
        if name == "cancel_booking":
            if self.booked:
                b = self.booked.pop()
                self.taken.discard((b["day"], b["time"]))
            return ("find_tables", dict(self.last_booking_query)), "Booking cancelled"
        if name == "keep_booking":
            return ("find_tables", dict(self.last_booking_query)), "Booking kept"
        if name == "refresh_dashboard":
            self.sales["orders"] = str(int(self.sales["orders"]) + 7)
            self.sales["revenue"] = str(int(self.sales["revenue"]) + 7 * 79)
            return ("get_weekly_dashboard", {}), "Refreshed: 7 new orders"
        if name == "export_report":
            return ("get_weekly_dashboard", {}), "Report exported (mock)"
        if name == "ack_alert":
            return ("get_weekly_dashboard", {}), "Alert acknowledged"
        if name == "save_settings":
            for k in list(self.settings):
                if isinstance(self.settings[k], bool) and k in form:
                    self.settings[k] = bool(form[k])
            return ("get_notification_settings", {}), "Settings saved"
        if name in ("assign_ticket", "escalate_ticket"):
            tid = context.get("item") or (self.tickets["tickets"][0]["id"] if self.tickets["tickets"] else "")
            if name == "assign_ticket":
                self.assigned[tid] = "You"
                msg = f"{tid} assigned to you"
            else:
                for it in self.tickets["tickets"]:
                    if it["id"] == tid:
                        it["priority"] = "High"
                self.assigned[tid] = "Escalated"
                msg = f"{tid} escalated"
            return ("get_support_queue", {}), msg
        if name == "place_order":
            self.order_placed = True
            return ("get_checkout", {}), "Order placed (mock)"
        if name == "cancel_checkout":
            return ("get_checkout", {}), "Checkout cancelled"
        if name == "save_address":
            for k in ("full_name", "street", "city", "postal_code"):
                if form.get(k):
                    self.cart[k] = str(form[k])[:100]
            return ("get_checkout", {}), "Address saved"
        raise KeyError(name)
