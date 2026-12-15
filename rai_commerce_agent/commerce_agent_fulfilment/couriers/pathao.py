"""Pathao read-only adapter, limited and UNOFFICIAL.

Source: the third-party package github.com/enuenan/pathao-courier (see docs/store-and-courier-apis.md 4.3), used
with the owner's written waiver of rule 10 for Pathao only (2026-12-07). Pathao's own document was not readable.
Known from that source: the token call and the order-view call. NOT known: the status field name and every status
value, so nothing is mapped and the courier's own answer is kept as text. A webhook is not described anywhere.
"""

from __future__ import annotations

import json
import re

from rai_commerce_agent.commerce_agent_fulfilment.couriers.base import (
    CourierAdapter,
    CourierEvent,
    TrackResult,
)
from rai_commerce_agent.commerce_agent_shop.stores.http import Client, StoreError

BASE = "https://api-hermes.pathao.com"
SAFE = re.compile(r"^[A-Za-z0-9._-]{1,60}$")
STATUS_KEYS: tuple[str, ...] = ()  # fill in once the status field name is confirmed (open question 57)
SNIPPET = 300


class PathaoAdapter(CourierAdapter):
    name = "pathao"

    def __init__(
        self,
        client_id: str,
        client_secret: str,
        username: str,
        password: str,
        transport=None,
        post_transport=None,
    ):
        if not (client_id and client_secret and username and password):
            raise StoreError("Enter the client id, client secret, and your Pathao email and password.")
        self.c = Client(BASE, transport=transport, post_transport=post_transport)
        self._creds = (client_id, client_secret, username, password)
        self._token: str | None = None

    def _auth(self) -> dict:
        if not self._token:
            cid, secret, user, pwd = self._creds
            try:
                data, _h = self.c.post(
                    "/aladdin/api/v1/issue-token",
                    json={
                        "client_id": cid,
                        "client_secret": secret,
                        "username": user,
                        "password": pwd,
                        "grant_type": "password",
                    },
                )
            except StoreError as exc:
                if "Could not reach" in str(exc):
                    raise
                raise StoreError(
                    "Pathao refused the credentials. Check the client keys and your email and password."
                ) from exc
            self._token = (data or {}).get("access_token")
            if not self._token:
                raise StoreError("Pathao did not give a token.")
        return {"Authorization": f"Bearer {self._token}", "Content-Type": "application/json"}

    def normalise(self, raw_status):
        return None  # no status list is known

    def test_connection(self) -> None:
        self._auth()

    def track(self, reference: str, kind: str = "tracking") -> TrackResult:
        ref = (reference or "").strip()
        if not SAFE.match(ref):
            raise StoreError("That consignment id is not valid.")
        self.c.headers.update(self._auth())
        data, _h = self.c.get(f"/aladdin/api/v1/orders/{ref}")
        detail = ((data or {}).get("data") or {}).get("data") if isinstance(data, dict) else None
        raw = None
        if isinstance(detail, dict):
            for key in STATUS_KEYS:
                if detail.get(key):
                    raw = str(detail[key])
                    break
        text = raw or (json.dumps(detail, ensure_ascii=False)[:SNIPPET] if detail else None)
        return TrackResult(
            raw, self.normalise(raw), [CourierEvent(ref, raw, None, text, None)] if text else []
        )

    def parse_webhook(self, headers, body) -> list[CourierEvent]:
        return []
