"""Store and courier connections for the Stores and couriers page. Read-only toward the shop's systems.

Keys are write-only: they are tested, saved encrypted, and never returned. Shop admins manage their own shop's
keys (the company comes from the session).
"""

from __future__ import annotations

import frappe
from frappe import _

from rai_commerce_agent.commerce_agent_fulfilment import tracking
from rai_commerce_agent.commerce_agent_fulfilment.couriers import factory as courier_factory
from rai_commerce_agent.commerce_agent_shop import order_sync
from rai_commerce_agent.commerce_agent_shop.stores import factory as store_factory
from rai_commerce_agent.commerce_agent_shop.stores.http import StoreError
from rai_commerce_agent.constants import (
    COURIER_CONNECTION,
    PARCEL,
    STORE_CONNECTION,
)
from rai_commerce_agent.platform_api import _guard

MAX_FIELD = 500


def _text(value, label: str, required: bool = True) -> str:
    value = (value or "").strip() if isinstance(value, str) else ""
    if required and not value:
        frappe.throw(_("{0} is required.").format(label))
    if len(value) > MAX_FIELD:
        frappe.throw(_("{0} is too long.").format(label))
    return value


def shops_state(company: str) -> dict:
    """Which stores and couriers this shop has connected. Never any key."""
    stores = {
        r.platform: {
            "connected": True,
            "base_url": r.base_url,
            "state": r.sync_state,
            "last_sync_at": str(r.last_sync_at) if r.last_sync_at else None,
            "last_error": r.last_error,
        }
        for r in frappe.get_all(
            STORE_CONNECTION,
            filters={"company": company, "platform": ("in", store_factory.LIVE_PLATFORMS)},
            fields=["platform", "base_url", "sync_state", "last_sync_at", "last_error"],
        )
    }
    couriers = {
        r.courier: {
            "connected": True,
            "environment": r.environment,
            "webhook_set": bool(r.webhook_token_hash),
            "last_checked_at": str(r.last_checked_at) if r.last_checked_at else None,
            "last_error": r.last_error,
        }
        for r in frappe.get_all(
            COURIER_CONNECTION,
            filters={"company": company},
            fields=["courier", "environment", "webhook_token_hash", "last_checked_at", "last_error"],
        )
    }
    return {"stores": stores, "couriers": couriers, "parcels": frappe.db.count(PARCEL, {"company": company})}


# -- stores ------------------------------------------------------------------------------------------------


def _store_credentials(platform: str, key: str, secret: str) -> str:
    return f"{key}:{secret}" if key and platform in ("woo", "shopify") else secret


@frappe.whitelist(methods=["POST"])
def connect_store(platform: str, address: str, key: str = "", secret: str = "") -> dict:
    """Test the keys with one read call; save them only if the store accepts them."""
    company = _guard.admin()
    if platform not in store_factory.LIVE_PLATFORMS:
        frappe.throw(_("This store type cannot be connected yet."))
    address = _text(address, _("Store address"))
    secret = _text(secret, _("Secret or token"))
    key = _text(key, _("Key"), required=platform == "woo")  # Shopify: blank key means a legacy access token
    credentials = _store_credentials(platform, key, secret)
    try:
        store_factory.build(platform, address, credentials).test_connection()
    except StoreError as exc:
        frappe.throw(str(exc))
    name = frappe.db.get_value(STORE_CONNECTION, {"company": company, "platform": platform})
    doc = frappe.get_doc(STORE_CONNECTION, name) if name else frappe.new_doc(STORE_CONNECTION)
    doc.company, doc.platform, doc.base_url, doc.credentials = company, platform, address, credentials
    doc.flags.ignore_permissions = True
    doc.save() if name else doc.insert()
    frappe.db.commit()
    return shops_state(company)


def _store_row(company: str, platform: str) -> str:
    name = frappe.db.get_value(STORE_CONNECTION, {"company": company, "platform": platform})
    if not name:
        frappe.throw(_("Not found."), frappe.DoesNotExistError)
    return name


@frappe.whitelist(methods=["POST"])
def test_store(platform: str) -> dict:
    company = _guard.admin()
    doc = frappe.get_doc(STORE_CONNECTION, _store_row(company, platform))
    try:
        store_factory.build(
            platform, doc.base_url, doc.get_password("credentials", raise_exception=False) or ""
        ).test_connection()
    except StoreError as exc:
        return {"ok": False, "message": str(exc)}
    return {"ok": True, "message": _("The store accepted the keys.")}


@frappe.whitelist(methods=["POST"])
def sync_store_now(platform: str) -> dict:
    company = _guard.admin()
    result = order_sync.sync_store(company, _store_row(company, platform))
    frappe.db.commit()
    return result


@frappe.whitelist(methods=["POST"])
def disconnect_store(platform: str) -> dict:
    company = _guard.admin()
    frappe.delete_doc(STORE_CONNECTION, _store_row(company, platform), force=True, ignore_permissions=True)
    frappe.db.commit()
    return shops_state(company)


# -- couriers ----------------------------------------------------------------------------------------------


@frappe.whitelist(methods=["POST"])
def connect_courier(
    courier: str,
    api_key: str,
    secret_key: str = "",
    environment: str = "production",
    account_email: str = "",
    account_password: str = "",
) -> dict:
    company = _guard.admin()
    if courier not in courier_factory.COURIERS:
        frappe.throw(_("This courier cannot be connected yet."))
    api_key = _text(api_key, _("Key or token"))
    secret_key = _text(secret_key, _("Secret key"), required=courier in ("steadfast", "pathao"))
    email = _text(account_email, _("Account email"), required=courier == "pathao")
    password = _text(account_password, _("Account password"), required=courier == "pathao")
    try:
        courier_factory.build(
            courier, api_key, secret_key, environment, email=email, password=password
        ).test_connection()
    except StoreError as exc:
        frappe.throw(str(exc))
    name = frappe.db.get_value(COURIER_CONNECTION, {"company": company, "courier": courier})
    doc = frappe.get_doc(COURIER_CONNECTION, name) if name else frappe.new_doc(COURIER_CONNECTION)
    doc.company, doc.courier, doc.environment = company, courier, environment
    doc.api_key, doc.secret_key = api_key, secret_key
    doc.account_email, doc.account_password = email, password
    doc.last_error = None
    doc.last_checked_at = frappe.utils.now_datetime()
    doc.flags.ignore_permissions = True
    doc.save() if name else doc.insert()
    frappe.db.commit()
    return shops_state(company)


@frappe.whitelist(methods=["POST"])
def create_redx_webhook() -> dict:
    """Make (or replace) this shop's RedX callback address. The address is shown once; only its hash is kept."""
    from rai_commerce_agent.commerce_agent_fulfilment import redx_webhook

    company = _guard.admin()
    name = frappe.db.get_value(COURIER_CONNECTION, {"company": company, "courier": "redx"})
    if not name:
        frappe.throw(_("Connect RedX first."), frappe.DoesNotExistError)
    token = redx_webhook.new_token()
    frappe.db.set_value(COURIER_CONNECTION, name, "webhook_token_hash", redx_webhook.hash_token(token))
    frappe.db.commit()
    return {"url": redx_webhook.callback_url(token)}


@frappe.whitelist(methods=["POST"])
def disconnect_courier(courier: str) -> dict:
    company = _guard.admin()
    name = frappe.db.get_value(COURIER_CONNECTION, {"company": company, "courier": courier})
    if not name:
        frappe.throw(_("Not found."), frappe.DoesNotExistError)
    frappe.delete_doc(COURIER_CONNECTION, name, force=True, ignore_permissions=True)
    frappe.db.commit()
    return shops_state(company)


@frappe.whitelist(methods=["POST"])
def link_parcel(courier: str, reference: str, kind: str = "tracking") -> dict:
    """Follow one parcel by its courier reference (Steadfast: consignment id or invoice)."""
    company = _guard.admin()
    if kind not in ("tracking", "cid", "invoice"):
        frappe.throw(_("Unknown reference kind."))
    name = tracking.link_parcel(company, courier, _text(reference, _("Reference")), kind)
    tracking.refresh(name)
    frappe.db.commit()
    return shops_state(company)
