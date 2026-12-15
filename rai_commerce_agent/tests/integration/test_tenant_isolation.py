"""Two-tenant leak test for the Commerce DocTypes.

Run on a bench site that has reckon_saas_platform and reckon_sales_agent installed:
    bench --site <site> run-tests --module rai_commerce_agent.tests.integration.test_tenant_isolation

Everything created here is removed again in tearDownClass.
"""

import frappe
from frappe.tests import IntegrationTestCase

from rai_commerce_agent.commerce_agent_tenancy.context import TenantNotSet, get_tenant, tenant_job
from rai_commerce_agent.constants import ADMIN_ROLE, SETTINGS, STORE_CONNECTION
from rai_commerce_agent.seed import run_commerce_seed

TENANTS = {
    "A": {"company": "RAI Leak Test A", "abbr": "RLA", "user": "rai-leak-a@example.com"},
    "B": {"company": "RAI Leak Test B", "abbr": "RLB", "user": "rai-leak-b@example.com"},
}


def _make_tenant(spec: dict) -> None:
    if not frappe.db.exists("Company", spec["company"]):
        frappe.get_doc(
            {
                "doctype": "Company",
                "company_name": spec["company"],
                "abbr": spec["abbr"],
                "default_currency": "BDT",
                "country": "Bangladesh",
            }
        ).insert(ignore_permissions=True)
    if not frappe.db.exists("User", spec["user"]):
        frappe.get_doc(
            {
                "doctype": "User",
                "email": spec["user"],
                "first_name": spec["company"],
                "send_welcome_email": 0,
                "enabled": 1,
            }
        ).insert(ignore_permissions=True)
    if not frappe.db.exists("Tenant User Assignment", {"user": spec["user"], "company": spec["company"]}):
        frappe.get_doc(
            {
                "doctype": "Tenant User Assignment",
                "user": spec["user"],
                "company": spec["company"],
                "role_profile": "Company Admin",
                "active": 1,
                "is_default": 1,
            }
        ).insert(ignore_permissions=True)
    # The platform's team sync may reshape roles; give the Sales Agent admin role after it has run.
    frappe.get_doc("User", spec["user"]).add_roles(ADMIN_ROLE)
    run_commerce_seed(spec["company"], "test")
    if not frappe.db.exists(STORE_CONNECTION, {"company": spec["company"]}):
        frappe.get_doc(
            {
                "doctype": STORE_CONNECTION,
                "company": spec["company"],
                "platform": "sheet",
            }
        ).insert(ignore_permissions=True)


class TestTenantIsolation(IntegrationTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")
        for spec in TENANTS.values():
            _make_tenant(spec)
        frappe.db.commit()
        cls.a, cls.b = TENANTS["A"], TENANTS["B"]
        cls.b_conn = frappe.db.get_value(STORE_CONNECTION, {"company": cls.b["company"]}, "name")

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for spec in TENANTS.values():
            for doctype in (STORE_CONNECTION, SETTINGS):
                for name in frappe.get_all(doctype, filters={"company": spec["company"]}, pluck="name"):
                    frappe.delete_doc(doctype, name, force=True, ignore_permissions=True)
            for name in frappe.get_all(
                "Tenant User Assignment", filters={"user": spec["user"]}, pluck="name"
            ):
                frappe.delete_doc("Tenant User Assignment", name, force=True, ignore_permissions=True)
            if frappe.db.exists("User", spec["user"]):
                frappe.delete_doc("User", spec["user"], force=True, ignore_permissions=True)
            if frappe.db.exists("Company", spec["company"]):
                frappe.delete_doc("Company", spec["company"], force=True, ignore_permissions=True)
        frappe.db.commit()
        super().tearDownClass()

    def tearDown(self):
        frappe.set_user("Administrator")

    def test_list_shows_only_own_company(self):
        frappe.set_user(self.a["user"])
        for doctype in (SETTINGS, STORE_CONNECTION):
            companies = {row.company for row in frappe.get_list(doctype, fields=["company"])}
            self.assertEqual(companies, {self.a["company"]}, doctype)
            self.assertEqual(frappe.get_list(doctype, filters={"company": self.b["company"]}), [])

    def test_cannot_read_write_or_delete_other_tenant_record(self):
        frappe.set_user(self.a["user"])
        self.assertFalse(frappe.has_permission(SETTINGS, "read", doc=self.b["company"]))
        with self.assertRaises(frappe.PermissionError):
            frappe.client.get(STORE_CONNECTION, self.b_conn)
        with self.assertRaises(frappe.PermissionError):
            frappe.client.set_value(SETTINGS, self.b["company"], "stock_buffer", 99)
        with self.assertRaises(frappe.PermissionError):
            frappe.client.delete(STORE_CONNECTION, self.b_conn)
        self.assertTrue(frappe.db.exists(STORE_CONNECTION, self.b_conn))

    def test_cannot_move_own_record_to_other_company(self):
        frappe.set_user(self.a["user"])
        doc = frappe.get_doc(SETTINGS, self.a["company"])
        doc.company = self.b["company"]
        with self.assertRaises((frappe.ValidationError, frappe.PermissionError)):
            doc.save()

    def test_whitelisted_method_refuses_other_company(self):
        frappe.set_user(self.a["user"])
        with self.assertRaises(frappe.PermissionError):
            frappe.call("rai_commerce_agent.tests.helpers.settings_for_company", company=self.b["company"])
        own = frappe.call("rai_commerce_agent.tests.helpers.settings_for_company", company=self.a["company"])
        self.assertEqual(own["company"], self.a["company"])

    def test_tenant_resolves_from_session_user(self):
        frappe.set_user(self.a["user"])
        self.assertEqual(frappe.call("rai_commerce_agent.tests.helpers.current_tenant"), self.a["company"])
        frappe.set_user(self.b["user"])
        self.assertEqual(frappe.call("rai_commerce_agent.tests.helpers.current_tenant"), self.b["company"])

    def test_background_job_without_company_fails(self):
        @tenant_job
        def job():
            return get_tenant()

        with self.assertRaises(TenantNotSet):
            job()

    def test_background_job_runs_for_its_company_only(self):
        @tenant_job
        def job():
            return frappe.get_all(SETTINGS, filters={"company": get_tenant()}, pluck="company")

        self.assertEqual(job(company=self.a["company"]), [self.a["company"]])
        self.assertEqual(job(company=self.b["company"]), [self.b["company"]])

    def test_platform_scoping_audit_finds_no_open_doctype(self):
        from reckon_saas_platform.tenant_audit import audit_modules

        self.assertEqual(audit_modules().get("commerce_agent", []), [])
