from __future__ import annotations

from rai_commerce_agent.constants import MODULE_KEY, MODULE_LABEL, TENANT_DOCTYPES

DESK_PAGES = ["commerce-orders", "commerce-products"]


def get_module_definition() -> dict:
    """Registration with Reckon SaaS Platform (``reckon_saas_modules`` hook).

    Commerce is an extension of the Sales Agent: it uses the Sales Agent's roles and home, and only adds
    the pages and DocTypes below to what a tenant who holds this module may open.
    """
    return {
        "key": MODULE_KEY,
        "label": MODULE_LABEL,
        "description": "Shop data for the Sales Agent assistant: stores, products, orders, couriers and parcels.",
        "workspace": "app/sales-agent",
        "home_route": "/desk/sales-agent/sales-analytics",
        "admin_role": "Reckon Sales Agent Admin",
        # The pages are open to these two plain roles (page JSON). The platform made only the per-Company copies
        # ("Commerce Agent User - <Company>") while this list was empty, so a client could not open the pages.
        "roles": ["Commerce Agent Admin", "Commerce Agent User"],
        "seed_handler": "rai_commerce_agent.seed.run_commerce_seed",
        "subscription_features": [],
        "desk_pages": DESK_PAGES,
        "desk_doctypes": sorted(TENANT_DOCTYPES),
        "desk_reference_doctypes": [],
        "desk_reports": [],
        "tenant_doctypes": sorted(TENANT_DOCTYPES),
    }
