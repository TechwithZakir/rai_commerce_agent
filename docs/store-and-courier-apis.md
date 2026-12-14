# Store and courier APIs (Phase A research, read-only scope)

Status: **for owner approval. No adapter code is written.** Read from official pages on 2026-12-06 by research helpers (the pages are listed per section). Tags: **V** = quoted from the page, **S** = summary (a model-made summary of a long page; re-check before relying on it), **NOT FOUND** = the pages read do not say. Nothing here comes from memory. We only read data (rule 12): no order, parcel, booking or payment is created or changed.

Short result:
- **Shopify, WooCommerce, BigCommerce:** documented well enough to build read-only product, stock and order pulls. Open questions below (Shopify key creation changed; WooCommerce tracking; BigCommerce webhook signature).
- **RedX and Steadfast: official documentation read (section 4).** Both lack a full status list; Steadfast has no webhook. **Pathao: nothing official read; no adapter until you send its merchant API document.**
- The model test button and the AI providers are retired in this app (merge, 2026-12-14); AI belongs to the Sales Agent.
- Rule numbers below ("rule 12", "rule 10") are from the standalone `CLAUDE.md`; today the read-only scope is rule 11 and the no-guessing rule is rule 9.

## 1. Shopify (shopify.dev)

Pages: `/docs/api/admin-graphql`, `/docs/api/admin-rest`, `/docs/api/usage/versioning`, `.../access-scopes`, `.../pagination-graphql`, `/docs/apps/build/apis/graphql-admin/rate-limits`, `/docs/api/admin-rest/usage/rate-limits`, `/docs/api/admin-rest/usage/pagination`, `/docs/apps/build/webhooks/verify-deliveries`, `/docs/api/webhooks`, objects `Order`, `FulfillmentTrackingInfo`, `InventoryLevel`, query `products`, `/docs/apps/build/authentication-authorization/legacy/admin-custom-apps`.

| Item | Fact |
|------|------|
| API to use | V: "The REST Admin API is a legacy API as of October 1, 2024. Starting April 1, 2025, all new public apps must be built exclusively with the GraphQL Admin API." **We build on GraphQL.** |
| Versions | V: "Shopify releases a new API version every three months at 5pm UTC on the first day of the quarter." Latest stable on the page: `2026-10`; each stable version is supported "for a minimum of 12 months". The version is a setting we keep in config, not hardcoded. |
| Endpoint | V: `https://{store_name}.myshopify.com/admin/api/2026-10/graphql.json` |
| Auth header | V: "Every GraphQL Admin API request carries an access token in the X-Shopify-Access-Token header." |
| Read scopes | `read_products` (Product, ProductVariant), `read_inventory` (InventoryItem, InventoryLevel), `read_locations`, `read_orders` (Order, Fulfillment). V: orders cover "created within the last 60 days"; older orders need `read_all_orders`. |
| Products | V: query `products` returns products "with their prices and inventory"; SKU filter on the variant `sku`. Variant sub-fields (price, sku) **not read**: NOT FOUND here, to read before coding. |
| Inventory | V: InventoryLevel is "The quantities of an inventory item at a specific location." (needs `read_inventory`). |
| Orders | V fields: `lineItems`, `fulfillments` ("A list of shipments for the order."), `displayFinancialStatus`, `displayFulfillmentStatus` (descriptions NOT FOUND), `phone` (S). V: tracking is `Fulfillment.trackingInfo` with `company`, `number`, `url`. |
| Pagination | V: cursor based (`first`/`after`, `pageInfo`); "up to a maximum of 250 resources"; arrays limited to 25,000 objects. |
| Rate limit | GraphQL leaky bucket by query cost; response `extensions.cost.throttleStatus` (`maximumAvailable`, `currentlyAvailable`, `restoreRate`). V: "A single query may not exceed a cost of 1,000 points". |
| Errors | `{"errors":[{message, extensions:{code}}]}`; many errors arrive as HTTP 200. Codes `THROTTLED`, `ACCESS_DENIED`, `MAX_COST_EXCEEDED`, `SHOP_INACTIVE`. |
| Webhooks | V: header `X-Shopify-Hmac-Sha256`; "base64-encoded HMAC signature ... generated using your app's client secret and the raw request body." Retries 8 times over 4 hours; 5 s timeout. Topics: `orders/create` V; `orders/updated`, `fulfillments/*` **NOT confirmed** (read the topics page first). |

**Open question (important):** V: "You can no longer create new admin-created custom apps." The current route is the Dev Dashboard or Shopify CLI. The page I read does **not** say how a small shop owner gets a read-only token for our app (client credentials? app install flow?). Paste-a-key may not be possible for new Shopify shops; an app install (OAuth) may be needed. Needs the owner's decision and more reading.

## 2. WooCommerce (developer.woocommerce.com)

Pages: `/docs/apis/rest-api/`, `.../authentication/`, `.../v3/`, `.../v3/orders/`, `.../v3/products/`, `.../v3/product-variations/`, `.../v3/webhooks/`, `.../v3/order-fulfillments/`.

| Item | Fact |
|------|------|
| Version and base | V: "Use `/wp-json/wc/v3/` endpoints for all new integrations." Base `https://<store>/wp-json/wc/v3/<resource>`. V: pretty permalinks required ("default permalinks will not work"). |
| Keys | V: created in WooCommerce > Settings > Advanced > REST API keys; access level "Read access, Write access or Read/Write access". V: "Copy the consumer secret before leaving the page; it will be hidden afterward." **Paste-a-key works here.** |
| Auth | V: HTTP Basic with consumer key as username and secret as password over HTTPS. Query-string keys are accepted as a fallback but "not recommended because URLs end up in logs". We use Basic only. |
| Products | V fields: `id`, `sku`, `name`, `price` (read-only), `regular_price`, `manage_stock`, `stock_quantity`, `stock_status` (`instock`, `outofstock`, `onbackorder`), `variations` (ids). Variations: `GET /products/<product_id>/variations`. Filter `modified_after` (S). |
| Orders | `GET /orders`; V statuses: `pending`, `processing`, `on-hold`, `completed`, `cancelled`, `refunded`, `failed`, `trash`. V fields: `id`, `number`, `status`, `total`, `currency`, `date_modified`; billing `phone` and `line_items` are S only. `modified_after` is S. |
| Tracking | V: tracking lives in fulfillment `meta_data` keys `_tracking_number`, `_shipment_provider`, `_tracking_url` via `GET /orders/<id>/fulfillments`, **only when the Order Fulfillments feature is enabled**. Whether a plugin (Shipment Tracking) is the usual source: NOT FOUND. |
| Pagination | V: 10 per page by default; `per_page`, `page`; headers `X-WP-Total`, `X-WP-TotalPages`. Maximum `per_page`: **NOT FOUND**. |
| Errors | V: body has `code`, `message`, `data`; 400, 401, 404, 500 listed; 403 NOT in the table. |
| Rate limit | NOT FOUND. |
| Webhooks | V: topics `order.created`, `order.updated`; header `X-WC-Webhook-Signature`, "a base64 encoded HMAC-SHA256 hash of the payload". The secret's default is described inconsistently (NOT clear); a shop must set one. |

## 3. BigCommerce (docs.bigcommerce.com)

Pages: api-accounts, rate-limits, REST overview, webhooks overview and https, get-products, get-product-variants, inventory location items, get-orders, order statuses, order shipments (all under `docs.bigcommerce.com/developer/...`).

| Item | Fact |
|------|------|
| Base and auth | V: `https://api.bigcommerce.com/stores/{store_hash}/v3/...` and `/v2/...`; header `X-Auth-Token` (V: `X-Auth-Client` "No longer required"). V: store owners create credentials in "Settings > Store-level API accounts"; tokens "do not expire based on time". **Paste-a-key works here.** |
| Read scopes | V: `store_v2_products_read_only`, `store_inventory_read_only`, `store_v2_orders_read_only` (orders, statuses and shipments). |
| Products | V: `GET /v3/catalog/products` (`include=variants`, fields `sku`, `price`, `inventory_level` for the default location only); variants `GET /v3/catalog/products/{id}/variants`. |
| Inventory | V: `GET /v3/inventory/locations/{location_id}/items` (`available_to_sell`, `total_inventory_onhand`, `identity.sku`); payload limit 1000 items. |
| Orders | V: `GET /v2/orders` with `min_date_modified`, `status_id`, `page`, `limit` (default 50; no max stated); status table 0 Incomplete ... 14 Partially Refunded (V list); billing `phone`. Order products: `/orders/{id}/products` (endpoint page not read). |
| Shipments | V: `GET /v2/orders/{id}/shipments`: `tracking_number`, `shipping_provider`, `tracking_carrier`, `generated_tracking_link`. |
| Pagination | v3: `page`, `limit` (max 250 for products), `meta.pagination`. v2 orders: `page`, `limit`; metadata/headers NOT FOUND. |
| Rate limit | V: quota refreshed every 30 seconds; headers `X-Rate-Limit-Requests-Left`, `X-Rate-Limit-Time-Reset-Ms`; 429 when exceeded. |
| Errors | V status meanings for 401, 403, 404, 422, 429; error bodies for 401 and 403 NOT FOUND. |
| Webhooks | V: scopes `store/order/updated`, `store/order/statusUpdated`; payload carries only ids, fetch the order. Signature: Standard Webhooks library (S); **header names NOT FOUND**. Until found, **BigCommerce uses polling only.** |

## 4. Couriers: Steadfast, Pathao, RedX

Rule (SDD section 9): adapters use only the courier's own merchant API document; community libraries are not a source for field names. So Pathao's and Steadfast's third-party GitHub packages you sent are **not used as facts**.

### 4.1 RedX (read 2026-12-06 from RedX's own page https://redx.com.bd/developer-api/)
| Item | Fact (V = from the page) |
|------|------|
| Base URLs | V: sandbox `sandbox.redx.com.bd/v1.0.0-beta`; production `openapi.redx.com.bd/v1.0.0-beta`. Tokens are issued by a "Request token" button for each environment (we did not click it). |
| Auth | V: header `API-ACCESS-TOKEN: Bearer {{jwt_token}}`. |
| Track | V: `GET /parcel/track/<:parcel_id>` returns `tracking`: list of `message_en`, `message_bn`, `time` (ISO 8601). No status code in these entries. |
| Parcel info | V: `GET /parcel/info/<:tracking_id>` returns `parcel` with `status` (sample `pickup-pending`), `tracking_id`, `merchant_invoice_id`, `charge`, `cash_collection_amount`, `created_at`, `delivery_type`. |
| Webhook | V: POST JSON to the merchant URL; credentials go in the **query string** (no signature header documented). Body: `tracking_number`, `timestamp`, `status`, `message_en`, `message_bn`, `invoice_number`, `delivery_type`. |
| Webhook statuses | V: `ready-for-delivery`, `delivery-in-progress`, `delivered`, `agent-hold`, `agent-returning`, `returned`, `agent-area-change`, `paid`. Info status `pickup-pending` seen in a sample only. The page does not say it is the full list of `parcel.status` values. |
| Not read-only | create parcel, update/cancel, pickup store, charge calculator exist: **we do not use them** (rule 12). |
| NOT FOUND | rate limits, error body shape, `parcel.status` full list, webhook retry rules. Webhook has no signature: we would verify a secret token in the URL only. |

### 4.2 Steadfast (official Postman doc read 2026-12-06, https://documenter.getpostman.com/view/26211192/2sAYJ1mhpk, collection "SteadFast API Documentation")
| Item | Fact |
|------|------|
| Base | V (request URLs in the doc): `https://portal.packzy.com/api/v1/...` |
| Auth | V: headers `api-key` and `secret-key`. |
| Status | V: `GET /status_by_cid/{consignment_id}` returns `{"status":200,"delivery_status":"partial_delivered"}` (one sample). Create-order sample shows `status: "in_review"`; return-request samples show `pending`. **No status list in the doc.** |
| Tracking | V: `GET /trackings_by_invoice/{invoice}` returns `tracking`: list with `text`, `created_at`, `status` (a number), `tracking_type`. Meaning of the numbers: NOT FOUND. |
| Identifiers | V: create-order response has `consignment_id`, `tracking_code`, `invoice`, `cod_amount`, `status`. |
| Other endpoints in the doc (not used) | create order, bulk order, return requests, pickup request, payments, balance, police stations, fraud check. |
| NOT FOUND | status list and meanings, webhook (none described), rate limits, error shapes, sandbox. The page text is rendered by a script; I read the collection data behind it. |

### 4.3 Pathao: NOT FOUND from official source
The only link you sent is a third-party package. The official merchant developer page needs a login. **Needed from you:** Pathao's merchant API document (PDF or pages you can open), base URLs, the token flow, the tracking call, the status list and the webhook rule. No Pathao adapter until then.

**Read 2026-12-07 (third-party, NOT official):** the Medium article on the `kejubayer/pathao-api-integration` Laravel package. It names only: base URL `https://api-hermes.pathao.com`; token issued from client id, client secret, merchant username and password (the exact endpoint and body are not shown); a webhook payload sample with `consignment_id`, `merchant_order_id`, `event` (`order.created` shown), `delivery_fee`, `store_id`, `updated_at`, `timestamp`. It does **not** give the tracking endpoint path, the response fields, the status values, or the webhook signature rule, so an adapter cannot be written from it. It also needs the merchant's account password, which we would not store. The official merchant page (`merchant.pathao.com/courier/developer-api`) shows no text without a login.

**Read 2026-12-07 (third-party, NOT official): GitHub `enuenan/pathao-courier`** (MIT, last commit 2026-01-21; its README points to `merchant.pathao.com/courier/developer-api` for credentials). From its source: base `https://api-hermes.pathao.com/` (no sandbox); token `POST aladdin/api/v1/issue-token` JSON `client_id`, `client_secret`, `username`, `password`, `grant_type=password`, response `access_token`, `refresh_token`, `expires_in`; refresh on the same path with `grant_type=refresh_token`; later calls use `Authorization: Bearer <token>`; order view `GET aladdin/api/v1/orders/{consignment_id}` returning `data.data` (field names not in the code). **Still not found:** the order's status field name and every status value, and any webhook (the package has none). Client id and secret come from the merchant's Pathao developer page; the merchant's account email and password are also required.

### 4.4 What I can build now
Courier layer (built; base, `Commerce Courier Connection`, `Commerce Parcel`, normaliser, agent tools) with **RedX** and **Steadfast** adapters. Status words that the docs do not list stay unmapped and are shown as the courier's own text with `in_transit` never guessed: unknown words are kept raw and listed in open questions.

## 5. Parcel status vocabulary (rule 9, fixed)
booked, picked_up, in_transit, out_for_delivery, delivered, failed_attempt, returned, cancelled. Mapping each courier's own words to these needs that courier's status list (section 4).
