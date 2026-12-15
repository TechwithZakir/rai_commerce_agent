"""ERPNext adapter: reads the tenant's own items, prices and stock straight from the database.

Every query is limited to the tenant's company: items and prices by the shared owner field, stock by
the warehouse's company.
"""

from __future__ import annotations

import frappe

from rai_commerce_agent.commerce_agent_shop.stores.base import ProductDTO, StockDTO, StoreAdapter
from rai_commerce_agent.commerce_agent_shop.textmatch import split_aliases
from rai_commerce_agent.constants import OWNER_FIELD, TENANT_SETTINGS


class ErpnextAdapter(StoreAdapter):
    def __init__(self, company: str):
        if not company:
            raise ValueError("company is required")
        self.company = company

    def price_list(self) -> str | None:
        return frappe.db.get_value(TENANT_SETTINGS, self.company, "selling_price_list")

    def pull_products(self, since=None) -> list[ProductDTO]:
        items = frappe.get_all(
            "Item",
            filters={OWNER_FIELD: self.company, "disabled": 0, "rai_ai_sellable": 1},
            fields=["name", "item_name", "rai_aliases", "stock_uom", "item_group", "description"],
            limit_page_length=0,
        )
        prices = self.prices([i.name for i in items])
        return [
            ProductDTO(
                item_code=i.name,
                item_name=i.item_name,
                price=prices.get(i.name),
                aliases=tuple(split_aliases(i.rai_aliases)),
                uom=i.stock_uom,
                item_group=i.item_group,
                description=i.description or "",
            )
            for i in items
        ]

    def prices(self, item_codes: list[str]) -> dict[str, float]:
        price_list = self.price_list()
        if not price_list or not item_codes:
            return {}
        # The price list itself must be this company's; otherwise nothing is quoted.
        if frappe.db.get_value("Price List", price_list, OWNER_FIELD) != self.company:
            return {}
        rows = frappe.get_all(
            "Item Price",
            filters={"price_list": price_list, "item_code": ("in", item_codes), OWNER_FIELD: self.company},
            fields=["item_code", "price_list_rate", "valid_from"],
            order_by="valid_from asc",
            limit_page_length=0,
        )
        today = frappe.utils.today()
        result: dict[str, float] = {}
        for r in rows:  # ascending: a later valid_from overwrites an earlier one
            if not r.valid_from or str(r.valid_from) <= today:
                result[r.item_code] = float(r.price_list_rate or 0)
        return result

    def pull_stock(self, since=None) -> list[StockDTO]:
        rows = frappe.db.sql(
            """
            select b.item_code, b.warehouse, b.actual_qty
            from `tabBin` b
            join `tabWarehouse` w on w.name = b.warehouse
            where w.company = %s
            """,
            (self.company,),
            as_dict=True,
        )
        return [StockDTO(r.item_code, r.warehouse, float(r.actual_qty or 0)) for r in rows]
