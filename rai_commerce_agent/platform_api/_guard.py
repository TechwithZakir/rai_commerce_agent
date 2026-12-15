"""Shared checks for the owner's API. The company always comes from the session, never from the request."""

from __future__ import annotations

import frappe
from frappe import _

from rai_commerce_agent.commerce_agent_tenancy.context import get_tenant
from rai_commerce_agent.constants import ADMIN_ROLE, MANAGER_ROLE, SETTINGS, USER_ROLE


def company() -> str:
    if frappe.session.user == "Guest":
        frappe.throw(_("Please sign in."), frappe.PermissionError)
    name = vendor_company() if _bypass() else get_tenant()
    _ensure_settings(name)
    return name


def _ensure_settings(name: str) -> None:
    """A company that uses the Sales Agent gets its Commerce Settings the first time it opens a Commerce screen."""
    if not frappe.db.exists(SETTINGS, name):
        frappe.get_doc({"doctype": SETTINGS, "company": name}).insert(ignore_permissions=True)


def vendor_companies() -> list[dict]:
    """Companies a vendor administrator may look at: those with Commerce or Sales Agent settings."""
    names = set(frappe.get_all(SETTINGS, pluck="company"))
    if frappe.db.exists("DocType", "Sales Agent Settings"):
        names |= set(frappe.get_all("Sales Agent Settings", pluck="name"))
    return [
        {"name": n, "company_name": frappe.db.get_value("Company", n, "company_name") or n}
        for n in sorted(names)
    ]


def vendor_company() -> str:
    """A vendor user (Administrator, platform staff) has no tenant of their own, so they choose one.

    The choice is checked against the companies that really use the Commerce Agent. Tenant users never
    reach this: their company always comes from their own assignment."""
    choices = {c["name"] for c in vendor_companies()}
    chosen = frappe.form_dict.get("company")
    if chosen and chosen in choices:
        return chosen
    if chosen:
        frappe.throw(_("Not found."), frappe.DoesNotExistError)
    default = frappe.defaults.get_user_default("Company")
    if default in choices:
        return default
    if choices:
        return sorted(choices)[0]
    frappe.throw(_("No company uses the Commerce Agent yet."), frappe.PermissionError)


def _bypass() -> bool:
    """Vendor users (platform staff, and Administrator even when it holds an assignment) pick a company."""
    from reckon_saas_platform.tenant_security import user_can_bypass_tenant

    return frappe.session.user == "Administrator" or user_can_bypass_tenant()


def is_admin(company_name: str) -> bool:
    roles = set(frappe.get_roles())
    return _bypass() or ADMIN_ROLE in roles or f"Commerce Agent Admin - {company_name}" in roles


def is_staff(company_name: str) -> bool:
    roles = set(frappe.get_roles())
    return is_admin(company_name) or bool({MANAGER_ROLE, USER_ROLE} & roles)


def staff() -> str:
    """The caller's company, after checking they may use the Sales Agent (and so the Commerce screens)."""
    name = company()
    if not is_staff(name):
        frappe.throw(_("You do not have access to the Commerce Agent."), frappe.PermissionError)
    return name


def admin() -> str:
    """The caller's company, after checking they are a Sales Agent admin."""
    name = company()
    if not is_admin(name):
        frappe.throw(_("Only a Commerce Agent admin can do this."), frappe.PermissionError)
    return name


def load(doctype: str, name: str, company_name: str, fields: list[str]):
    """A row of the caller's own company. Another company's row looks exactly like a missing one."""
    row = frappe.db.get_value(doctype, {"name": name, "company": company_name}, fields, as_dict=True)
    if not row:
        frappe.throw(_("Not found."), frappe.DoesNotExistError)
    return row
