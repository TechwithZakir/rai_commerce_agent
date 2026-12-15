"""Builds the read-only adapter for one Commerce Store Connection."""

from __future__ import annotations

from rai_commerce_agent.commerce_agent_shop.stores.base import StoreAdapter
from rai_commerce_agent.commerce_agent_shop.stores.http import StoreError

LIVE_PLATFORMS = (
    "woo",
    "bigcommerce",
    "shopify",  # client-credentials route for an app made in the shop's own Dev Dashboard (tested on a dev store)
)


def shopify_version() -> str:
    """The Admin API version, kept in Commerce Platform Settings (never in code)."""
    import frappe

    return (frappe.db.get_single_value("Commerce Platform Settings", "shopify_api_version") or "").strip()


def build(
    platform: str, base_url: str, credentials: str, transport=None, api_version: str | None = None
) -> StoreAdapter:
    if platform == "woo":
        from rai_commerce_agent.commerce_agent_shop.stores.woocommerce import WooCommerceAdapter

        return WooCommerceAdapter(base_url, credentials, transport=transport)
    if platform == "bigcommerce":
        from rai_commerce_agent.commerce_agent_shop.stores.bigcommerce import BigCommerceAdapter

        return BigCommerceAdapter(base_url, credentials, transport=transport)
    if platform == "shopify":
        from rai_commerce_agent.commerce_agent_shop.stores.shopify import ShopifyAdapter

        version = api_version if api_version is not None else shopify_version()
        return ShopifyAdapter(base_url, credentials, version, transport=transport)
    raise StoreError("This store type cannot be connected yet.")
