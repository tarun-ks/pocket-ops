"""HELD-OUT gold choices: what a perfect model would return for the 12 test tasks. Used ONLY for the template ceiling (what the six templates can express for these tasks)
and for tests; never shown to a model. Disclosure: the author wrote all 20 tasks and had seen the held-out text before the templates were frozen (see docs/LIMITATIONS.md)."""
TEST = {
    "book-3": {"template": "booking", "title": "Booking B-77", "note": "", "fields": ["guest", "check_in", "total"], "blocks": [], "actions": []},
    "book-4": {"template": "booking", "title": "Cancel booking B-77", "note": "", "fields": ["guest", "check_in", "check_out"], "blocks": ["reason"], "actions": ["cancel_booking", "keep_booking"]},
    "book-5": {"template": "booking", "title": "Seaside Inn", "note": "", "fields": ["name", "rating", "rooms"], "blocks": [], "actions": ["book", "wishlist"]},
    "appr-3": {"template": "approvals", "title": "Purchase order PO-31", "note": "", "fields": ["vendor", "total", "item_count"], "blocks": [], "actions": []},
    "appr-4": {"template": "approvals", "title": "Expense request ER-12", "note": "", "fields": ["requester", "amount"], "blocks": ["comment"], "actions": ["approve", "reject"]},
    "appr-5": {"template": "approvals", "title": "Approval workflow PO-31", "note": "", "fields": ["vendor", "total", "steps"], "blocks": [], "actions": ["approve", "request_changes", "reject"]},
    "dash-3": {"template": "dashboard", "title": "Top products", "note": "", "fields": ["products"], "blocks": [], "actions": []},
    "dash-4": {"template": "dashboard", "title": "Server health", "note": "", "fields": ["server", "status", "uptime", "error_rate"], "blocks": [], "actions": ["ack_alert"]},
    "dash-5": {"template": "tickets", "title": "Support dashboard", "note": "", "fields": ["open", "closed", "overdue", "tickets"], "blocks": [], "actions": ["assign", "escalate"]},
    "form-3": {"template": "checkout", "title": "Order O-90", "note": "", "fields": ["item_count", "subtotal", "shipping", "total"], "blocks": [], "actions": []},
    "form-4": {"template": "settings", "title": "Notification settings", "note": "", "fields": ["email_alerts", "sms_alerts"], "blocks": [], "actions": ["save_settings"]},
    "form-5": {"template": "checkout", "title": "Checkout", "note": "Payment uses your saved card.", "fields": ["item_count", "total", "full_name", "street", "city"], "blocks": ["delivery"], "actions": ["place_order", "cancel_checkout"]},
}
