"""Data skills this app registers with the Reckon Sales Agent support assistant (hook ``sales_agent_data_skills``).

Read-only, Company-scoped lookups of the verified contact's own orders and parcels, plus the shop's sellable items.
The Sales Agent owns the pipeline (identity check, closed arguments, row caps, audit); this module only declares what
may be read. Never exposes phone, customer name, store connection, cost or any secret.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

try:  # the Sales Agent app is a hard dependency on a site; unit tests may run without it
    from reckon_sales_agent.conversations.assistant.data_registry import (
        REFERENCE_PATTERN,
        DataSkill,
        FieldSpec,
        OrderArgs,
    )
except ImportError:  # pragma: no cover - stand-ins with the same shape, for tests only
    REFERENCE_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9\-_/.]{0,39}$"

    @dataclass(frozen=True)
    class FieldSpec:  # type: ignore[no-redef]
        name: str
        label: str
        kind: str = "text"

    @dataclass(frozen=True)
    class DataSkill:  # type: ignore[no-redef]
        name: str
        title: str
        description: str
        doctype: str
        owner: str
        owner_field: str
        company_field: str
        fields: tuple
        args_model: type
        sensitive: bool = False
        forced: tuple = ()
        arg_filters: tuple = ()
        like_args: tuple = ()
        time_arg: tuple | None = None
        enum_filters: tuple = ()
        order_by: str = "modified desc"
        max_rows: int = 5
        max_chars: int = 1200
        default_args: dict = field(default_factory=dict)

    class OrderArgs(BaseModel):  # type: ignore[no-redef]
        model_config = ConfigDict(extra="forbid")
        status: Literal["open", "completed", "any"] = "open"
        reference: str | None = Field(default=None, pattern=REFERENCE_PATTERN)


class ParcelArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reference: str | None = Field(default=None, pattern=REFERENCE_PATTERN)


class ProductArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reference: str | None = Field(default=None, pattern=REFERENCE_PATTERN)  # an item code
    name: str | None = Field(default=None, max_length=60, description="part of the product name the customer asked about")


# Store statuses are free text written by the store, so "open" / "completed" use these lowercase groups.
_DONE = ("completed", "delivered", "cancelled", "canceled", "refunded", "returned", "closed")


def skills() -> list[DataSkill]:
    return [
        DataSkill(
            name="shop_orders",
            title="Shop orders and delivery",
            description="The contact's own orders at this shop: order number, status, total, items and tracking.",
            doctype="Commerce Order Snapshot",
            owner="prospect_phone",
            owner_field="phone_tail",
            company_field="company",
            fields=(
                FieldSpec("number", "Order"),
                FieldSpec("status", "Status", "status"),
                FieldSpec("total", "Total", "money"),
                FieldSpec("currency", "Currency"),
                FieldSpec("items_text", "Items"),
                FieldSpec("tracking_number", "Tracking number"),
                FieldSpec("courier_name", "Courier"),
                FieldSpec("updated_at_store", "Last update"),
            ),
            args_model=OrderArgs,
            sensitive=True,
            enum_filters=(
                ("status", "open", (("status", "not in", _DONE),)),
                ("status", "completed", (("status", "in", _DONE),)),
            ),
            arg_filters=(("reference", "number"),),
            order_by="modified desc",
            max_rows=5,
        ),
        DataSkill(
            name="shop_parcel",
            title="Parcel tracking",
            description="Where the contact's own parcel is: courier, reference, status and the latest courier event.",
            doctype="Commerce Parcel",
            owner="prospect_phone",
            owner_field="phone_tail",
            company_field="company",
            fields=(
                FieldSpec("courier", "Courier"),
                FieldSpec("reference", "Reference"),
                FieldSpec("status", "Status", "status"),
                FieldSpec("raw_status", "Courier status"),
                FieldSpec("last_event_text", "Latest event"),
                FieldSpec("last_event_at", "Latest event time"),
            ),
            args_model=ParcelArgs,
            arg_filters=(("reference", "reference"),),
            order_by="modified desc",
            max_rows=5,
        ),
        DataSkill(
            name="shop_products",
            title="Shop products",
            description="Products this shop sells: name and item code. Use the name argument to find one product.",
            doctype="Item",
            owner="company",
            owner_field="rd_company",
            company_field="rd_company",
            fields=(FieldSpec("item_name", "Product"), FieldSpec("item_code", "Item code")),
            args_model=ProductArgs,
            forced=(("disabled", "=", 0), ("rai_ai_sellable", "=", 1)),
            arg_filters=(("reference", "item_code"),),
            like_args=(("name", "item_name"),),
            order_by="item_name asc",
            max_rows=5,
        ),
    ]
