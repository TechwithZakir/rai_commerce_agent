"""Store adapter interface (SDD section 9). Adapters read and write one tenant's store.

Each adapter has recorded-response tests; none talks to a live store in CI. The tenant's system of
record decides the direction of each field; the other side may never overwrite it.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ProductDTO:
    item_code: str
    item_name: str
    price: float | None = None
    aliases: tuple[str, ...] = ()
    uom: str | None = None
    item_group: str | None = None
    description: str = ""


@dataclass(frozen=True)
class StockDTO:
    item_code: str
    warehouse: str
    qty: float


@dataclass(frozen=True)
class OrderDTO:
    """One order as the shop's store reports it. Read-only: we never create or change an order (rule 12)."""

    external_id: str
    number: str
    status: str
    total: float | None = None
    currency: str | None = None
    customer_name: str | None = None
    phone: str | None = None
    items: tuple[tuple[str, str, float], ...] = ()  # (name, sku, qty)
    tracking_number: str | None = None
    courier_name: str | None = None
    updated_at: str | None = None


@dataclass
class Event:
    kind: str
    payload: dict = field(default_factory=dict)


class StoreAdapter:
    """Interface. Phase 1.1 implements ``pull_products`` and ``pull_stock`` only; the rest arrive with orders."""

    def pull_products(self, since=None) -> list[ProductDTO]:
        raise NotImplementedError

    def pull_stock(self, since=None) -> list[StockDTO]:
        raise NotImplementedError

    def pull_orders(self, since=None) -> list[OrderDTO]:
        raise NotImplementedError

    def test_connection(self) -> None:
        """One cheap read call. Raises StoreError with a plain message when the keys do not work."""
        raise NotImplementedError

    def push_order(self, order) -> str:
        raise NotImplementedError("Phase 2")

    def push_stock(self, item, qty) -> None:
        raise NotImplementedError("Phase 2")

    def handle_webhook(self, headers, body) -> list[Event]:
        raise NotImplementedError("Phase 2")
