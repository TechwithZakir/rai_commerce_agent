# Manual tests: Commerce screens in the Sales Agent

Since 2026-12-14 Commerce Agent is an extension of the Reckon Sales Agent (see `merge-with-sales-agent.md`). It has no frontend of its own and no inbox. The Vue app (`/ai`), the own inbox, the WhatsApp/Meta connect, the AI model box and the approvals screens are retired, so there are no tests for them here.

Run these on `erpdev.reckon.tech` after every change to a screen or a skill. Use two browsers (or one normal and one private window) with two users from two different companies (shop A and shop B). Check each page at desktop width, 768 px and 375 px, in the light and the dark theme.

Needs: `reckon_sales_agent` installed (with `crm`) and `rai_commerce_agent` migrated after it. Users hold the Sales Agent roles (`Reckon Sales Agent Admin`, `Manager`, `User`). "Admin" below means `Reckon Sales Agent Admin`; "staff" means a user without it.

## 1. Side menu
1. The Sales Agent side menu shows a **Commerce Agent** group with Orders and parcels, Products and stock and Commerce settings (hook `sales_agent_sidebar_sections`).
2. Commerce settings opens only for the platform team. Shop users do not see a usable link.
3. Each link opens its page: `/desk/commerce-orders` and `/desk/commerce-products`. The old `commerce-ai-*` routes and `/ai` no longer exist.
4. There is no company dropdown anywhere. The pages follow the theme without a reload.

## 2. Stores and couriers (Sales Agent Integrations page, `/desk/sales-agent/sales-channels`, category "Online shop")
1. Next to the Sales Agent's own tiles, the Commerce tiles appear: WooCommerce, BigCommerce, Shopify, Your products, RedX, Steadfast, Pathao.
2. This app adds no WhatsApp, Messenger, Instagram or AI model tile and no model box. Those come from the Sales Agent.
3. Each tile opens its panel. "Copy a message for your IT person" copies text. As staff there is no key form.
4. As admin: connect a store with read-only keys (test and save), Test connection, Sync now, Disconnect. Keys are never shown again.
5. RedX: "Make callback address" shows the address once and has a Copy button. Making a new one replaces the old one.
6. Shop B's connections never show for shop A.

## 3. Products and stock (`/desk/commerce-products`)
1. Lists the shop's sellable products with price and In stock / Out of stock. Search by name or code. The pager moves 20 at a time. The last sync time shows under the title.
2. As admin: Import CSV with a sample file shows a dry-run summary (to create, to update, rejected and the first problems). Confirming imports and refreshes the list. As staff the button is absent.
3. Shop B's products never appear for shop A.

## 4. Orders and parcels (`/desk/commerce-orders`)
1. With a store connected and synced: Orders lists the shop's orders. Search by number, customer name and tracking number. The status filter narrows the list. The pager moves 20 at a time.
2. Open a row: items, masked phone (`***123`, never the full number), parcels with the courier's own status text, last check time.
3. As admin: **Refresh now** on a parcel updates it or shows the courier's plain error. As staff the button is absent.
4. The Parcels tab lists followed parcels, with the order number when linked.
5. With no store: the empty state links to the Integrations page.
6. Shop B's orders never appear for shop A.

## 5. Assistant data skills (Sales Agent inbox, `/desk/sales-agent/conversation-inboxes`)
Every customer conversation is handled in this one inbox. Commerce has no inbox of its own.

1. In the Sales Agent's assistant settings for shop A's Company, switch on the data skills `shop_orders`, `shop_parcel` and `shop_products`. Check that shop B's Company has them off until switched on there.
2. A verified contact (phone matches an order snapshot of shop A) asks "where is my order?". The assistant answers from `shop_orders` or `shop_parcel`. The answer is a **draft for approval** (order answers are `sensitive` data skills); nothing goes out until a person approves it in the inbox.
3. The draft shows no full phone number, no customer name, no store connection and no cost.
4. A contact whose phone matches no order gets no order data. An unverified contact never gets another customer's order.
5. A price or stock question is answered from `shop_products` and matches the Products page. If retrieved text and the skill disagree, the skill wins.
6. A request that needs a write (new order, refund, discount, cancel) becomes a handover to the shop owner. This app creates or changes nothing in the shop.
7. Shop B's contact cannot see shop A's orders, parcels or products, in the draft or in the assistant's log.

## 6. RedX callback (needs a connected RedX parcel)
1. POST a sample event to the shop's callback address (with its `?token=`). A followed parcel updates; the status only moves forward.
2. A wrong or missing token is refused and changes nothing. A tracking number the shop does not follow changes nothing.
3. Sending the same event twice leaves the same result.
