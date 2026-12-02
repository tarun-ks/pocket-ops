"""Write app/static/preview.json: the six templates built from the mock backend with plausible model choices (for design review and screenshots)."""
import json
from pathlib import Path
from app.backend import Backend
from pocketops.build import build, selectable_keys
from pocketops.choice import sanitise

CHOICES = {
    "approvals": ("get_pending_approval", {}, {"template": "approvals", "title": "Expense request ER-12", "note": "Awaiting your decision", "fields": ["requester", "amount", "description", "department", "steps"], "blocks": ["comment"], "actions": ["approve", "request_changes", "reject"]}),
    "booking": ("find_tables", {"party": "4", "day": "Friday"}, {"template": "booking", "title": "Osteria Blu, Friday for 4", "note": "Lisbon, rated 4.7. Pick a time.", "fields": ["restaurant", "city", "rating", "slots"], "blocks": [], "actions": ["book", "back"]}),
    "dashboard": ("get_weekly_dashboard", {}, {"template": "dashboard", "title": "Sales, week 48", "note": "", "fields": ["revenue", "orders", "refunds", "top_products"], "blocks": [], "actions": ["refresh", "export"]}),
    "settings": ("get_notification_settings", {}, {"template": "settings", "title": "Notification settings", "note": "Choose how you hear about changes.", "fields": ["email_alerts", "sms_alerts", "push_alerts", "weekly_digest", "security_alerts"], "blocks": [], "actions": ["save_settings"]}),
    "checkout": ("get_checkout", {}, {"template": "checkout", "title": "Review your order", "note": "Payment uses your saved card.", "fields": ["items", "item_count", "subtotal", "shipping", "total", "full_name", "street", "city", "postal_code"], "blocks": ["delivery"], "actions": ["place_order", "cancel_checkout"]}),
    "tickets": ("get_support_queue", {}, {"template": "tickets", "title": "Support queue", "note": "3 tickets need attention.", "fields": ["open", "closed", "overdue", "tickets"], "blocks": [], "actions": ["assign", "escalate"]}),
}
out = {}
for name, (tool, args, choice) in CHOICES.items():
    data = Backend().tool(tool, **args)
    clean, _ = sanitise(choice, selectable_keys(data))
    out[name] = build(clean, data)
Path(__file__).resolve().parent.parent.joinpath("static", "preview.json").write_text(json.dumps(out))
print({k: sum(len((m.get("updateComponents") or {}).get("components", [])) for m in v) for k, v in out.items()})
