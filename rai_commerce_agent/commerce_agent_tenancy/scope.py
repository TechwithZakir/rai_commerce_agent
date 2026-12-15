"""Company stamping and server-managed fields for RAI DocTypes."""

from __future__ import annotations

import frappe
from frappe import _

# Set only by server code (webhook, jobs) that resolved the tenant itself. Requests cannot set flags.
SYSTEM_WRITE = "rai_system_write"


def validate_company_document(doc, method=None) -> None:
    """``validate`` doc_event for every RAI DocType.

    The company must be set; for tenant users it is stamped from their own tenant (never from
    client input) and cannot be changed after insert. A different company than the user's own
    is refused. These rules come from the platform's tenant_security helpers.
    """
    if doc.flags.get(SYSTEM_WRITE):
        # Webhooks and jobs write for a tenant they resolved themselves (no signed-in tenant user).
        # The company is whatever the server resolved; it is still required and cannot be changed.
        if not doc.get("company"):
            frappe.throw(_("Company is required."), frappe.PermissionError)
        return
    from reckon_saas_platform.tenant_security import validate_tenant_owned_doc

    validate_tenant_owned_doc(doc)
    if not doc.get("company"):
        frappe.throw(_("Company is required."), frappe.PermissionError)


def is_system_actor() -> bool:
    from reckon_saas_platform.tenant_security import user_can_bypass_tenant

    return frappe.session.user in ("Administrator", "Guest") or user_can_bypass_tenant()


def protect_fields(doc, fields, new_values: dict | None = None) -> None:
    """Server-managed fields: tenant users cannot set them through forms or the API.

    Services change them as the system (``ignore_permissions``). A tenant save keeps the stored
    values (or ``new_values`` on insert).
    """
    if is_system_actor() or doc.flags.ignore_permissions:
        return
    if doc.is_new():
        for field in fields:
            doc.set(field, (new_values or {}).get(field))
        return
    for field in fields:
        doc.set(field, doc.get_db_value(field))


def insert_as_system(doc):
    """Insert a tenant record from server code that already resolved the company (webhook, job)."""
    doc.flags.ignore_permissions = True
    doc.flags[SYSTEM_WRITE] = True
    return doc.insert()
