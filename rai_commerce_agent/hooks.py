from rai_commerce_agent.constants import TENANT_DOCTYPES, TENANT_PERMISSION, TENANT_QUERY

app_name = "rai_commerce_agent"
app_title = "Reckon AI - Commerce Agent"
app_publisher = "Reckon Technologies"
app_description = "Shop data for the Reckon Sales Agent: stores, products, orders, couriers and parcels"
app_email = ""
app_license = "Proprietary"

app_logo_url = "/assets/rai_commerce_agent/images/commerce-ai.svg"

app_include_css = ["/assets/rai_commerce_agent/css/rai_desk.css?v=20261214c"]
app_include_js = ["/assets/rai_commerce_agent/js/rai_desk.js?v=20261214c"]

# This app ships code and DocTypes only. Its screens live in the Sales Agent sidebar, in the "Commerce Agent" group.
code_only_modules = {
    module: ["Reckon Sales Agent"]
    for module in ("Commerce Agent Tenancy", "Commerce Agent Shop", "Commerce Agent Fulfilment", "eCommerce Agent")
}

# Commerce is an extension of the Reckon Sales Agent: its inbox, channels, AI providers, approvals and roles.
# The platform owns tenant sign-up, plans and subscription; we never create tenants.
required_apps = ["frappe", "erpnext", "reckon_saas_platform", "crm", "reckon_sales_agent"]

after_install = "rai_commerce_agent.install.after_install"
after_migrate = "rai_commerce_agent.install.after_migrate"

# Registers this app as a SaaS module on Reckon SaaS Platform.
reckon_saas_modules = ["rai_commerce_agent.saas_module.get_module_definition"]

# Plug-ins for the Sales Agent (see its hooks sales_agent_sidebar_sections and sales_agent_data_skills).
sales_agent_sidebar_sections = ["rai_commerce_agent.sidebar.sales_agent_section"]
sales_agent_data_skills = ["rai_commerce_agent.assistant_skills.skills"]
sales_agent_integration_data = ["rai_commerce_agent.integration_data.overview"]

# Store and courier tiles join the Sales Agent Integrations page (/desk/sales-agent/sales-channels).
page_js = {"sales-channels": "public/js/commerce_integrations.js"}

# Isolation: every tenant DocType gets the platform's row filter and record permission.
permission_query_conditions = {doctype: TENANT_QUERY for doctype in TENANT_DOCTYPES}
has_permission = {doctype: TENANT_PERMISSION for doctype in TENANT_DOCTYPES}

_VALIDATE = "rai_commerce_agent.commerce_agent_tenancy.scope.validate_company_document"
doc_events = {doctype: {"validate": _VALIDATE} for doctype in TENANT_DOCTYPES}

scheduler_events = {
    "hourly": [
        "rai_commerce_agent.commerce_agent_shop.order_sync.sync_all",
        "rai_commerce_agent.commerce_agent_fulfilment.tracking.poll_open_parcels",
    ],
    "daily": ["rai_commerce_agent.commerce_agent_shop.sync_log.purge_old"],
}
