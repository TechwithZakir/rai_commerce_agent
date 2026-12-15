from __future__ import annotations

from rai_commerce_agent.commerce_agent_fulfilment.couriers.base import CourierAdapter
from rai_commerce_agent.commerce_agent_shop.stores.http import StoreError

COURIERS = ("redx", "steadfast", "pathao")


def build(
    courier: str,
    api_key: str,
    secret_key: str = "",
    environment: str = "production",
    transport=None,
    email: str = "",
    password: str = "",
) -> CourierAdapter:
    if courier == "redx":
        from rai_commerce_agent.commerce_agent_fulfilment.couriers.redx import RedXAdapter

        return RedXAdapter(api_key, environment, transport=transport)
    if courier == "steadfast":
        from rai_commerce_agent.commerce_agent_fulfilment.couriers.steadfast import SteadfastAdapter

        return SteadfastAdapter(api_key, secret_key, transport=transport)
    if courier == "pathao":
        from rai_commerce_agent.commerce_agent_fulfilment.couriers.pathao import PathaoAdapter

        return PathaoAdapter(api_key, secret_key, email, password, transport=transport)
    raise StoreError("This courier cannot be connected yet.")


def courier_from_text(text: str | None) -> str | None:
    """Which supported courier a store's carrier text names, or None. Plain substring match, no guessing."""
    t = (text or "").lower()
    if "redx" in t or "red x" in t:
        return "redx"
    if "steadfast" in t or "packzy" in t:
        return "steadfast"
    if "pathao" in t:
        return "pathao"
    return None
