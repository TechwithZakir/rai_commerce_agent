"""The shop's synced orders and parcels, for the owner's Orders screen. Read-only; the only call out to a courier is
``refresh_parcel`` (admins, one parcel). The company always comes from the session. No full phone number or key is returned."""

from __future__ import annotations

import frappe
from frappe import _

from rai_commerce_agent.commerce_agent_fulfilment import tracking
from rai_commerce_agent.commerce_agent_fulfilment.couriers.base import TERMINAL
from rai_commerce_agent.commerce_agent_shop.phones import mask_phone
from rai_commerce_agent.constants import ORDER_SNAPSHOT, PARCEL, STORE_CONNECTION
from rai_commerce_agent.platform_api import _guard
from rai_commerce_agent.platform_api._util import _like, _page

PAGE = 20
PARCEL_FIELDS = [
    "name",
    "order_snapshot",
    "courier",
    "reference",
    "status",
    "raw_status",
    "last_event_text",
    "last_event_at",
    "checked_at",
    "last_error",
]


def _parcel(row) -> dict:
    return {**row, "checked_at": str(row.checked_at) if row.get("checked_at") else None}


def _parcels_for(company: str, order_names: list[str]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    if not order_names:
        return out
    for p in frappe.get_all(
        PARCEL,
        filters={"company": company, "order_snapshot": ("in", order_names)},
        fields=PARCEL_FIELDS,
        order_by="creation asc",
    ):
        out.setdefault(p.order_snapshot, []).append(_parcel(p))
    return out


def _order_filters(company: str, q, status):
    filters: dict = {"company": company}
    status = (status or "").strip()[:140]
    if status:
        filters["status"] = status
    q = (q or "").strip()[:80]
    if not q:
        return filters, None
    like = _like(q)
    return filters, [
        ["number", "like", like],
        ["customer_name", "like", like],
        ["tracking_number", "like", like],
    ]


@frappe.whitelist()
def overview() -> dict:
    company = _guard.staff()
    parcels = frappe.get_all(PARCEL, filters={"company": company}, fields=["status"])
    stores = frappe.get_all(
        STORE_CONNECTION,
        filters={"company": company, "platform": ("!=", "erpnext")},
        fields=["platform", "sync_state", "last_sync_at", "last_error"],
    )
    return {
        "orders": frappe.db.count(ORDER_SNAPSHOT, {"company": company}),
        "parcels": len(parcels),
        "parcels_open": sum(1 for p in parcels if (p.status or "") not in TERMINAL),
        "parcels_delivered": sum(1 for p in parcels if p.status == "delivered"),
        "statuses": sorted(
            {s for s in frappe.get_all(ORDER_SNAPSHOT, filters={"company": company}, pluck="status") if s}
        )[:50],
        "stores": [{**s, "last_sync_at": str(s.last_sync_at) if s.last_sync_at else None} for s in stores],
        "is_admin": _guard.is_admin(company),
    }


@frappe.whitelist()
def list_orders(
    q: str | None = None, status: str | None = None, start: int = 0, limit: int = PAGE
) -> list[dict]:
    company = _guard.staff()
    limit, start = _page(limit, start)
    filters, or_filters = _order_filters(company, q, status)
    rows = frappe.get_all(
        ORDER_SNAPSHOT,
        filters=filters,
        or_filters=or_filters,
        fields=[
            "name",
            "number",
            "status",
            "total",
            "currency",
            "customer_name",
            "phone",
            "tracking_number",
            "courier_name",
            "store_connection",
            "synced_at",
        ],
        order_by="synced_at desc, creation desc",
        limit_start=start,
        limit_page_length=limit,
    )
    platforms = {
        c.name: c.platform
        for c in frappe.get_all(STORE_CONNECTION, filters={"company": company}, fields=["name", "platform"])
    }
    parcels = _parcels_for(company, [r.name for r in rows])
    return [
        {
            **{k: v for k, v in r.items() if k != "phone"},
            "phone": mask_phone(r.phone),
            "store": platforms.get(r.store_connection),
            "synced_at": str(r.synced_at) if r.synced_at else None,
            "parcels": parcels.get(r.name, []),
        }
        for r in rows
    ]


@frappe.whitelist()
def count_orders(q: str | None = None, status: str | None = None) -> int:
    company = _guard.staff()
    filters, or_filters = _order_filters(company, q, status)
    return len(frappe.get_all(ORDER_SNAPSHOT, filters=filters, or_filters=or_filters, pluck="name"))


@frappe.whitelist()
def order_detail(name: str) -> dict:
    company = _guard.staff()
    row = frappe.db.get_value(
        ORDER_SNAPSHOT,
        {"name": name, "company": company},
        [
            "name",
            "number",
            "status",
            "total",
            "currency",
            "customer_name",
            "phone",
            "items_text",
            "synced_at",
        ],
        as_dict=True,
    )
    if not row:
        frappe.throw(_("Not found."), frappe.DoesNotExistError)
    return {
        **{k: v for k, v in row.items() if k != "phone"},
        "phone": mask_phone(row.phone),
        "synced_at": str(row.synced_at) if row.synced_at else None,
        "parcels": _parcels_for(company, [row.name]).get(row.name, []),
    }


@frappe.whitelist()
def list_parcels(start: int = 0, limit: int = PAGE) -> list[dict]:
    company = _guard.staff()
    limit, start = _page(limit, start)
    rows = frappe.get_all(
        PARCEL,
        filters={"company": company},
        fields=PARCEL_FIELDS,
        order_by="modified desc",
        limit_start=start,
        limit_page_length=limit,
    )
    numbers = {
        r.name: r.number
        for r in frappe.get_all(
            ORDER_SNAPSHOT,
            filters={
                "company": company,
                "name": ("in", [p.order_snapshot for p in rows if p.order_snapshot]),
            },
            fields=["name", "number"],
        )
    }
    return [{**_parcel(p), "order_number": numbers.get(p.order_snapshot)} for p in rows]


@frappe.whitelist(methods=["POST"])
def refresh_parcel(name: str) -> dict:
    """Ask the courier once about one parcel of this shop (admins only)."""
    company = _guard.admin()
    if not frappe.db.exists(PARCEL, {"name": name, "company": company}):
        frappe.throw(_("Not found."), frappe.DoesNotExistError)
    tracking.refresh(name)
    frappe.db.commit()
    row = frappe.db.get_value(PARCEL, name, PARCEL_FIELDS, as_dict=True)
    return _parcel(row)
