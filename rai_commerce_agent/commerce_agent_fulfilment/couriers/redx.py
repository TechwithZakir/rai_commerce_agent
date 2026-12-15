"""RedX read-only adapter. Facts: RedX's own developer page https://redx.com.bd/developer-api/ (read 2026-12-06).

Mapping notes (see docs/store-and-courier-apis.md 4.1): only statuses whose meaning the page states are mapped.
``agent-hold``, ``agent-area-change`` and ``paid`` are left unmapped on purpose.
"""

from __future__ import annotations

import json

from rai_commerce_agent.commerce_agent_fulfilment.couriers.base import (
    CourierAdapter,
    CourierEvent,
    TrackResult,
)
from rai_commerce_agent.commerce_agent_shop.stores.http import Client, StoreError

BASES = {
    "sandbox": "https://sandbox.redx.com.bd/v1.0.0-beta",
    "production": "https://openapi.redx.com.bd/v1.0.0-beta",
}
STATUS_MAP = {
    "pickup-pending": "booked",  # seen in the page's sample only
    "ready-for-delivery": "picked_up",  # "Parcel received from merchants"
    "delivery-in-progress": "out_for_delivery",  # "dispatched to rider"
    "delivered": "delivered",
    "returned": "returned",
}


class RedXAdapter(CourierAdapter):
    name = "redx"

    def __init__(self, token: str, environment: str = "production", transport=None):
        if environment not in BASES:
            raise StoreError("Choose sandbox or production.")
        if not token:
            raise StoreError("Enter the RedX token.")
        self.c = Client(
            BASES[environment], headers={"API-ACCESS-TOKEN": f"Bearer {token}"}, transport=transport
        )

    def normalise(self, raw_status):
        return STATUS_MAP.get((raw_status or "").strip().lower())

    def test_connection(self) -> None:
        self.c.get("/pickup/stores")

    def track(self, reference: str, kind: str = "tracking") -> TrackResult:
        ref = (reference or "").strip()
        if not ref or "/" in ref or "?" in ref:
            raise StoreError("That tracking number is not valid.")
        info, _h = self.c.get(f"/parcel/info/{ref}")
        raw = ((info or {}).get("parcel") or {}).get("status")
        trail, _h = self.c.get(f"/parcel/track/{ref}")
        events = [
            CourierEvent(ref, None, None, text=e.get("message_en"), at=e.get("time"))
            for e in ((trail or {}).get("tracking") or [])
            if isinstance(e, dict)
        ]
        return TrackResult(raw, self.normalise(raw), events)

    def parse_webhook(self, headers, body) -> list[CourierEvent]:
        return parse_payload(json.loads(body) if isinstance(body, (str, bytes)) else body)


def parse_payload(data) -> list[CourierEvent]:
    """The documented RedX callback body to events. Pure."""
    if not isinstance(data, dict) or not data.get("tracking_number"):
        return []
    raw = data.get("status")
    return [
        CourierEvent(
            str(data["tracking_number"]),
            raw,
            STATUS_MAP.get((raw or "").strip().lower()),
            data.get("message_en"),
            data.get("timestamp"),
        )
    ]
