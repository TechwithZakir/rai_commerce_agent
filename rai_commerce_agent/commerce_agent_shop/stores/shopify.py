"""Shopify read-only adapter (Admin GraphQL API).

Facts: docs/store-and-courier-apis.md section 1, and the shopify.dev pages read on 2026-12-06 (auth, ProductVariant,
Order, products and orders queries). Two ways to authenticate, chosen by what the shop pastes:
- Client id and secret of an app the shop made in its own Dev Dashboard (client credentials grant: the app and the
  store must be in the same Shopify organization). The 24-hour token is requested on each use and never saved.
- A legacy Admin API access token from an older admin-created custom app (it does not expire).
Credentials are stored as ``client_id:client_secret`` or as the bare token. ``base_url`` is ``name.myshopify.com``.
"""

from __future__ import annotations

import re

from rai_commerce_agent.commerce_agent_shop.stores.base import OrderDTO, ProductDTO, StockDTO, StoreAdapter
from rai_commerce_agent.commerce_agent_shop.stores.http import MAX_PAGES, Client, StoreError

SHOP = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}\.myshopify\.com$")
VERSION = re.compile(r"^\d{4}-\d{2}$")
PRODUCTS_PER_PAGE, VARIANTS_PER_PRODUCT = 20, 30  # a query may not cost more than 1000 points
ORDERS_PER_PAGE, LINES_PER_ORDER = 25, 20
THROTTLE_TRIES = 3

PRODUCTS_QUERY = (
    f"query($after:String){{products(first:{PRODUCTS_PER_PAGE},after:$after){{nodes{{title "
    f"variants(first:{VARIANTS_PER_PRODUCT}){{nodes{{sku price inventoryQuantity}}}}}} "
    "pageInfo{hasNextPage endCursor}}}"
)
ORDERS_QUERY = (
    f"query($after:String,$q:String){{orders(first:{ORDERS_PER_PAGE},after:$after,query:$q,sortKey:UPDATED_AT)"
    "{nodes{id name updatedAt displayFinancialStatus displayFulfillmentStatus "
    "totalPriceSet{shopMoney{amount currencyCode}} phone customer{displayName} "
    f"shippingAddress{{name phone}} lineItems(first:{LINES_PER_ORDER}){{nodes{{name sku quantity}}}} "
    "fulfillments{trackingInfo{company number url}}} pageInfo{hasNextPage endCursor}}}"
)
PING_QUERY = "{products(first:1){nodes{id}}}"


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


class ShopifyAdapter(StoreAdapter):
    def __init__(
        self, shop: str, credentials: str, api_version: str, transport=None, post_transport=None, sleep=None
    ):
        shop = (shop or "").strip().lower().removeprefix("https://").rstrip("/")
        if not SHOP.match(shop):
            raise StoreError("Enter the store address like your-shop.myshopify.com")
        if not VERSION.match(api_version or ""):
            raise StoreError("Reckon has not set the Shopify API version yet.")
        if not credentials:
            raise StoreError("Enter the app keys or the access token.")
        extra = {"sleep": sleep} if sleep else {}
        self.c = Client(f"https://{shop}", transport=transport, post_transport=post_transport, **extra)
        self.sleep = self.c.sleep
        self.version = api_version
        self.credentials = credentials
        self._token: str | None = None

    def _access_token(self) -> str:
        if self._token:
            return self._token
        client_id, sep, secret = self.credentials.partition(":")
        if not sep:  # a legacy admin access token, used as it is
            self._token = self.credentials
            return self._token
        explain = (
            "Shopify did not give a token. Check the Client ID and secret. The app and the store must be in "
            "the same Shopify organization, and the app must be installed."
        )
        try:
            data, _h = self.c.post(
                "/admin/oauth/access_token",
                form={"grant_type": "client_credentials", "client_id": client_id, "client_secret": secret},
            )
        except StoreError as exc:
            if "Could not reach" in str(exc):
                raise
            raise StoreError(explain) from exc
        token = (data or {}).get("access_token")
        if not token:
            raise StoreError(explain)
        self._token = token
        return token

    def _graphql(self, query: str, variables: dict | None = None) -> dict:
        path = f"/admin/api/{self.version}/graphql.json"
        for attempt in range(THROTTLE_TRIES):
            data, _h = self.c.post(
                path,
                json={"query": query, "variables": variables or {}},
                headers={"X-Shopify-Access-Token": self._access_token()},
            )
            errors = (data or {}).get("errors")
            if not errors:
                return (data or {}).get("data") or {}
            codes = {((e or {}).get("extensions") or {}).get("code") for e in errors if isinstance(e, dict)}
            if "THROTTLED" in codes and attempt < THROTTLE_TRIES - 1:
                self.sleep(2)
                continue
            if "ACCESS_DENIED" in codes:
                raise StoreError(
                    "Shopify refused access. Check the app's read scopes (products, inventory, orders)."
                )
            if "SHOP_INACTIVE" in codes:
                raise StoreError("This Shopify store is not active.")
            if "MAX_COST_EXCEEDED" in codes:
                raise StoreError("Shopify refused a query as too large.")
            raise StoreError("Shopify answered with an error.")
        raise StoreError("Shopify is limiting requests. Try again later.")

    def _nodes(self, query: str, root: str, variables: dict | None = None):
        after = None
        for _ in range(MAX_PAGES):
            data = self._graphql(query, {**(variables or {}), "after": after})
            block = data.get(root) or {}
            yield from block.get("nodes") or []
            info = block.get("pageInfo") or {}
            if not info.get("hasNextPage"):
                return
            after = info.get("endCursor")

    def test_connection(self) -> None:
        self._graphql(PING_QUERY)

    def _variants(self):
        for p in self._nodes(PRODUCTS_QUERY, "products"):
            for v in (p.get("variants") or {}).get("nodes") or []:
                sku = (v.get("sku") or "").strip()
                if sku:  # a variant without a SKU cannot be matched to anything
                    yield p.get("title") or "", sku, v

    def pull_products(self, since=None) -> list[ProductDTO]:
        return [ProductDTO(sku, title, _num(v.get("price"))) for title, sku, v in self._variants()]

    def pull_stock(self, since=None) -> list[StockDTO]:
        return [
            StockDTO(sku, "shopify", float(v["inventoryQuantity"]))
            for _t, sku, v in self._variants()
            if v.get("inventoryQuantity") is not None
        ]

    def pull_orders(self, since=None) -> list[OrderDTO]:
        # Date-only filter (the form the docs show); the overlap is harmless because rows are updated in place.
        variables = {"q": f"updated_at:>={since[:10]}"} if since else {}
        out = []
        for o in self._nodes(ORDERS_QUERY, "orders", variables):
            ship = o.get("shippingAddress") or {}
            money = (o.get("totalPriceSet") or {}).get("shopMoney") or {}
            track = next(
                (
                    t
                    for f in o.get("fulfillments") or []
                    for t in (f or {}).get("trackingInfo") or []
                    if t and t.get("number")
                ),
                None,
            )
            status = str(o.get("displayFulfillmentStatus") or "")
            if o.get("displayFinancialStatus"):
                status += f", {o['displayFinancialStatus']}"
            out.append(
                OrderDTO(
                    external_id=str(o.get("id")),
                    number=str(o.get("name") or "").lstrip("#"),
                    status=status.lower(),
                    total=_num(money.get("amount")),
                    currency=money.get("currencyCode"),
                    customer_name=(o.get("customer") or {}).get("displayName") or ship.get("name"),
                    phone=o.get("phone") or ship.get("phone") or None,
                    items=tuple(
                        (str(i.get("name") or ""), str(i.get("sku") or ""), _num(i.get("quantity")) or 0.0)
                        for i in (o.get("lineItems") or {}).get("nodes") or []
                    ),
                    tracking_number=str(track["number"]) if track else None,
                    courier_name=(track.get("company") or None) if track else None,
                    updated_at=o.get("updatedAt"),
                )
            )
        return out
