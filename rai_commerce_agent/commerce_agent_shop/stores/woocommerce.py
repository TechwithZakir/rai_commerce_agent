"""WooCommerce read-only adapter (REST API v3, HTTP Basic over HTTPS).

Facts: docs/store-and-courier-apis.md section 2 and the WooCommerce docs pages read on 2026-12-06.
Credentials are stored as ``consumer_key:consumer_secret``.
"""

from __future__ import annotations

from rai_commerce_agent.commerce_agent_shop.stores.base import OrderDTO, ProductDTO, StockDTO, StoreAdapter
from rai_commerce_agent.commerce_agent_shop.stores.http import MAX_PAGES, Client, StoreError

PER_PAGE = 100  # the docs state only the default (10); the maximum is unknown, so a modest value
TRACKED_STATUSES = ("processing", "completed", "on-hold")


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


class WooCommerceAdapter(StoreAdapter):
    def __init__(self, base_url: str, credentials: str, transport=None, sleep=None):
        key, _, secret = (credentials or "").partition(":")
        if not key or not secret:
            raise StoreError("Enter the consumer key and the consumer secret.")
        kwargs = {"transport": transport}
        if sleep:
            kwargs["sleep"] = sleep
        self.c = Client(base_url, auth=(key, secret), **kwargs)

    def _pages(self, path: str, params: dict):
        for page in range(1, MAX_PAGES + 1):
            data, _headers = self.c.get(
                f"/wp-json/wc/v3{path}", {**params, "per_page": PER_PAGE, "page": page}
            )
            if not isinstance(data, list):
                raise StoreError("The store answered in an unexpected format.")
            yield from data
            if len(data) < PER_PAGE:
                return

    def test_connection(self) -> None:
        data, _h = self.c.get("/wp-json/wc/v3/products", {"per_page": 1})
        if not isinstance(data, list):
            raise StoreError("The store answered in an unexpected format.")

    def _raw_products(self, since):
        params = {"modified_after": since} if since else {}
        for p in self._pages("/products", params):
            yield p
            if p.get("variations"):
                for v in self._pages(f"/products/{p['id']}/variations", {}):
                    yield {**v, "name": f"{p.get('name', '')} #{v.get('id')}", "_parent": p["id"]}

    def pull_products(self, since=None) -> list[ProductDTO]:
        out = []
        for p in self._raw_products(since):
            if p.get("variations"):  # the parent of variations is not sold itself
                continue
            out.append(
                ProductDTO(
                    item_code=(p.get("sku") or "").strip() or f"woo-{p['id']}",
                    item_name=(p.get("name") or "").strip(),
                    price=_num(p.get("price")),
                    description="",
                )
            )
        return out

    def pull_stock(self, since=None) -> list[StockDTO]:
        out = []
        for p in self._raw_products(since):
            if p.get("variations"):
                continue
            code = (p.get("sku") or "").strip() or f"woo-{p['id']}"
            if p.get("manage_stock") and p.get("stock_quantity") is not None:
                qty = _num(p["stock_quantity"])
            elif p.get("stock_status") == "outofstock":
                qty = 0.0
            else:
                continue  # in stock without a count: unknown, so no row
            if qty is not None:
                out.append(StockDTO(code, "woocommerce", qty))
        return out

    def _tracking(self, order_id) -> tuple[str | None, str | None]:
        try:
            data, _h = self.c.get(f"/wp-json/wc/v3/orders/{order_id}/fulfillments")
        except StoreError:
            return None, None  # the Order Fulfillments feature may be off
        for f in data if isinstance(data, list) else []:
            meta = {m.get("key"): m.get("value") for m in f.get("meta_data", []) if isinstance(m, dict)}
            number = meta.get("_tracking_number")
            if number:
                provider = meta.get("_shipment_provider")
                return str(number), (str(provider) if provider else None)
        return None, None

    def pull_orders(self, since=None) -> list[OrderDTO]:
        params = {"modified_after": since} if since else {}
        out = []
        for o in self._pages("/orders", params):
            billing = o.get("billing") or {}
            name = f"{billing.get('first_name') or ''} {billing.get('last_name') or ''}".strip() or None
            number, courier = self._tracking(o["id"]) if o.get("status") in TRACKED_STATUSES else (None, None)
            out.append(
                OrderDTO(
                    external_id=str(o["id"]),
                    number=str(o.get("number") or o["id"]),
                    status=str(o.get("status") or ""),
                    total=_num(o.get("total")),
                    currency=o.get("currency"),
                    customer_name=name,
                    phone=(billing.get("phone") or None),
                    items=tuple(
                        (str(i.get("name") or ""), str(i.get("sku") or ""), _num(i.get("quantity")) or 0.0)
                        for i in o.get("line_items", [])
                    ),
                    tracking_number=number,
                    courier_name=courier,
                    updated_at=o.get("date_modified_gmt") or o.get("date_modified"),
                )
            )
        return out
