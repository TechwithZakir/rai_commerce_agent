"""Test-only helpers used by the integration tests. Not part of the product API."""

import frappe

from rai_commerce_agent.commerce_agent_tenancy.context import get_tenant


@frappe.whitelist()
def settings_for_company(company: str | None = None) -> dict:
    """A whitelisted method that, like real endpoints must, refuses another tenant's company."""
    from reckon_saas_platform.tenant_security import guard_api_company

    tenant = guard_api_company(company=company)
    return frappe.get_doc("Commerce Settings", tenant.company).as_dict()


@frappe.whitelist()
def current_tenant() -> str:
    return get_tenant()
