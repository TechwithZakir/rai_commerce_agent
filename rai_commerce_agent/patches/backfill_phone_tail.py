"""Fill ``phone_tail`` on existing order snapshots and parcels (the support assistant matches on it)."""

from __future__ import annotations

import frappe

from rai_commerce_agent.commerce_agent_shop.phones import digits_tail


def execute() -> None:
    for row in frappe.get_all(
        "Commerce Order Snapshot",
        filters={"phone": ["is", "set"]},
        fields=["name", "phone", "phone_tail"],
        limit_page_length=0,
    ):
        tail = digits_tail(row.phone)
        if tail != (row.phone_tail or ""):
            frappe.db.set_value(
                "Commerce Order Snapshot", row.name, "phone_tail", tail, update_modified=False
            )
    for row in frappe.get_all(
        "Commerce Parcel",
        filters={"order_snapshot": ["is", "set"]},
        fields=["name", "order_snapshot", "phone_tail"],
        limit_page_length=0,
    ):
        tail = frappe.db.get_value("Commerce Order Snapshot", row.order_snapshot, "phone_tail") or ""
        if tail != (row.phone_tail or ""):
            frappe.db.set_value("Commerce Parcel", row.name, "phone_tail", tail, update_modified=False)
