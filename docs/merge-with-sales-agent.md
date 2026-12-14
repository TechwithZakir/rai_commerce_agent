# Merge with the Reckon Sales Agent (owner decision 2026-12-14)

Reckon AI - Commerce Agent (`rai_commerce_agent`) is an **extension of the Reckon Sales Agent** (`reckon_sales_agent`). It is a separate Frappe app that requires the Sales Agent (`required_apps` in `hooks.py`). Rules: `CLAUDE.md`. This page is the summary of the merge.

## What stays in Commerce
- Store connections (WooCommerce, BigCommerce, Shopify, sheet, ERPNext items) and the import of products, prices and stock.
- Order snapshots (last 30 days) and the sync log.
- Courier connections (RedX, Steadfast, Pathao), parcels, hourly tracking, and the RedX webhook.
- `Commerce Settings` (per Company: `selling_price_list`, `stock_buffer`) and the vendor-only `Commerce Platform Settings`.
- The screens for the above: Orders and parcels, Products and stock, and the store/courier tiles on the Integrations page.
- The three assistant data skills `shop_orders`, `shop_parcel`, `shop_products` (`assistant_skills.py`).
- DocTypes use the prefix `Commerce `. Every one has a mandatory `company` and the platform's row filter and record permission.

## What comes from the Sales Agent
- The one shared inbox (`/desk/sales-agent/conversation-inboxes`) and the channels (WhatsApp, Messenger, Instagram, web chat), including sending, opt-out, the 24-hour window and templates.
- The support assistant, its AI providers and usage meter, the Meta and AI keys (`Sales Agent Platform Settings`), approvals and policy (`agents/policy.py`, `agents/approvals.py`), and usage limits.
- Roles: `Reckon Sales Agent Admin`, `Reckon Sales Agent Manager`, `Reckon Sales Agent User`. This app creates no roles.

Commerce never calls a model, never sends a customer message and has no inbox, Meta connection, AI gateway or approvals of its own.

## The extension hooks
Set in this app's `hooks.py`, read by the Sales Agent:

| Hook | Value | What it gives |
|---|---|---|
| `sales_agent_sidebar_sections` | `rai_commerce_agent.sidebar.sales_agent_section` | The "Commerce Agent" group in the Sales Agent side menu (Orders and parcels, Products and stock, Commerce settings) |
| `sales_agent_data_skills` | `rai_commerce_agent.assistant_skills.skills` | The data skills `shop_orders`, `shop_parcel`, `shop_products` for the support assistant |
| `sales_agent_integration_data` | `rai_commerce_agent.integration_data.overview` | The store and courier state for the Integrations page |
| `page_js` | `{"sales-channels": "public/js/commerce_integrations.js"}` | Adds the store and courier tiles to the Integrations page (`/desk/sales-agent/sales-channels`, category "Online shop") |

Skills are read-only, closed in arguments, filtered by Company and by the verified contact's phone, and show no phone, name, key or cost. Order answers are `sensitive`, so they are always a draft for approval. The skills must be switched on per Company in the Sales Agent.

## Deploy order
1. Install and migrate `reckon_sales_agent` (needs `crm`) first.
2. Then install or migrate `rai_commerce_agent`.

Installing, migrating or any write on a shared site needs the owner's OK. `distribution.reckon.tech` is production: nothing is deployed there without an explicit request.

## Retired parts
The own inbox, WhatsApp/Meta connect, AI gateway, approvals, policy, usage ledger, Vue frontend (`/ai`) and the engine DocTypes are gone. `RAI Tenant Settings` became `Commerce Settings`; the fields `autonomy_mode`, `kill_switch`, persona, language, policies and the daily AI budget no longer exist here. Old docs that describe them are marked as history.

### Drop patch
`rai_commerce_agent/patches/drop_old_rai_doctypes.py` drops the retired `RAI *` DocTypes and their data. It was run on `erpdev.reckon.tech` on 2026-12-14. **It is deliberately not registered in `patches.txt`; never register it.** Run it by hand, only with the owner's OK, with `preview` first:

```powershell
bench --site <site> execute rai_commerce_agent.patches.drop_old_rai_doctypes.preview
bench --site <site> execute rai_commerce_agent.patches.drop_old_rai_doctypes.run
```

## Open questions
1. **Module grant:** how the platform grants the `commerce_agent` module next to `sales_agent` (a separate subscription feature, or bundled) is not in the platform contract. The module definition currently has no roles and uses the Sales Agent's admin role.
2. **Auto-send for order answers:** letting verified contacts get order answers without approval would be a Sales Agent policy change, not a Commerce change.
3. **Real-key tests pending:** stores and couriers have been tested only against faked responses; the first real keys (and a real Sales Agent assistant run with the skills) are still to be done.

Also see `open-questions.md`, item 60.
