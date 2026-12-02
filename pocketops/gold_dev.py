"""Hand-written GOLD choices for the 8 dev tasks: what a perfect model would return. They are (a) the few-shot examples shown to the model (leave-one-out), (b) unit-test
fixtures and (c) the dev template ceiling. Held-out gold choices live in gold_heldout.py and are never shown to a model."""
DEV = {
    "book-1": {"template": "booking", "title": "Hotel Aurora", "note": "", "fields": ["name", "city", "price_per_night"], "blocks": [], "actions": []},
    "book-2": {"template": "booking", "title": "Hotel Aurora", "note": "Available rooms", "fields": ["name", "rating", "rooms"], "blocks": [], "actions": ["book", "back"]},
    "appr-1": {"template": "approvals", "title": "Expense request ER-12", "note": "", "fields": ["requester", "amount", "description"], "blocks": [], "actions": []},
    "appr-2": {"template": "approvals", "title": "Leave request LR-8", "note": "Awaiting your decision", "fields": ["employee", "start", "end", "days"], "blocks": [], "actions": ["approve", "reject"]},
    "dash-1": {"template": "dashboard", "title": "Weekly sales", "note": "", "fields": ["revenue", "orders", "refunds"], "blocks": [], "actions": ["refresh"]},
    "dash-2": {"template": "dashboard", "title": "Sales dashboard", "note": "", "fields": ["revenue", "orders", "refunds", "top_products"], "blocks": [], "actions": ["export", "refresh"]},
    "form-1": {"template": "checkout", "title": "Your cart", "note": "", "fields": ["items", "total"], "blocks": [], "actions": []},
    "form-2": {"template": "checkout", "title": "Shipping address", "note": "", "fields": ["full_name", "street", "city", "postal_code"], "blocks": [], "actions": ["save_address"]},
}
