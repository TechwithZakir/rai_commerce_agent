"""Product search for the agent layer: live price and available stock for one tenant.

The company filter is applied here, inside the service, and the caller's company must match the
current tenant context (CLAUDE.md rule 7). Stock rule (SDD section 9): available = Bin actual
quantity in the company's warehouses, minus the tenant's safety buffer (this app makes no reservations).
An item with no stock record is unavailable.
"""

from __future__ import annotations

from dataclasses import dataclass

import frappe

from rai_commerce_agent.commerce_agent_shop.stores.erpnext import ErpnextAdapter
from rai_commerce_agent.commerce_agent_shop.textmatch import score, split_aliases
from rai_commerce_agent.commerce_agent_tenancy.context import TenantNotSet, get_tenant
from rai_commerce_agent.constants import OWNER_FIELD, TENANT_SETTINGS

MAX_CATALOG_ITEMS = 5000
DEFAULT_LIMIT = 5

IN_STOCK = "in_stock"
OUT_OF_STOCK = "out_of_stock"
NO_STOCK_RECORD = "no_stock_record"


@dataclass(frozen=True)
class CatalogHit:
    item_code: str
    item_name: str
    price: float | None  # None: no price in the tenant's price list; the agent must not quote one
    currency: str | None
    available_qty: float
    availability: str  # in_stock | out_of_stock | no_stock_record
    score: int

    @property
    def available(self) -> bool:
        return self.availability == IN_STOCK


def available_quantity(on_hand: float | None, reserved: float, buffer: float) -> tuple[float, str]:
    """The stock rule as a pure function. ``on_hand`` is None when the item has no stock record."""
    if on_hand is None:
        return 0.0, NO_STOCK_RECORD
    qty = max(on_hand - reserved - buffer, 0.0)
    return qty, (IN_STOCK if qty > 0 else OUT_OF_STOCK)


def _assert_current_tenant(company: str) -> None:
    if not company:
        raise TenantNotSet("A company is required.")
    if get_tenant() != company:
        raise frappe.PermissionError("The company does not match the current tenant.")


def _sellable_items(company: str) -> list:
    return frappe.get_all(
        "Item",
        filters={OWNER_FIELD: company, "disabled": 0, "rai_ai_sellable": 1},
        fields=["name", "item_name", "rai_aliases", "description"],
        limit_page_length=MAX_CATALOG_ITEMS,
    )


def search(company: str, query: str, limit: int = DEFAULT_LIMIT) -> list[CatalogHit]:
    """Best matches for ``query`` among this company's AI-sellable items, with live price and stock."""
    _assert_current_tenant(company)
    ranked = []
    for item in _sellable_items(company):
        s = score(query, item.name, item.item_name, split_aliases(item.rai_aliases), item.description or "")
        if s:
            ranked.append((s, item))
    ranked.sort(key=lambda pair: (-pair[0], pair[1].item_name or ""))
    top = ranked[: max(1, min(int(limit), 20))]
    return _with_live_data(company, top)


def get_item(company: str, item_code: str) -> CatalogHit | None:
    """One item by code, only if it belongs to this company and is sellable."""
    _assert_current_tenant(company)
    row = frappe.db.get_value(
        "Item",
        {"name": item_code, OWNER_FIELD: company, "disabled": 0, "rai_ai_sellable": 1},
        ["name", "item_name", "rai_aliases", "description"],
        as_dict=True,
    )
    hits = _with_live_data(company, [(100, row)]) if row else []
    return hits[0] if hits else None


def _with_live_data(company: str, ranked: list) -> list[CatalogHit]:
    if not ranked:
        return []
    adapter = ErpnextAdapter(company)
    codes = [item.name for _, item in ranked]
    prices = adapter.prices(codes)
    price_list = adapter.price_list()
    currency = frappe.db.get_value("Price List", price_list, "currency") if price_list and prices else None
    on_hand: dict[str, float] = {}
    for stock in adapter.pull_stock():
        if stock.item_code in codes:
            on_hand[stock.item_code] = on_hand.get(stock.item_code, 0.0) + stock.qty
    buffer = float(frappe.db.get_value(TENANT_SETTINGS, company, "stock_buffer") or 0)
    hits = []
    for s, item in ranked:
        qty, availability = available_quantity(on_hand.get(item.name), 0.0, buffer)
        hits.append(
            CatalogHit(item.name, item.item_name, prices.get(item.name), currency, qty, availability, s)
        )
    return hits
