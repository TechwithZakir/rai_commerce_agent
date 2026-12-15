"""RedX status callbacks. RedX's page documents a POST with the credential in the query string and no signature, so the
only check is a long random token in the address, kept as a hash. The token belongs to one shop's RedX connection; it
decides which shop an event is for. Events only update parcels that shop already follows (or whose tracking number is on
one of its own synced orders). Nothing is ever created in RedX or the shop's store (rule 12)."""

from __future__ import annotations

import hashlib
import json
import secrets

import frappe

from rai_commerce_agent.commerce_agent_fulfilment import tracking
from rai_commerce_agent.commerce_agent_fulfilment.couriers.redx import parse_payload
from rai_commerce_agent.constants import COURIER_CONNECTION

MAX_BODY = 20_000


def _response(body: str, status: int):
    from werkzeug.wrappers import Response

    return Response(body, status=status, mimetype="text/plain")


RECEIVE_PATH = "/api/method/rai_commerce_agent.commerce_agent_fulfilment.redx_webhook.receive"


def hash_token(token: str) -> str:
    return hashlib.sha256((token or "").encode()).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def callback_url(token: str) -> str:
    return f"{frappe.utils.get_url(RECEIVE_PATH)}?token={token}"


@frappe.whitelist(allow_guest=True, methods=["POST"])
def receive(token: str | None = None):
    """RedX calls this. The shop is found from the token; an unknown token gets the same answer as any refusal."""
    token = (token or "").strip()
    row = (
        frappe.db.get_value(
            COURIER_CONNECTION,
            {"courier": "redx", "webhook_token_hash": hash_token(token)},
            ["company"],
            as_dict=True,
        )
        if len(token) >= 20
        else None
    )
    if not row:
        frappe.logger("rai_commerce_agent").warning("redx webhook refused: unknown token")
        return _response("forbidden", 403)
    raw = frappe.request.get_data()
    if len(raw) > MAX_BODY:
        return _response("too large", 413)
    try:
        events = parse_payload(json.loads(raw))
    except ValueError:
        return _response("bad payload", 400)
    for event in events:
        tracking.apply_event(row.company, "redx", event)
    frappe.db.commit()
    return _response("ok", 200)
