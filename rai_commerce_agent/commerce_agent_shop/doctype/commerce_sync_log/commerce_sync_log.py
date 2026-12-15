from frappe.model.document import Document


class CommerceSyncLog(Document):
    """Written by sync and import code only; tenants read it. Purged after 30 days."""
