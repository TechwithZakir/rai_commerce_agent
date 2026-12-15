"""Pulls one shop's products and orders from its store (read-only) into this app. Company comes from the connection."""

from __future__ import annotations

from datetime import timedelta

import frappe

from rai_commerce_agent.commerce_agent_shop import sync_log
from rai_commerce_agent.commerce_agent_shop.phones import digits_tail
from rai_commerce_agent.commerce_agent_shop.stores import factory
from rai_commerce_agent.commerce_agent_shop.stores.base import OrderDTO
from rai_commerce_agent.commerce_agent_shop.stores.http import StoreError
from rai_commerce_agent.commerce_agent_tenancy.scope import insert_as_system
from rai_commerce_agent.constants import ORDER_SNAPSHOT, STORE_CONNECTION, TENANT_SETTINGS

MAX_ITEMS_TEXT = 1000


def items_text(order: OrderDTO) -> str:
    return "\n".join(
        f"{qty:g} x {name} ({sku})" if sku else f"{qty:g} x {name}" for name, sku, qty in order.items
    )[:MAX_ITEMS_TEXT]


def upsert_snapshot(company: str, connection: str, order: OrderDTO) -> str:
    values = {
        "number": order.number,
        "status": order.status,
        "total": order.total,
        "currency": order.currency,
        "customer_name": order.customer_name,
        "phone": order.phone,
        "phone_tail": digits_tail(order.phone),
        "items_text": items_text(order),
        "tracking_number": order.tracking_number,
        "courier_name": order.courier_name,
        "updated_at_store": order.updated_at,
        "synced_at": frappe.utils.now_datetime(),
    }
    name = frappe.db.get_value(
        ORDER_SNAPSHOT, {"company": company, "store_connection": connection, "external_id": order.external_id}
    )
    if name:
        frappe.db.set_value(ORDER_SNAPSHOT, name, values)
        return name
    doc = frappe.get_doc(
        {
            "doctype": ORDER_SNAPSHOT,
            "company": company,
            "store_connection": connection,
            "external_id": order.external_id,
            **values,
        }
    )
    return insert_as_system(doc).name


def _ensure_price_list(company: str) -> str | None:
    """The shop's own selling price list, made on first sync so store prices have somewhere to go.

    It belongs to this company only (owner field) and is saved in the company's Commerce Settings. Returns ``None``
    when the settings row is missing, so nothing is written for a company that does not use Commerce."""
    from rai_commerce_agent.constants import OWNER_FIELD

    if not frappe.db.exists(TENANT_SETTINGS, company):
        return None
    name = f"{company} - Shop"
    if not frappe.db.exists("Price List", name):
        frappe.get_doc(
            {
                "doctype": "Price List",
                "price_list_name": name,
                "currency": frappe.db.get_value("Company", company, "default_currency") or "BDT",
                "selling": 1,
                "enabled": 1,
                OWNER_FIELD: company,
            }
        ).insert(ignore_permissions=True)
    elif frappe.db.get_value("Price List", name, OWNER_FIELD) != company:
        return None
    frappe.db.set_value(TENANT_SETTINGS, company, "selling_price_list", name)
    return name


def _import_products(company: str, products) -> int:
    from rai_commerce_agent.commerce_agent_shop import importer

    price_list = frappe.db.get_value(TENANT_SETTINGS, company, "selling_price_list")
    if not importer._price_list_is_ours(company, price_list):
        price_list = _ensure_price_list(company)
        if not price_list:
            return 0
    done = 0
    for p in products:
        if p.price is None or not p.item_name:
            continue
        try:
            frappe.db.savepoint("rai_store_item")
            _existed, item = importer._upsert_item(company, p)
            importer._upsert_price(company, price_list, p, item)
            done += 1
        except (importer._RowRejected, frappe.ValidationError):
            frappe.db.rollback(save_point="rai_store_item")
    return done


def sync_store(company: str, connection: str, adapter=None) -> dict:
    """Read products and orders for one connection. Never raises for a store problem: the state and log say what happened."""
    doc = frappe.get_doc(STORE_CONNECTION, connection)
    if doc.company != company:  # never trust the caller: a connection is only used for its own company
        raise frappe.PermissionError
    frappe.db.set_value(STORE_CONNECTION, connection, "sync_state", "running")
    try:
        adapter = adapter or factory.build(
            doc.platform, doc.base_url, doc.get_password("credentials", raise_exception=False) or ""
        )
        # last_sync_at is the server's local time with no timezone, and the stores read a bare time as UTC (or their
        # own zone), so a plain value can skip recent orders by the whole offset. Read a day back instead: rows are
        # updated in place, so the overlap costs nothing and no timezone has to be guessed.
        since = (doc.last_sync_at - timedelta(days=1)).isoformat() if doc.last_sync_at else None
        orders = adapter.pull_orders(since)
        products = adapter.pull_products(None)
        stock = adapter.pull_stock(None)
    except StoreError as exc:
        frappe.db.set_value(
            STORE_CONNECTION, connection, {"sync_state": "error", "last_error": str(exc)[:500]}
        )
        sync_log.write(company, "pull", "Order", 0, "failed", str(exc)[:500], connection)
        return {"ok": False, "error": str(exc)}
    parcels = 0
    from rai_commerce_agent.commerce_agent_fulfilment import tracking

    for o in orders:
        snap = upsert_snapshot(company, connection, o)
        parcels += tracking.link_from_order(company, snap, o.courier_name, o.tracking_number)
    items = _import_products(company, products)
    frappe.db.set_value(
        STORE_CONNECTION,
        connection,
        {"sync_state": "idle", "last_error": None, "last_sync_at": frappe.utils.now_datetime()},
    )
    sync_log.write(company, "pull", "Order", len(orders), "ok", None, connection)
    sync_log.write(company, "pull", "Item", items, "ok", None, connection)
    return {
        "ok": True,
        "orders": len(orders),
        "products": items,
        "stock_rows": len(stock),
        "parcels": parcels,
    }


def sync_all() -> None:
    """Hourly: every connected store of every shop, each one failing on its own."""
    for row in frappe.get_all(
        STORE_CONNECTION, filters={"platform": ("in", factory.LIVE_PLATFORMS)}, fields=["name", "company"]
    ):
        try:
            sync_store(row.company, row.name)
            frappe.db.commit()
        except Exception:
            frappe.db.rollback()
            frappe.log_error(title="RAI store sync failed")
