"""Parcels: link them to orders and keep their status in step with the courier (read-only, rule 12)."""

from __future__ import annotations

import frappe

from rai_commerce_agent.commerce_agent_fulfilment.couriers import factory
from rai_commerce_agent.commerce_agent_fulfilment.couriers.base import TERMINAL, moves_forward
from rai_commerce_agent.commerce_agent_shop.stores.http import StoreError
from rai_commerce_agent.commerce_agent_tenancy.scope import insert_as_system
from rai_commerce_agent.constants import COURIER_CONNECTION, ORDER_SNAPSHOT, PARCEL

POLL_LIMIT = 200


def _order_phone_tail(order: str | None) -> str:
    """The order's phone tail, copied onto the parcel so the support assistant can find it by phone."""
    return (frappe.db.get_value(ORDER_SNAPSHOT, order, "phone_tail") or "") if order else ""


def link_parcel(
    company: str, courier: str, reference: str, kind: str = "tracking", order: str | None = None
) -> str:
    if courier not in factory.COURIERS:
        raise frappe.ValidationError("Unknown courier.")
    reference = (reference or "").strip()
    if not reference:
        raise frappe.ValidationError("Enter the tracking reference.")
    name = frappe.db.get_value(
        PARCEL, {"company": company, "courier": courier, "reference": reference, "ref_kind": kind}
    )
    if name:
        if order:
            frappe.db.set_value(
                PARCEL, name, {"order_snapshot": order, "phone_tail": _order_phone_tail(order)}
            )
        return name
    doc = frappe.get_doc(
        {
            "doctype": PARCEL,
            "company": company,
            "courier": courier,
            "reference": reference,
            "ref_kind": kind,
            "order_snapshot": order,
            "phone_tail": _order_phone_tail(order),
        }
    )
    return insert_as_system(doc).name


def link_from_order(
    company: str, snapshot: str, courier_text: str | None, tracking_number: str | None
) -> int:
    """Create a parcel when the store names a supported courier and this shop connected it. Returns 1 if created."""
    courier = factory.courier_from_text(courier_text)
    if not courier or not tracking_number:
        return 0
    if (
        courier != "redx"
    ):  # Steadfast needs a consignment id or invoice, which a store's tracking field may not be
        return 0
    if not frappe.db.exists(COURIER_CONNECTION, {"company": company, "courier": courier}):
        return 0
    before = frappe.db.exists(PARCEL, {"company": company, "courier": courier, "reference": tracking_number})
    link_parcel(company, courier, tracking_number, "tracking", snapshot)
    return 0 if before else 1


def _adapter(company: str, courier: str):
    conn = frappe.db.get_value(
        COURIER_CONNECTION, {"company": company, "courier": courier}, ["name", "environment"], as_dict=True
    )
    if not conn:
        raise StoreError("This courier is not connected for the shop.")
    doc = frappe.get_doc(COURIER_CONNECTION, conn.name)
    return factory.build(
        courier,
        doc.get_password("api_key", raise_exception=False) or "",
        doc.get_password("secret_key", raise_exception=False) or "",
        doc.environment or "production",
        email=doc.get_password("account_email", raise_exception=False) or "",
        password=doc.get_password("account_password", raise_exception=False) or "",
    )


def refresh(parcel: str, adapter=None) -> None:
    row = frappe.db.get_value(
        PARCEL, parcel, ["company", "courier", "reference", "ref_kind", "status"], as_dict=True
    )
    try:
        adapter = adapter or _adapter(row.company, row.courier)
        result = adapter.track(row.reference, row.ref_kind)
    except StoreError as exc:
        frappe.db.set_value(
            PARCEL, parcel, {"last_error": str(exc)[:300], "checked_at": frappe.utils.now_datetime()}
        )
        return
    values = {"raw_status": result.raw_status, "last_error": None, "checked_at": frappe.utils.now_datetime()}
    if moves_forward(row.status, result.status):
        values["status"] = result.status
    if result.events:
        last = result.events[-1]
        values["last_event_text"] = (last.text or "")[:300]
        values["last_event_at"] = last.at
    frappe.db.set_value(PARCEL, parcel, values)


def poll_open_parcels() -> None:
    """Hourly: refresh parcels that are not finished. One failing parcel never stops the others."""
    rows = frappe.get_all(
        PARCEL,
        filters={"status": ("not in", list(TERMINAL))},
        pluck="name",
        order_by="checked_at asc",
        limit_page_length=POLL_LIMIT,
    )
    adapters: dict = {}  # one adapter (and one login) per shop and courier for the whole run
    for name in rows:
        try:
            key = tuple(frappe.db.get_value(PARCEL, name, ["company", "courier"]))
            if key not in adapters:
                try:
                    adapters[key] = _adapter(*key)
                except StoreError:
                    adapters[key] = None
            refresh(name, adapters[key])
            frappe.db.commit()
        except Exception:
            frappe.db.rollback()
            frappe.log_error(title="RAI parcel refresh failed")


def apply_event(company: str, courier: str, event) -> bool:
    """Apply one courier event (a webhook) to this shop's parcel. Safe to repeat and to receive out of order:
    the status only moves forward. A parcel that is not followed yet is created only when one of the shop's
    own synced orders carries that tracking number. Returns True when a parcel was found."""
    ref = (event.reference or "").strip()
    if not ref:
        return False
    name = frappe.db.get_value(PARCEL, {"company": company, "courier": courier, "reference": ref})
    if not name:
        from rai_commerce_agent.constants import ORDER_SNAPSHOT

        snap = frappe.db.get_value(ORDER_SNAPSHOT, {"company": company, "tracking_number": ref})
        if not snap:
            return False
        name = link_parcel(company, courier, ref, "tracking", snap)
    current = frappe.db.get_value(PARCEL, name, "status")
    values = {"raw_status": event.raw_status, "checked_at": frappe.utils.now_datetime(), "last_error": None}
    if moves_forward(current, event.status):
        values["status"] = event.status
    if event.text:
        values["last_event_text"] = event.text[:300]
        values["last_event_at"] = event.at
    frappe.db.set_value(PARCEL, name, values)
    return True
