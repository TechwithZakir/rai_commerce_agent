"""Product import from CSV for one tenant, with a validation report.

Good rows are loaded, bad rows are rejected and listed (row, problem). An item code that already
belongs to another company is refused with a generic message, so nothing about other tenants leaks.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import frappe
from frappe import _

from rai_commerce_agent.commerce_agent_shop import sync_log
from rai_commerce_agent.commerce_agent_shop.stores.base import ProductDTO
from rai_commerce_agent.commerce_agent_shop.stores.sheet import RowProblem, parse_csv
from rai_commerce_agent.commerce_agent_tenancy.context import tenant_context
from rai_commerce_agent.constants import OWNER_FIELD, TENANT_SETTINGS

DEFAULT_UOM = "Nos"


@dataclass
class ImportReport:
    created: int = 0
    updated: int = 0
    rejected: int = 0
    problems: list[dict] = field(default_factory=list)

    def reject(self, row: int, problem: str) -> None:
        self.rejected += 1
        self.problems.append(asdict(RowProblem(row, problem)))


def import_products(company: str, csv_text: str | bytes, dry_run: bool = False) -> ImportReport:
    """Create or update this company's items and prices from CSV text.

    ``dry_run`` does everything, so every row meets the same checks, and then undoes it all: the report shows
    what an import would do, and nothing is kept or logged.
    """
    with tenant_context(company):
        frappe.db.savepoint("rai_import_all")
        report = ImportReport()
        parsed = parse_csv(csv_text)
        for problem in parsed.problems:
            report.reject(problem.row, problem.problem)

        price_list = frappe.db.get_value(TENANT_SETTINGS, company, "selling_price_list")
        if parsed.products and not _price_list_is_ours(company, price_list):
            for row, _product in parsed.products:
                report.reject(
                    row, "No selling price list is set for this company, so prices cannot be saved."
                )
            parsed.products = []

        for row, product in parsed.products:
            try:
                frappe.db.savepoint("rai_import_row")
                existed, item_name = _upsert_item(company, product)
                _upsert_price(company, price_list, product, item_name)
                report.updated += existed
                report.created += not existed
            except _RowRejected as exc:
                frappe.db.rollback(save_point="rai_import_row")
                report.reject(row, str(exc))
            except frappe.ValidationError as exc:
                # Frappe's own validation text is written for users (for example a missing item group).
                frappe.db.rollback(save_point="rai_import_row")
                report.reject(row, f"Could not save this row: {frappe.utils.strip_html(str(exc))[:200]}")
            except Exception as exc:
                frappe.db.rollback(save_point="rai_import_row")
                frappe.log_error(title="RAI product import row failed")
                report.reject(row, f"Could not save this row ({type(exc).__name__}).")

        if dry_run:
            frappe.db.rollback(save_point="rai_import_all")
            return report

        status = "ok" if not report.rejected else ("partial" if report.created + report.updated else "failed")
        sync_log.write(
            company,
            "import",
            "Item",
            report.created + report.updated,
            status,
            error="\n".join(f"row {p['row']}: {p['problem']}" for p in report.problems[:50]) or None,
        )
        return report


class _RowRejected(Exception):
    pass


def _price_list_is_ours(company: str, price_list: str | None) -> bool:
    return bool(price_list) and frappe.db.get_value("Price List", price_list, OWNER_FIELD) == company


def _upsert_item(company: str, product: ProductDTO) -> tuple[bool, str]:
    """Returns (already existed, item name). Refuses an item that belongs to someone else."""
    existing = frappe.db.get_value("Item", product.item_code, [OWNER_FIELD], as_dict=True)
    aliases = "\n".join(product.aliases)
    if existing:
        if existing.get(OWNER_FIELD) != company:
            raise _RowRejected("This item code is not available.")
        frappe.db.set_value(
            "Item",
            product.item_code,
            {
                "item_name": product.item_name,
                "rai_aliases": aliases,
                "rai_ai_sellable": 1,
                "description": product.description or None,
            },
        )
        return True, product.item_code
    group = product.item_group or (
        "Products" if frappe.db.exists("Item Group", "Products") else "All Item Groups"
    )
    doc = frappe.get_doc(
        {
            "doctype": "Item",
            "item_code": product.item_code,
            "item_name": product.item_name,
            "item_group": group,
            "stock_uom": product.uom or DEFAULT_UOM,
            "is_stock_item": 1,
            "description": product.description or product.item_name,
            "rai_aliases": aliases,
            "rai_ai_sellable": 1,
            OWNER_FIELD: company,
        }
    )
    doc.flags.ignore_permissions = True
    doc.insert()
    return False, doc.name


def _upsert_price(company: str, price_list: str, product: ProductDTO, item_name: str) -> None:
    name = frappe.db.get_value(
        "Item Price", {"item_code": item_name, "price_list": price_list, OWNER_FIELD: company}
    )
    if name:
        frappe.db.set_value("Item Price", name, "price_list_rate", product.price)
        return
    currency = frappe.db.get_value("Price List", price_list, "currency")
    doc = frappe.get_doc(
        {
            "doctype": "Item Price",
            "item_code": item_name,
            "price_list": price_list,
            "price_list_rate": product.price,
            "currency": currency,
            "selling": 1,
            OWNER_FIELD: company,
        }
    )
    doc.flags.ignore_permissions = True
    doc.insert()


def require_text(value) -> None:
    if not value or not str(value).strip():
        frappe.throw(_("The CSV file is empty."))
