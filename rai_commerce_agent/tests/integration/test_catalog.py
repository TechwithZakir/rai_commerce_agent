"""Catalog, import and tenant isolation of items on a real site.

Run:  bench --site <site> run-tests --module rai_commerce_agent.tests.integration.test_catalog
"""

import frappe
from frappe.tests import IntegrationTestCase

from rai_commerce_agent.commerce_agent_shop import catalog
from rai_commerce_agent.commerce_agent_shop.importer import import_products
from rai_commerce_agent.commerce_agent_tenancy.context import tenant_context
from rai_commerce_agent.constants import OWNER_FIELD, SETTINGS, SYNC_LOG
from rai_commerce_agent.platform_api import products as app
from rai_commerce_agent.tests.integration.test_tenant_isolation import TENANTS, _make_tenant

CSV_A = (
    "item_code,item_name,price,aliases\n"
    "RAI-T-SHIRT,Blue Shirt,1200,নীল শার্ট|tee\n"
    "RAI-T-CAP,Red Cap,350,\n"
    "RAI-T-NOSTOCK,Green Hat,500,\n"
    "RAI-T-BAD,Bad Price,abc,\n"
)
CODES = ("RAI-T-SHIRT", "RAI-T-CAP", "RAI-T-NOSTOCK")


class TestCatalog(IntegrationTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")
        for spec in TENANTS.values():
            _make_tenant(spec)
        cls.a, cls.b = TENANTS["A"]["company"], TENANTS["B"]["company"]
        # A site that never ran ERPNext's setup wizard has neither; real tenant sites do.
        if not frappe.db.exists("UOM", "Nos"):
            frappe.get_doc({"doctype": "UOM", "uom_name": "Nos"}).insert(ignore_permissions=True)
        if not frappe.db.exists("Item Group", "All Item Groups"):
            frappe.get_doc(
                {"doctype": "Item Group", "item_group_name": "All Item Groups", "is_group": 1}
            ).insert(ignore_permissions=True)
        cls.lists = {}
        for company in (cls.a, cls.b):
            name = f"RAI Test List {company}"
            if not frappe.db.exists("Price List", name):
                frappe.get_doc(
                    {
                        "doctype": "Price List",
                        "price_list_name": name,
                        "currency": "BDT",
                        "selling": 1,
                        "enabled": 1,
                        OWNER_FIELD: company,
                    }
                ).insert(ignore_permissions=True)
            frappe.db.set_value(SETTINGS, company, "selling_price_list", name)
            cls.lists[company] = name
        frappe.db.commit()
        cls.report = import_products(cls.a, CSV_A)
        if cls.report.created != 3:
            raise AssertionError(f"import did not load the good rows: {cls.report}")
        warehouse = frappe.db.get_value("Warehouse", {"company": cls.a, "is_group": 0})
        for code, qty in (("RAI-T-SHIRT", 10), ("RAI-T-CAP", 0)):
            if not frappe.db.exists("Bin", {"item_code": code, "warehouse": warehouse}):
                frappe.get_doc(
                    {"doctype": "Bin", "item_code": code, "warehouse": warehouse, "actual_qty": qty}
                ).insert(ignore_permissions=True)
        frappe.db.commit()

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for table in ("Bin", "Item Price"):
            frappe.db.delete(table, {"item_code": ("in", CODES + ("RAI-T-BAD",))})
        for code in CODES:
            if frappe.db.exists("Item", code):
                frappe.delete_doc("Item", code, force=True, ignore_permissions=True)
        for name in frappe.get_all(SYNC_LOG, filters={"company": ("in", [cls.a, cls.b])}, pluck="name"):
            frappe.delete_doc(SYNC_LOG, name, force=True, ignore_permissions=True)
        for name in cls.lists.values():
            if frappe.db.exists("Price List", name):
                frappe.db.set_value(SETTINGS, {"selling_price_list": name}, "selling_price_list", None)
                frappe.delete_doc("Price List", name, force=True, ignore_permissions=True)
        frappe.db.commit()
        super().tearDownClass()

    def test_import_reports_the_bad_row_and_loads_the_rest(self):
        self.assertEqual((self.report.created, self.report.rejected), (3, 1))
        self.assertEqual(self.report.problems[0]["row"], 5)
        self.assertEqual(frappe.db.get_value("Item", "RAI-T-SHIRT", OWNER_FIELD), self.a)

    def test_search_by_bangla_alias_and_latin_name(self):
        with tenant_context(self.a):
            bangla = catalog.search(self.a, "নীল শার্ট")
            latin = catalog.search(self.a, "blue shirt")
            alias = catalog.search(self.a, "tee")
        for hits in (bangla, latin, alias):
            self.assertEqual(hits[0].item_code, "RAI-T-SHIRT")
        self.assertEqual((bangla[0].price, bangla[0].currency), (1200.0, "BDT"))

    def test_stock_states(self):
        with tenant_context(self.a):
            shirt = catalog.get_item(self.a, "RAI-T-SHIRT")
            cap = catalog.get_item(self.a, "RAI-T-CAP")
            hat = catalog.get_item(self.a, "RAI-T-NOSTOCK")
        self.assertEqual((shirt.availability, shirt.available_qty), (catalog.IN_STOCK, 10.0))
        self.assertEqual(cap.availability, catalog.OUT_OF_STOCK)
        self.assertEqual(hat.availability, catalog.NO_STOCK_RECORD)
        self.assertFalse(hat.available)

    def test_tenant_b_sees_none_of_a_items(self):
        with tenant_context(self.b):
            self.assertEqual(catalog.search(self.b, "shirt"), [])
            self.assertIsNone(catalog.get_item(self.b, "RAI-T-SHIRT"))

    def test_caller_cannot_search_another_tenants_company(self):
        with tenant_context(self.b), self.assertRaises(frappe.PermissionError):
            catalog.search(self.a, "shirt")

    def test_tenant_b_cannot_take_over_an_existing_item_code(self):
        report = import_products(self.b, "item_code,item_name,price\nRAI-T-SHIRT,Mine now,1\n")
        self.assertEqual((report.created, report.updated, report.rejected), (0, 0, 1))
        self.assertEqual(frappe.db.get_value("Item", "RAI-T-SHIRT", OWNER_FIELD), self.a)
        self.assertNotIn("Blue Shirt", report.problems[0]["problem"])

    def test_item_not_marked_sellable_is_not_found(self):
        frappe.db.set_value("Item", "RAI-T-CAP", "rai_ai_sellable", 0)
        try:
            with tenant_context(self.a):
                self.assertEqual(catalog.search(self.a, "red cap"), [])
        finally:
            frappe.db.set_value("Item", "RAI-T-CAP", "rai_ai_sellable", 1)

    def test_import_without_a_price_list_rejects_every_row(self):
        frappe.db.set_value(SETTINGS, self.b, "selling_price_list", None)
        try:
            report = import_products(self.b, "item_code,item_name,price\nRAI-T-NEW,New,1\n")
        finally:
            frappe.db.set_value(SETTINGS, self.b, "selling_price_list", self.lists[self.b])
        self.assertEqual((report.created, report.rejected), (0, 1))
        self.assertFalse(frappe.db.exists("Item", "RAI-T-NEW"))

    def test_import_method_uses_the_session_company_and_needs_admin_role(self):
        frappe.set_user(TENANTS["B"]["user"])
        try:
            result = app.import_products_csv("item_code,item_name,price\nRAI-T-SHIRT,X,1\n")
        finally:
            frappe.set_user("Administrator")
        self.assertEqual(result["rejected"], 1)  # B's session, A's code: refused
        self.assertEqual(frappe.db.get_value("Item", "RAI-T-SHIRT", OWNER_FIELD), self.a)
