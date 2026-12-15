"""Commerce API: per-shop isolation of stores, couriers, parcels, orders and products.

Run on the test site (needs reckon_saas_platform and reckon_sales_agent installed):
    bench --site <site> run-tests --module rai_commerce_agent.tests.integration.test_commerce_api
"""

import json
from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase

from rai_commerce_agent.commerce_agent_shop.importer import import_products
from rai_commerce_agent.constants import SETTINGS, USER_ROLE
from rai_commerce_agent.platform_api import products
from rai_commerce_agent.tests.integration.test_tenant_isolation import TENANTS, _make_tenant

STAFF = {"company": TENANTS["A"]["company"], "user": "rai-leak-a-staff@example.com"}
DOCTYPES = (
    "Commerce Parcel",
    "Commerce Order Snapshot",
    "Commerce Courier Connection",
    "Commerce Store Connection",
    "Commerce Sync Log",
)


def _staff_user():
    """A user of company A with only the User role."""
    if not frappe.db.exists("User", STAFF["user"]):
        frappe.get_doc(
            {
                "doctype": "User",
                "email": STAFF["user"],
                "first_name": "Staff",
                "send_welcome_email": 0,
                "enabled": 1,
            }
        ).insert(ignore_permissions=True)
    if not frappe.db.exists("Tenant User Assignment", {"user": STAFF["user"]}):
        frappe.get_doc(
            {
                "doctype": "Tenant User Assignment",
                "user": STAFF["user"],
                "company": STAFF["company"],
                "role_profile": "Company Admin",
                "active": 1,
                "is_default": 1,
            }
        ).insert(ignore_permissions=True)
    user = frappe.get_doc("User", STAFF["user"])
    for role in [r for r in frappe.get_roles(STAFF["user"]) if r == "Reckon Sales Agent Admin"]:
        user.remove_roles(role)
    user.add_roles(USER_ROLE)


class TestCommerceApi(IntegrationTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")
        for spec in TENANTS.values():
            _make_tenant(spec)
        _staff_user()
        cls.a, cls.b = TENANTS["A"], TENANTS["B"]
        frappe.db.commit()

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        companies = [s["company"] for s in TENANTS.values()]
        for doctype in (*DOCTYPES, SETTINGS):
            for name in frappe.get_all(doctype, filters={"company": ("in", companies)}, pluck="name"):
                frappe.delete_doc(doctype, name, force=True, ignore_permissions=True)
        for user in (*[s["user"] for s in TENANTS.values()], STAFF["user"]):
            for name in frappe.get_all("Tenant User Assignment", filters={"user": user}, pluck="name"):
                frappe.delete_doc("Tenant User Assignment", name, force=True, ignore_permissions=True)
            if frappe.db.exists("User", user):
                frappe.delete_doc("User", user, force=True, ignore_permissions=True)
        for company in companies:
            if frappe.db.exists("Company", company):
                frappe.delete_doc("Company", company, force=True, ignore_permissions=True)
        frappe.db.commit()
        super().tearDownClass()

    def setUp(self):
        frappe.set_user("Administrator")
        companies = [s["company"] for s in TENANTS.values()]
        for doctype in DOCTYPES:
            for name in frappe.get_all(doctype, filters={"company": ("in", companies)}, pluck="name"):
                frappe.delete_doc(doctype, name, force=True, ignore_permissions=True)

    def _visible(self, doctype):
        """What the signed-in user can list through Frappe's permission layer (no access counts as nothing)."""
        try:
            return frappe.get_list(doctype, limit_page_length=5)
        except frappe.PermissionError:
            return []

    def _fake_store(self, orders):
        from rai_commerce_agent.commerce_agent_shop.stores.http import StoreError

        class Fake:
            def test_connection(self):
                if getattr(Fake, "refuse", False):
                    raise StoreError("The store refused the keys.")

            def pull_orders(self, since=None):
                return orders

            def pull_products(self, since=None):
                return []

            def pull_stock(self, since=None):
                return []

        return Fake

    def test_store_keys_are_tested_first_admin_only_never_returned_and_per_shop(self):
        from rai_commerce_agent.commerce_agent_shop.stores.base import OrderDTO
        from rai_commerce_agent.platform_api import connections, integrations

        order = OrderDTO(
            "7", "1007", "completed", 99.5, "BDT", "Rina", "1555000", (("Shirt", "S1", 1.0),), "21A", "RedX"
        )
        Fake = self._fake_store([order])
        with (
            mock.patch.object(connections.store_factory, "build", lambda *a, **k: Fake()),
            mock.patch("rai_commerce_agent.commerce_agent_shop.order_sync.factory.build", lambda *a, **k: Fake()),
        ):
            frappe.set_user(STAFF["user"])
            with self.assertRaises(frappe.PermissionError):
                connections.connect_store("woo", "https://a.example", "ck", "cs-SECRET-1")
            frappe.set_user(self.a["user"])
            Fake.refuse = True
            with self.assertRaises(frappe.ValidationError):  # the store refused: nothing is saved
                connections.connect_store("woo", "https://a.example", "ck", "cs-SECRET-1")
            self.assertFalse(frappe.db.exists("Commerce Store Connection", {"company": self.a["company"]}))
            Fake.refuse = False
            state = connections.connect_store("woo", "https://a.example", "ck", "cs-SECRET-1")
            self.assertTrue(state["stores"]["woo"]["connected"])
            self.assertNotIn("SECRET-1", frappe.as_json(integrations.list_integrations()))
            result = connections.sync_store_now("woo")
            self.assertTrue(result["ok"])
            self.assertEqual(frappe.db.count("Commerce Order Snapshot", {"company": self.a["company"]}), 1)
            frappe.set_user(self.b["user"])
            self.assertEqual(connections.shops_state(self.b["company"])["stores"], {})
            with self.assertRaises(frappe.DoesNotExistError):  # B cannot sync or drop A's connection
                connections.sync_store_now("woo")
            self.assertEqual(self._visible("Commerce Order Snapshot"), [])

    def _snapshot(self, company, number, phone, status, total):
        from rai_commerce_agent.commerce_agent_shop.order_sync import upsert_snapshot
        from rai_commerce_agent.commerce_agent_shop.stores.base import OrderDTO

        conn = frappe.get_doc(
            {
                "doctype": "Commerce Store Connection",
                "company": company,
                "platform": "woo",
                "base_url": "https://x.example",
            }
        )
        if not frappe.db.exists("Commerce Store Connection", conn.name or f"{company}-woo"):
            conn.flags.ignore_permissions = True
            conn.insert()
        name = f"{company}-woo"
        return upsert_snapshot(company, name, OrderDTO(number, number, status, total, "BDT", "X", phone))

    def test_courier_keys_parcels_and_status_only_move_forward(self):
        from rai_commerce_agent.commerce_agent_fulfilment import tracking
        from rai_commerce_agent.commerce_agent_fulfilment.couriers.base import CourierEvent, TrackResult
        from rai_commerce_agent.commerce_agent_shop.stores.http import StoreError
        from rai_commerce_agent.platform_api import connections

        class Fake:
            def __init__(self, *a, **k):
                pass

            def test_connection(self):
                pass

            status = "delivered"

            def track(self, ref, kind="tracking"):
                if ref == "BAD":
                    raise StoreError("The store refused the keys.")
                return TrackResult(
                    self.status, self.status, [CourierEvent(ref, self.status, self.status, "text", "t")]
                )

        with mock.patch.object(connections.courier_factory, "build", lambda *a, **k: Fake()):
            frappe.set_user(STAFF["user"])
            with self.assertRaises(frappe.PermissionError):
                connections.connect_courier("redx", "TOKEN-XYZ")
            frappe.set_user(self.a["user"])
            state = connections.connect_courier("redx", "TOKEN-XYZ")
            self.assertTrue(state["couriers"]["redx"]["connected"])
            self.assertNotIn("TOKEN-XYZ", frappe.as_json(state))
            parcel = tracking.link_parcel(self.a["company"], "redx", "21A", "tracking")
            tracking.refresh(parcel, Fake())
            self.assertEqual(frappe.db.get_value("Commerce Parcel", parcel, "status"), "delivered")
            Fake.status = "in_transit"  # an older word arrives later: the status must not go back
            tracking.refresh(parcel, Fake())
            self.assertEqual(frappe.db.get_value("Commerce Parcel", parcel, "status"), "delivered")
            bad = tracking.link_parcel(self.a["company"], "redx", "BAD", "tracking")
            tracking.refresh(bad, Fake())
            self.assertIn("refused", frappe.db.get_value("Commerce Parcel", bad, "last_error"))
            frappe.set_user(self.b["user"])
            self.assertEqual(connections.shops_state(self.b["company"])["couriers"], {})
            self.assertEqual(self._visible("Commerce Parcel"), [])

    def test_orders_screen_is_per_shop_masks_phones_and_only_admins_refresh(self):
        from rai_commerce_agent.commerce_agent_fulfilment import tracking
        from rai_commerce_agent.platform_api import orders

        a_snap = self._snapshot(self.a["company"], "7001", "+8801711000111", "shipped", 10.0)
        self._snapshot(
            self.b["company"], "7001", "+8801711000111", "pending", 20.0
        )  # same number, other shop
        parcel = tracking.link_parcel(self.a["company"], "redx", "21A", "tracking", a_snap)
        frappe.set_user(self.a["user"])
        rows = orders.list_orders()
        self.assertEqual([(r["number"], r["total"]) for r in rows], [("7001", 10.0)])
        self.assertEqual(rows[0]["phone"], "***111")
        self.assertNotIn("8801711000111", frappe.as_json([rows, orders.order_detail(a_snap)]))
        self.assertEqual(orders.count_orders(), 1)
        self.assertEqual(orders.count_orders(q="nothing-matches"), 0)
        self.assertEqual(orders.overview()["parcels"], 1)
        self.assertEqual([p["reference"] for p in orders.list_parcels()], ["21A"])
        frappe.set_user(self.b["user"])
        self.assertEqual([r["total"] for r in orders.list_orders()], [20.0])
        self.assertEqual(orders.list_parcels(), [])
        with self.assertRaises(frappe.DoesNotExistError):  # B cannot open A's order or refresh A's parcel
            orders.order_detail(a_snap)
        with self.assertRaises(frappe.DoesNotExistError):
            orders.refresh_parcel(parcel)
        frappe.set_user(STAFF["user"])
        with self.assertRaises(frappe.PermissionError):  # staff may read, not refresh
            orders.refresh_parcel(parcel)

    def test_redx_callback_address_is_per_shop_and_events_stay_in_their_shop(self):
        from unittest import mock as _m

        from rai_commerce_agent.commerce_agent_fulfilment import redx_webhook
        from rai_commerce_agent.commerce_agent_tenancy.scope import insert_as_system
        from rai_commerce_agent.constants import COURIER_CONNECTION, PARCEL
        from rai_commerce_agent.platform_api import connections

        for t in (self.a, self.b):
            insert_as_system(
                frappe.get_doc(
                    {
                        "doctype": COURIER_CONNECTION,
                        "company": t["company"],
                        "courier": "redx",
                        "api_key": "k",
                    }
                )
            )
        a_snap = self._snapshot(self.a["company"], "8001", "+8801711000111", "shipped", 10.0)
        self._snapshot(self.b["company"], "8001", "+8801711000111", "shipped", 10.0)
        frappe.set_user(STAFF["user"])
        with self.assertRaises(frappe.PermissionError):
            connections.create_redx_webhook()
        frappe.set_user(self.a["user"])
        url = connections.create_redx_webhook()["url"]
        token = url.split("token=")[1]
        self.assertFalse(
            frappe.db.exists(COURIER_CONNECTION, {"webhook_token_hash": token})
        )  # only the hash is stored
        self.assertTrue(connections.shops_state()["couriers"]["redx"]["webhook_set"])
        frappe.set_user("Guest")
        body = json.dumps({"tracking_number": "21A", "status": "delivered", "message_en": "done"}).encode()
        req = _m.MagicMock()
        req.get_data.return_value = body
        with _m.patch.object(frappe, "request", req, create=True):
            self.assertEqual(redx_webhook.receive(token="nope" * 8).status_code, 403)
            # 21A is on shop A's own order only after it is linked or carries that tracking number
            self.assertEqual(redx_webhook.receive(token=token).status_code, 200)
        self.assertFalse(frappe.db.exists(PARCEL, {"reference": "21A"}))  # no order carries it: ignored
        frappe.db.set_value("Commerce Order Snapshot", a_snap, "tracking_number", "21A")
        with _m.patch.object(frappe, "request", req, create=True):
            redx_webhook.receive(token=token)
            req.get_data.return_value = json.dumps(
                {"tracking_number": "21A", "status": "delivery-in-progress"}
            ).encode()
            redx_webhook.receive(token=token)  # a late, older word cannot undo delivered
        rows = frappe.get_all(
            PARCEL, filters={"reference": "21A"}, fields=["company", "status", "raw_status"]
        )
        self.assertEqual([r.company for r in rows], [self.a["company"]])  # shop B never got a parcel
        self.assertEqual(rows[0].status, "delivered")

    def test_products_list_search_count_and_dry_run_are_per_company(self):
        lists = {}
        for spec in (self.a, self.b):
            name = f"RAI UI List {spec['company']}"
            if not frappe.db.exists("Price List", name):
                frappe.get_doc(
                    {
                        "doctype": "Price List",
                        "price_list_name": name,
                        "currency": "BDT",
                        "selling": 1,
                        "enabled": 1,
                        "rd_company": spec["company"],
                    }  # fmt: skip
                ).insert(ignore_permissions=True)
            frappe.db.set_value(SETTINGS, spec["company"], "selling_price_list", name)
            lists[spec["company"]] = name
        codes = ("RAI-UI-A1", "RAI-UI-A2", "RAI-UI-A3", "RAI-UI-B1")
        try:
            rows_a = "item_code,item_name,price\nRAI-UI-A1,Alpha Shirt,100\nRAI-UI-A2,Alpha Cap,200\nRAI-UI-A3,Zulu Shoe,300\n"
            self.assertEqual(import_products(self.a["company"], rows_a).created, 3)
            self.assertEqual(
                import_products(
                    self.b["company"], "item_code,item_name,price\nRAI-UI-B1,Alpha Secret,50\n"
                ).created,
                1,
            )
            frappe.set_user(self.a["user"])
            listed = products.list_products()
            self.assertEqual([p["item_code"] for p in listed], ["RAI-UI-A2", "RAI-UI-A1", "RAI-UI-A3"])
            self.assertEqual(products.count_products(), 3)
            self.assertEqual([p["item_code"] for p in products.list_products(q="shirt")], ["RAI-UI-A1"])
            self.assertEqual(products.count_products(q="alpha"), 2)  # B's "Alpha Secret" is not counted
            self.assertEqual(
                [p["item_code"] for p in products.list_products(limit=2, start=2)], ["RAI-UI-A3"]
            )
            self.assertEqual(listed[2]["price"], 300)
            # a dry run reports, and keeps nothing
            report = products.import_products_csv(
                "item_code,item_name,price\nRAI-UI-A9,New Thing,10\nRAI-UI-A1,Alpha Shirt,150\n,bad,1\n",
                dry_run=1,
            )
            self.assertEqual((report["created"], report["updated"], report["rejected"]), (1, 1, 1))
            self.assertFalse(frappe.db.exists("Item", "RAI-UI-A9"))
            self.assertEqual(products.list_products(q="shirt")[0]["price"], 100)
            frappe.set_user(STAFF["user"])
            self.assertEqual(products.count_products(), 3)  # staff may read
            with self.assertRaises(frappe.PermissionError):
                products.import_products_csv("item_code,item_name,price\nX,Y,1\n", dry_run=1)
        finally:
            frappe.set_user("Administrator")
            frappe.db.delete("Item Price", {"item_code": ("in", codes)})
            for code in (*codes, "RAI-UI-A9"):
                if frappe.db.exists("Item", code):
                    frappe.delete_doc("Item", code, force=True, ignore_permissions=True)
            for spec in (self.a, self.b):
                frappe.db.set_value(SETTINGS, spec["company"], "selling_price_list", None)
            for name in lists.values():
                if frappe.db.exists("Price List", name):
                    frappe.delete_doc("Price List", name, force=True, ignore_permissions=True)

    # -- isolation ----------------------------------------------------------
