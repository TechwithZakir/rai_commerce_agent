# Pilot onboarding: connecting one shop (vendor steps)

For the Reckon vendor. Since 2026-12-14 Commerce Agent is an extension of the Reckon Sales Agent (`merge-with-sales-agent.md`). The customer-facing side (WhatsApp, Messenger, Instagram, web chat, the AI model, the inbox, approvals) is set up in the **Sales Agent**, not here. This page covers only the shop's data: store, products, orders, couriers.

Do these on `erpdev.reckon.tech` first with a test shop. `distribution.reckon.tech` (app.reckon.tech) is production: use it only for the real release and only on an explicit request. Facts below come from this repo; steps that have not been run with real keys say so.

## Before you start
- `reckon_sales_agent` (with `crm`) is installed and migrated on the site, then `rai_commerce_agent` (`bench --site <site> list-apps` shows both).
- A queue worker is running: `docs/runbooks/queue-worker.md`.
- The shop's channels (WhatsApp and others), AI keys and the assistant are configured in the Sales Agent (its `Sales Agent Platform Settings` and Integrations page). That is outside this document.
- `Commerce Platform Settings` (vendor only) holds the vendor-level settings for this app, for example the Shopify API version (Shopify connections are refused until it is filled in).

## Steps per shop
1. **Company, subscription and tenant:** the shop is created through the platform's normal tenant onboarding, so it has an ERPNext Company, an active SaaS Subscription and a complete Tenant Provisioning Job. The app refuses calls otherwise. Creating a tenant by hand in the desk is not supported. How the platform grants module `commerce_agent` next to `sales_agent` is open (`merge-with-sales-agent.md`).
2. **Users and roles:** use the Sales Agent roles: the owner is `Reckon Sales Agent Admin`, staff are `Reckon Sales Agent User` (or `Manager`). Admins connect stores and couriers and run imports; staff can read.
3. **Store:** the shop admin opens the Integrations page (`/desk/sales-agent/sales-channels`, category "Online shop") and connects WooCommerce, BigCommerce, Shopify or "Your products" with **read-only** keys, then Test connection and Sync now. Key routes per store are in `store-and-courier-apis.md` (Shopify may need the shop's own Dev Dashboard app or a legacy token; not verified with a real shop).
4. **Products:** from "Your products" or the Products and stock page, import a CSV (admin only). Columns `item_code`, `item_name`, `price` are required; `aliases` (separate with `|` or `;`), `item_group`, `uom`, `description` are optional. The import shows a dry-run first. Stock is never imported: it is read from ERPNext stock records, so a shop that keeps no stock entries shows no stock.
5. **Selling price list and stock buffer:** set `selling_price_list` (and `stock_buffer`) in the shop's `Commerce Settings`. Prices the assistant quotes come from this list.
6. **Couriers:** connect RedX, Steadfast or Pathao on the Integrations page. For RedX, press "Make callback address", copy it once into RedX's webhook setting (it carries the shop's token; making a new one replaces the old). Steadfast has no webhook and Pathao has none built: parcels are polled hourly. Parcels are followed by entering their reference; orders are not auto-linked to Steadfast or Pathao.
7. **Assistant skills:** in the Sales Agent, switch on the data skills `shop_orders`, `shop_parcel` and `shop_products` for the shop's Company. Order answers are always drafts for approval in the Sales Agent inbox (`/desk/sales-agent/conversation-inboxes`).
8. **First test:** check `docs/manual-tests.md` (screens, then the assistant section). Ask a question about a price and about an order from a phone number that matches a synced order; approve the draft in the inbox.

## Hand over to the owner
- Show the Integrations tiles, Products and stock, Orders and parcels, and the Sales Agent inbox where the drafts are approved.
- Explain that this app only reads: the AI never creates orders, refunds or payments. Those become handovers to the owner.

## Limits worth telling the owner
- Orders are kept for the last 30 days; older ones are not stored. Order snapshots hold the customer's phone number (per company only); the retention rule for these numbers is not decided.
- Courier status words the courier's document does not list are shown as the courier's own text, not mapped.
- Sending, opt-out, the 24-hour window and templates are the Sales Agent's rules, not this app's.
- Real-key tests for stores and couriers are still pending.
