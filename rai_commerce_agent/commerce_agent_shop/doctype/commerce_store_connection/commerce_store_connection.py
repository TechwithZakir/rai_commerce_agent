import frappe
from frappe import _
from frappe.model.document import Document

from rai_commerce_agent.commerce_agent_tenancy.scope import protect_fields

SERVER_MANAGED = ("sync_state", "last_sync_at", "last_error")


class CommerceStoreConnection(Document):
    """A tenant's product source. The credentials never leave the server."""

    def validate(self):
        protect_fields(self, SERVER_MANAGED, new_values={"sync_state": "idle"})
        if self.system_of_record:
            other = frappe.db.exists(
                "Commerce Store Connection",
                {"company": self.company, "system_of_record": 1, "name": ("!=", self.name)},
            )
            if other:
                frappe.throw(_("Only one store connection can be the system of record."))

    def as_dict(self, *args, **kwargs):
        data = super().as_dict(*args, **kwargs)
        if "credentials" in data:
            data["credentials"] = None
        return data
