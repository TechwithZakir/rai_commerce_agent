"""Recorded, doc-shaped responses only. No live store. Fixtures follow the fields read in the official docs."""

import pytest

from rai_commerce_agent.commerce_agent_shop.stores.bigcommerce import BigCommerceAdapter
from rai_commerce_agent.commerce_agent_shop.stores.http import Client, StoreError
from rai_commerce_agent.commerce_agent_shop.stores.woocommerce import WooCommerceAdapter


class Fake:
    """Routes by path; records every call so tests can check what was asked."""

    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def __call__(self, url, headers, params, auth):
        path = url.split("//", 1)[1].split("/", 1)[1]
        self.calls.append((path, dict(params or {}), headers, auth))
        for key, value in self.routes.items():
            if path.endswith(key):
                if callable(value):
                    return value(params)
                return value
        return 404, None, {}


def woo(routes):
    return WooCommerceAdapter(
        "https://shop.example", "ck_1:cs_1", transport=Fake(routes), sleep=lambda s: None
    )


ORDER = {
    "id": 723,
    "number": "723",
    "status": "completed",
    "total": "29.35",
    "currency": "BDT",
    "date_modified_gmt": "2026-12-01T10:00:00",
    "billing": {"first_name": "Rina", "last_name": "Akter", "phone": "01711-000111"},
    "line_items": [{"name": "Shirt", "sku": "SH-1", "quantity": 2}],
}
FULFILLMENT = [
    {
        "id": 1,
        "status": "fulfilled",
        "meta_data": [
            {"id": 2, "key": "_tracking_number", "value": "21A427TU4BN3R"},
            {"id": 3, "key": "_shipment_provider", "value": "RedX"},
        ],
    }
]


def test_woo_orders_include_tracking_and_never_use_http():
    a = woo({"/orders": (200, [ORDER], {}), "/orders/723/fulfillments": (200, FULFILLMENT, {})})
    (o,) = a.pull_orders("2026-11-01T00:00:00")
    assert (o.number, o.total, o.currency, o.phone) == ("723", 29.35, "BDT", "01711-000111")
    assert (o.tracking_number, o.courier_name) == ("21A427TU4BN3R", "RedX")
    assert o.items == (("Shirt", "SH-1", 2.0),)
    first = a.c.transport.calls[0]
    assert first[1]["modified_after"] == "2026-11-01T00:00:00" and first[3] == ("ck_1", "cs_1")
    with pytest.raises(StoreError):
        WooCommerceAdapter("http://shop.example", "a:b")


def test_woo_fulfillments_feature_off_is_not_an_error():
    a = woo({"/orders": (200, [ORDER], {})})  # fulfillments answer 404
    assert a.pull_orders()[0].tracking_number is None


def test_woo_stock_and_products():
    products = [
        {"id": 1, "sku": "A", "name": "Alpha", "price": "10", "manage_stock": True, "stock_quantity": 4},
        {
            "id": 2,
            "sku": "",
            "name": "Beta",
            "price": "",
            "manage_stock": False,
            "stock_status": "outofstock",
        },
        {
            "id": 3,
            "sku": "C",
            "name": "Gamma",
            "price": "5",
            "manage_stock": False,
            "stock_status": "instock",
        },
    ]
    a = woo({"/products": (200, products, {})})
    assert [(p.item_code, p.price) for p in a.pull_products()] == [("A", 10.0), ("woo-2", None), ("C", 5.0)]
    assert [(s.item_code, s.qty) for s in a.pull_stock()] == [("A", 4.0), ("woo-2", 0.0)]


def test_woo_pages_until_a_short_page():
    def page(params):
        return (
            200,
            [
                {"id": i, "sku": f"S{i}", "name": "x", "price": "1"}
                for i in range(100 if params["page"] == 1 else 3)
            ],
            {},
        )

    assert len(woo({"/products": page}).pull_products()) == 103


def test_errors_never_contain_url_or_key():
    for status in (401, 404, 429, 500):
        a = woo({"/products": (status, {"secret": "cs_1"}, {})})
        with pytest.raises(StoreError) as e:
            a.test_connection()
        assert "shop.example" not in str(e.value) and "cs_1" not in str(e.value)


def test_retry_on_429_then_ok():
    answers = iter([(429, None, {"Retry-After": "0"}), (200, [], {})])
    c = Client("https://x.example", transport=lambda *a: next(answers), sleep=lambda s: None)
    assert c.get("/p")[0] == []


def bc(routes):
    return BigCommerceAdapter("abc123", "tok", transport=Fake(routes), sleep=lambda s: None)


def test_bigcommerce_orders_items_and_shipments():
    order = {
        "id": 100,
        "status": "Shipped",
        "total_inc_tax": "361.9500",
        "currency_code": "BDT",
        "date_modified": "Wed, 05 Dec 2018 20:16:55 +0000",
        "billing_address": {"first_name": "Jane", "last_name": "D", "phone": "+8801711000111"},
    }
    a = bc(
        {
            "/v2/orders": (200, [order], {}),
            "/v2/orders/100/products": (200, [{"name": "Shirt", "sku": "SH-1", "quantity": 1}], {}),
            "/v2/orders/100/shipments": (
                200,
                [
                    {
                        "tracking_number": "T123",
                        "shipping_provider": "",
                        "shipping_provider_display_name": "Steadfast",
                    }
                ],
                {},
            ),
        }
    )
    (o,) = a.pull_orders("2026-11-01T00:00:00+06:00")
    assert (o.total, o.currency, o.status) == (361.95, "BDT", "Shipped")
    assert (o.tracking_number, o.courier_name) == ("T123", "Steadfast")
    call = a.c.transport.calls[0]
    assert call[2]["X-Auth-Token"] == "tok" and call[1]["min_date_modified"].startswith("2026-11-01")


def test_bigcommerce_no_content_means_no_orders_and_bad_hash_is_refused():
    assert bc({"/v2/orders": (204, None, {})}).pull_orders() == []
    with pytest.raises(StoreError):
        BigCommerceAdapter("../evil", "t")


def test_bigcommerce_accepts_the_admin_address_as_the_store_hash():
    for pasted in ("store-abc123.mybigcommerce.com", "https://store-abc123.mybigcommerce.com/manage/dashboard"):
        assert BigCommerceAdapter(pasted, "t").c.base.endswith("/stores/abc123")


def test_bigcommerce_products_variants_and_stock():
    body = {
        "data": [
            {
                "id": 1,
                "sku": "P1",
                "name": "One",
                "price": 10,
                "inventory_level": 7,
                "variants": [{"sku": "P1"}],
            },
            {
                "id": 2,
                "sku": "",
                "name": "Two",
                "price": 5,
                "inventory_level": 3,
                "variants": [{"sku": "P2A", "price": 6}, {"sku": "P2B"}],
            },
        ],
        "meta": {"pagination": {"total_pages": 1}},
    }
    a = bc({"/v3/catalog/products": (200, body, {})})
    assert [(p.item_code, p.price) for p in a.pull_products()] == [("P1", 10.0), ("P2A", 6.0), ("P2B", 5.0)]
    assert [(s.item_code, s.qty) for s in a.pull_stock()] == [("P1", 7.0)]
