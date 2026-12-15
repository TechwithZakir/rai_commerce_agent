"""Steadfast read-only adapter. Facts: the official Postman collection "SteadFast API Documentation" (read 2026-12-06).

The doc gives no status list, so no status word is mapped: every word is kept as the courier wrote it
(``status`` stays None until the owner supplies the list; open question 54). ``kind`` is ``cid`` (consignment id,
``/status_by_cid``) or ``invoice`` (``/trackings_by_invoice``).
"""

from __future__ import annotations

import re

from rai_commerce_agent.commerce_agent_fulfilment.couriers.base import (
    CourierAdapter,
    CourierEvent,
    TrackResult,
)
from rai_commerce_agent.commerce_agent_shop.stores.http import Client, StoreError

BASE = "https://portal.packzy.com/api/v1"
SAFE = re.compile(r"^[A-Za-z0-9._-]{1,60}$")
STATUS_MAP: dict[str, str] = {}


class SteadfastAdapter(CourierAdapter):
    name = "steadfast"

    def __init__(self, api_key: str, secret_key: str, transport=None):
        if not api_key or not secret_key:
            raise StoreError("Enter the Steadfast API key and secret key.")
        self.c = Client(BASE, headers={"api-key": api_key, "secret-key": secret_key}, transport=transport)

    def normalise(self, raw_status):
        return STATUS_MAP.get((raw_status or "").strip().lower())

    def test_connection(self) -> None:
        self.c.get("/get_balance")

    def track(self, reference: str, kind: str = "cid") -> TrackResult:
        ref = (reference or "").strip()
        if not SAFE.match(ref):
            raise StoreError("That reference is not valid.")
        if kind == "invoice":
            data, _h = self.c.get(f"/trackings_by_invoice/{ref}")
            events = [
                CourierEvent(ref, None, None, text=e.get("text"), at=e.get("created_at"))
                for e in ((data or {}).get("tracking") or [])
                if isinstance(e, dict)
            ]
            return TrackResult(None, None, events)
        data, _h = self.c.get(f"/status_by_cid/{ref}")
        raw = (data or {}).get("delivery_status")
        return TrackResult(raw, self.normalise(raw))

    def parse_webhook(self, headers, body) -> list[CourierEvent]:
        return []  # the Steadfast doc describes no webhook
