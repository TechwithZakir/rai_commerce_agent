"""The "Commerce Agent" group the Sales Agent merges into its side menu (hook ``sales_agent_sidebar_sections``).

Items follow the shape of the Sales Agent's own workspace sidebar. Pages are for shop staff; the settings link
is for the platform team and is hidden from everyone else by the DocType's own permissions.
"""

from __future__ import annotations

from rai_commerce_agent.constants import SETTINGS


def _link(label: str, link_to: str, link_type: str, icon: str) -> dict:
    return {
        "type": "Link",
        "label": label,
        "link_to": link_to,
        "link_type": link_type,
        "icon": icon,
        "child": 0,
        "indent": 0,
        "collapsible": 1,
        "show_arrow": 0,
    }


def sales_agent_section() -> dict:
    return {
        "label": "Commerce Agent",
        "items": [
            _link("Orders and parcels", "commerce-orders", "Page", "truck"),
            _link("Products and stock", "commerce-products", "Page", "package"),
            _link("Commerce settings", SETTINGS, "DocType", "settings"),
        ],
    }
