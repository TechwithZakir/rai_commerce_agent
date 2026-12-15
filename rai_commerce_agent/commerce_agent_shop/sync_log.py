"""Sync Log writing and retention."""

from __future__ import annotations

import frappe
from frappe.utils import add_days, now_datetime

from rai_commerce_agent.constants import SYNC_LOG, SYNC_LOG_KEEP_DAYS


def write(
    company: str,
    direction: str,
    obj: str,
    count: int,
    status: str,
    error: str | None = None,
    store_connection: str | None = None,
) -> str:
    from rai_commerce_agent.commerce_agent_tenancy.scope import insert_as_system

    doc = frappe.get_doc(
        {
            "doctype": SYNC_LOG,
            "company": company,
            "store_connection": store_connection,
            "direction": direction,
            "object": obj,
            "count": count,
            "status": status,
            "error": error,
            "started_at": now_datetime(),
        }
    )
    return insert_as_system(doc).name


def purge_old() -> None:
    """Daily job: drop log rows older than the retention period."""
    cutoff = add_days(now_datetime(), -SYNC_LOG_KEEP_DAYS)
    for name in frappe.get_all(SYNC_LOG, filters={"creation": ("<", cutoff)}, pluck="name"):
        frappe.delete_doc(SYNC_LOG, name, force=True, ignore_permissions=True)
