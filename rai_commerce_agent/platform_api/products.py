"""The shop's sellable products, for the Products and stock screen. Reading is open to staff; CSV import is for admins.

The company always comes from the session. Prices and stock are read live (never from stored text).
"""

from __future__ import annotations

from dataclasses import asdict

import frappe
from frappe import _

from rai_commerce_agent.commerce_agent_shop import catalog
from rai_commerce_agent.commerce_agent_shop.importer import import_products, require_text
from rai_commerce_agent.commerce_agent_tenancy.context import tenant_context
from rai_commerce_agent.constants import OWNER_FIELD, SYNC_LOG
from rai_commerce_agent.platform_api import _guard
from rai_commerce_agent.platform_api._util import PAGE, _like, _page

MAX_CSV_BYTES = 2 * 1024 * 1024


def _filters(company: str, q: str | None):
    filters = {OWNER_FIELD: company, "disabled": 0, "rai_ai_sellable": 1}
    q = (q or "").strip()[:80]
    if not q:
        return filters, None
    like = _like(q)
    return filters, [["item_name", "like", like], ["name", "like", like], ["rai_aliases", "like", like]]


def _last_sync(company: str) -> dict | None:
    rows = frappe.get_all(
        SYNC_LOG,
        filters={"company": company},
        fields=["object", "count", "status", "started_at"],
        order_by="started_at desc",
        limit_page_length=1,
    )
    if not rows:
        return None
    return {**rows[0], "started_at": str(rows[0].started_at) if rows[0].started_at else None}


@frappe.whitelist()
def overview() -> dict:
    company = _guard.staff()
    return {
        "products": frappe.db.count("Item", {OWNER_FIELD: company, "disabled": 0, "rai_ai_sellable": 1}),
        "last_sync": _last_sync(company),
        "is_admin": _guard.is_admin(company),
    }


@frappe.whitelist()
def list_products(q: str | None = None, start: int = 0, limit: int = PAGE) -> list[dict]:
    company = _guard.staff()
    limit, start = _page(limit, start)
    filters, or_filters = _filters(company, q)
    items = frappe.get_all(
        "Item",
        filters=filters,
        or_filters=or_filters,
        fields=["name", "item_name", "item_group"],
        order_by="item_name asc, name asc",
        limit_start=start,
        limit_page_length=limit,
    )
    with tenant_context(company):
        hits = catalog._with_live_data(company, [(0, item) for item in items])
    groups = {item.name: item.item_group for item in items}
    return [
        {
            "item_code": h.item_code,
            "item_name": h.item_name,
            "item_group": groups.get(h.item_code),
            "price": h.price,
            "currency": h.currency,
            "available_qty": h.available_qty,
            "availability": h.availability,
        }
        for h in hits
    ]


@frappe.whitelist()
def count_products(q: str | None = None) -> int:
    company = _guard.staff()
    filters, or_filters = _filters(company, q)
    return len(frappe.get_all("Item", filters=filters, or_filters=or_filters, pluck="name"))


@frappe.whitelist(methods=["POST"])
def import_products_csv(csv_text: str, dry_run: int = 0) -> dict:
    """Import products from CSV text for the caller's own company and return the validation report.

    With ``dry_run`` nothing is saved: the report says what an import would do."""
    company = _guard.admin()
    require_text(csv_text)
    if len(csv_text.encode("utf-8")) > MAX_CSV_BYTES:
        frappe.throw(_("The CSV file is too large (limit 2 MB)."))
    return asdict(import_products(company, csv_text, dry_run=bool(int(dry_run or 0))))
