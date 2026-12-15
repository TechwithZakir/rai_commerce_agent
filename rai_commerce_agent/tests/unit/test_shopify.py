import json

import pytest

from rai_commerce_agent.commerce_agent_shop.stores.http import StoreError
from rai_commerce_agent.commerce_agent_shop.stores.shopify import ShopifyAdapter


class Fake:
    """Records every call. ``graphql`` is a list of answers popped in order; one token answer for the grant."""

    def __init__(self, graphql, token=None):
        self.graphql, self.token, self.calls = list(graphql), token, []

    def __call__(self, url, headers, body, form):
        self.calls.append((url, headers, body, form))
        if url.endswith("/admin/oauth/access_token"):
            return (200, self.token, {}) if self.token else (400, None, {})
        return 200, self.graphql.pop(0), {}


def shop(fake, creds="cid:sec", version="2026-10"):
    return ShopifyAdapter("Demo.myshopify.com", creds, version, post_transport=fake, sleep=lambda s: None)


ORDER = {
    "id": "gid://shopify/Order/1",
    "name": "#1001",
    "updatedAt": "2026-12-01T10:00:00Z",
    "displayFinancialStatus": "PAID",
    "displayFulfillmentStatus": "FULFILLED",
    "totalPriceSet": {"shopMoney": {"amount": "120.50", "currencyCode": "BDT"}},
    "phone": None,
    "customer": {"displayName": "Rina Akter"},
    "shippingAddress": {"name": "Rina", "phone": "01711000111"},
    "lineItems": {"nodes": [{"name": "Shirt - M", "sku": "SH-1", "quantity": 2}]},
    "fulfillments": [{"trackingInfo": [{"company": "RedX", "number": "21A427TU4BN3R", "url": None}]}],
}


def test_client_credentials_token_then_orders_with_header_and_no_scope():
    f = Fake(
        [{"data": {"orders": {"nodes": [ORDER], "pageInfo": {"hasNextPage": False}}}}],
        {"access_token": "tkn", "scope": "read_orders", "expires_in": 86399},
    )
    (o,) = shop(f).pull_orders("2026-11-20T08:00:00+00:00")
    assert (o.number, o.total, o.currency, o.phone) == ("1001", 120.5, "BDT", "01711000111")
    assert o.status == "fulfilled, paid" and (o.tracking_number, o.courier_name) == ("21A427TU4BN3R", "RedX")
    assert o.items == (("Shirt - M", "SH-1", 2.0),) and o.customer_name == "Rina Akter"
    grant, query = f.calls
    assert grant[0] == "https://demo.myshopify.com/admin/oauth/access_token"
    assert (
        grant[3] == {"grant_type": "client_credentials", "client_id": "cid", "client_secret": "sec"}
        and "scope" not in grant[3]
    )
    assert query[0] == "https://demo.myshopify.com/admin/api/2026-10/graphql.json"
    assert query[1]["X-Shopify-Access-Token"] == "tkn"
    assert query[2]["variables"]["q"] == "updated_at:>=2026-11-20"
    assert "UPDATED_AT" in query[2]["query"] and "inventoryQuantity" not in query[2]["query"]


def test_legacy_token_is_used_directly_without_a_grant():
    f = Fake([{"data": {"products": {"nodes": [{"id": "1"}]}}}])
    shop(f, "shpat_abc").test_connection()
    assert len(f.calls) == 1 and f.calls[0][1]["X-Shopify-Access-Token"] == "shpat_abc"


def test_pages_follow_the_cursor():
    page1 = {"data": {"orders": {"nodes": [ORDER], "pageInfo": {"hasNextPage": True, "endCursor": "C1"}}}}
    page2 = {
        "data": {
            "orders": {"nodes": [{**ORDER, "id": "2", "name": "#1002"}], "pageInfo": {"hasNextPage": False}}
        }
    }
    f = Fake([page1, page2], {"access_token": "t"})
    assert [o.number for o in shop(f).pull_orders()] == ["1001", "1002"]
    assert f.calls[2][2]["variables"]["after"] == "C1"


def test_products_stock_and_skuless_variants():
    body = {
        "data": {
            "products": {
                "nodes": [
                    {
                        "title": "Shirt",
                        "variants": {
                            "nodes": [
                                {"sku": "SH-S", "price": "10.00", "inventoryQuantity": 4},
                                {"sku": "SH-M", "price": "10.00", "inventoryQuantity": None},
                                {"sku": "", "price": "9", "inventoryQuantity": 1},
                            ]
                        },
                    }
                ],
                "pageInfo": {"hasNextPage": False},
            }
        }
    }
    f = Fake([body, body], {"access_token": "t"})
    a = shop(f)
    assert [(p.item_code, p.price) for p in a.pull_products()] == [("SH-S", 10.0), ("SH-M", 10.0)]
    assert [(s.item_code, s.qty) for s in a.pull_stock()] == [("SH-S", 4.0)]


def test_throttled_is_retried_then_access_denied_is_plain():
    throttled = {"errors": [{"message": "x", "extensions": {"code": "THROTTLED"}}]}
    ok = {"data": {"products": {"nodes": []}}}
    shop(Fake([throttled, ok], {"access_token": "t"})).test_connection()
    denied = {"errors": [{"message": "secret detail", "extensions": {"code": "ACCESS_DENIED"}}]}
    with pytest.raises(StoreError) as e:
        shop(Fake([denied], {"access_token": "t"})).test_connection()
    assert "secret detail" not in str(e.value) and "scopes" in str(e.value)


def test_no_token_explains_the_organization_rule_and_inputs_are_checked():
    with pytest.raises(StoreError) as e:
        shop(Fake([], None), "cid:S3CRETVALUE").test_connection()
    assert "same Shopify organization" in str(e.value) and "S3CRETVALUE" not in str(e.value)
    for bad in ("evil.example.com", "demo.myshopify.com.evil.com", "http://x"):
        with pytest.raises(StoreError):
            ShopifyAdapter(bad, "a:b", "2026-10")
    with pytest.raises(StoreError):
        ShopifyAdapter("demo.myshopify.com", "a:b", "")  # version is a setting, never assumed
    assert json.dumps(ORDER)  # fixture stays plain JSON
