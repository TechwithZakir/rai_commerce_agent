"""BigCommerce read-only adapter (store-level API account token, ``X-Auth-Token``).

Facts: docs/store-and-courier-apis.md section 3, plus the List Orders, order products and order shipments
reference pages read on 2026-12-06. ``base_url`` holds the store hash; credentials hold the token.
Orders are polled (the webhook signature header is not documented in what we read).
"""

from __future__ import annotations

import re

from rai_commerce_agent.commerce_agent_shop.stores.base import OrderDTO, ProductDTO, StockDTO, StoreAdapter
from rai_commerce_agent.commerce_agent_shop.stores.http import MAX_PAGES, Client, StoreError

ORDER_LIMIT = 50  # the documented default; no maximum is stated
PRODUCT_LIMIT = 250  # documented maximum for products (summary)
HASH = re.compile(r"^[a-z0-9]{3,30}$")


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


class BigCommerceAdapter(StoreAdapter):
    def __init__(self, store_hash: str, token: str, transport=None, sleep=None):
        store_hash = (store_hash or "").strip().lower().removeprefix("https://").split("/")[0]
        if store_hash.endswith(".mybigcommerce.com"):  # the admin address: store-<hash>.mybigcommerce.com
            store_hash = store_hash.removesuffix(".mybigcommerce.com").removeprefix("store-")
        if not HASH.match(store_hash):
            raise StoreError("Enter the store hash (letters and digits from the API path).")
        if not token:
            raise StoreError("Enter the API token.")
        kwargs = {"transport": transport}
        if sleep:
            kwargs["sleep"] = sleep
        self.c = Client(
            f"https://api.bigcommerce.com/stores/{store_hash}", headers={"X-Auth-Token": token}, **kwargs
        )

    def test_connection(self) -> None:
        self.c.get("/v3/catalog/products", {"limit": 1})

    def _products(self, since):
        for page in range(1, MAX_PAGES + 1):
            params = {"include": "variants", "limit": PRODUCT_LIMIT, "page": page}
            # No "changed since" filter: its parameter name was not read in the docs, so every product is read.
            data, _h = self.c.get("/v3/catalog/products", params)
            rows = (data or {}).get("data") or []
            yield from rows
            pages = ((data or {}).get("meta") or {}).get("pagination", {}).get("total_pages") or 1
            if page >= pages:
                return

    def pull_products(self, since=None) -> list[ProductDTO]:
        out = []
        for p in self._products(since):
            variants = p.get("variants") or []
            if len(variants) > 1:
                for v in variants:
                    sku = (v.get("sku") or "").strip()
                    if sku:
                        out.append(ProductDTO(sku, p.get("name", ""), _num(v.get("price") or p.get("price"))))
            else:
                sku = (p.get("sku") or "").strip() or f"bc-{p['id']}"
                out.append(ProductDTO(sku, p.get("name", ""), _num(p.get("price"))))
        return out

    def pull_stock(self, since=None) -> list[StockDTO]:
        """Product-level stock of the default location only (variant stock needs the inventory API, not read yet)."""
        out = []
        for p in self._products(since):
            if len(p.get("variants") or []) > 1 or p.get("inventory_level") is None:
                continue
            sku = (p.get("sku") or "").strip() or f"bc-{p['id']}"
            qty = _num(p["inventory_level"])
            if qty is not None:
                out.append(StockDTO(sku, "bigcommerce", qty))
        return out

    def _list(self, path: str, params: dict):
        for page in range(1, MAX_PAGES + 1):
            data, _h = self.c.get(path, {**params, "page": page, "limit": ORDER_LIMIT})
            if not data:  # no content when there is nothing to list
                return
            if not isinstance(data, list):
                raise StoreError("The store answered in an unexpected format.")
            yield from data
            if len(data) < ORDER_LIMIT:
                return

    def pull_orders(self, since=None) -> list[OrderDTO]:
        params = {"sort": "date_modified:asc"}
        if since:
            params["min_date_modified"] = since  # ISO-8601 is accepted (List Orders page)
        out = []
        for o in self._list("/v2/orders", params):
            oid = o["id"]
            billing = o.get("billing_address") or {}
            name = f"{billing.get('first_name') or ''} {billing.get('last_name') or ''}".strip() or None
            items = tuple(
                (str(i.get("name") or ""), str(i.get("sku") or ""), _num(i.get("quantity")) or 0.0)
                for i in self._list(f"/v2/orders/{oid}/products", {})
            )
            number = courier = None
            for s in self._list(f"/v2/orders/{oid}/shipments", {}):
                if s.get("tracking_number"):
                    number = str(s["tracking_number"])
                    courier = (
                        s.get("shipping_provider_display_name")
                        or s.get("shipping_provider")
                        or s.get("tracking_carrier")
                        or None
                    )
                    break
            out.append(
                OrderDTO(
                    external_id=str(oid),
                    number=str(oid),
                    status=str(o.get("status") or ""),
                    total=_num(o.get("total_inc_tax")),
                    currency=o.get("currency_code"),
                    customer_name=name,
                    phone=(billing.get("phone") or None),
                    items=items,
                    tracking_number=number,
                    courier_name=courier,
                    updated_at=o.get("date_modified"),
                )
            )
        return out
