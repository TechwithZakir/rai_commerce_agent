# Reckon AI - Commerce Agent (Frappe app: rai_commerce_agent)

Product name: "Reckon AI - Commerce Agent". Since owner decision 2026-12-14 it is an **extension of the Reckon Sales Agent** (app `reckon_sales_agent`, repo `../reckon_sales_agent`). It is a separate Frappe app that **requires** the Sales Agent and keeps only the shop's data: store connections (WooCommerce, BigCommerce, Shopify, sheet), product/price/stock import, order snapshots, courier connections (RedX, Steadfast, Pathao), parcels, the RedX webhook, and the screens for them. Everything else comes from the Sales Agent: the shared inbox and channels (WhatsApp, Messenger, Instagram, web chat), the support assistant, Meta and AI keys (`Sales Agent Platform Settings`), roles, approvals, policy and usage limits. Commerce screens appear in the Sales Agent side menu under a "Commerce Agent" group. Design history: docs/reckon-ai-sdd.md is the old standalone design; the plan for the merge is in docs/open-questions.md and the Sales Agent's `docs/conversation-agent/`.

## Hard rules
1. Tenant = ERPNext Company. Every Commerce DocType has a mandatory `company` field. Isolation uses permission_query_conditions and has_permission hooks and the tenant helpers. No query without a company filter. Every feature ships with a two-tenant leak test.
2. DocType prefix `Commerce `. Custom fields on ERPNext doctypes use the prefix `rai_`. Never use the `RSA ` prefix (reckon_sales_agent) or the retired `RAI ` prefix for new DocTypes.
3. This app never calls a model or an embedding API. AI runs only in the Sales Agent's providers (its adapters and usage meter).
4. This app never sends a customer message. Sending, opt-out, the 24-hour window and templates belong to the Sales Agent's conversation module. Commerce has no inbox of its own: every customer conversation is handled in the single Sales Agent inbox, `/desk/sales-agent/conversation-inboxes` (owner decision 2026-12-14).
5. Approval is the Sales Agent's policy (`agents/policy.py`, `agents/approvals.py`). Order answers are `sensitive` data skills: a draft for approval by default. A Company may tick "Send answers without approval" (`auto_send`) on a skill's `Conv Data Skill` row (owner decision 2026-12-14); this app never decides it.
6. Live facts (price, stock, order, parcel) reach the assistant only through the data skills this app registers (`assistant_skills.py`, hook `sales_agent_data_skills`), read from the database, filtered by Company and by the verified contact's phone. Never from retrieved text. If retrieval and a skill disagree, the skill wins.
7. A skill is read-only, closed in arguments (`extra=forbid`), and exposes no phone, name, key or cost.
8. Store adapters and courier adapters follow `commerce/stores/base.py` and `fulfilment/couriers/base.py`. Parcel statuses: booked, picked_up, in_transit, out_for_delivery, delivered, failed_attempt, returned, cancelled.
9. Do not invent facts about the platform, Meta, or any courier API. If a fact is missing, write it in docs/open-questions.md and ask me. Do not call an endpoint you cannot verify from official documentation (owner waiver 2026-12-07: Pathao only, limited adapter).
10. No secrets in the repo. Never edit .env, site_config.json or production configuration. No destructive commands without my approval.

## Working method
- Plan mode first. Write a short plan, wait for my approval, then implement and commit on the `main` branch (owner decision, 2026-12-03: always work on main; no per-prompt branches).
- Change only the files the task needs. Follow the existing structure. No new dependencies without asking.
- Use targeted search (ripgrep). Do not read node_modules, .git, build output or logs unless the task needs them.
- Run only the tests for what you changed, using bench and the repo's scripts. Do not claim tests passed unless you ran them.
- At most two focused fixes for the same error, based on the real log. Then stop and explain the blocker.
- Finish with the standard report: what changed (files), tests run and results, open questions added, risks, next step.

## Commands (fill in after Phase 0)
- Run tests: bench --site <site> run-tests --app rai_commerce_agent
- Lint: `python -m ruff check . ; python -m ruff format .` (unit tests: `python -m pytest -q`)
- No frontend build any more (the Vue app was retired). Desk pages are plain JS in `rai_commerce_agent/ecommerce_agent/page/`. Manual checks: `docs/manual-tests.md`.

## Sites (owner decision, 2026-12-06)
- Development and testing: `erpdev.reckon.tech`. Final release: `distribution.reckon.tech` (also `app.reckon.tech`). The old `distribution-test.localhost` is retired for new work.
- As of 2026-12-06 `rai_commerce_agent` is **not installed** on either site (read-only check of `list-apps`). Installing the app, running `migrate` or any write on these shared sites needs the owner's OK first, and `distribution.reckon.tech` is production: nothing is deployed there without an explicit request.

## Scope (owner decision, 2026-12-03)
11. Read-only for orders, delivery and payments. Never create or change orders, stock reservations, parcels, courier bookings or payments in the shop's systems. Only pull product, stock, order, delivery and tracking data (store adapters `pull_*`, courier `track` / `parse_webhook` / `normalise`). A customer request that needs a write (order, refund, discount, cancel) becomes a handover to the shop owner. The SDD's order, courier-booking, payment and write-API prompts (2.1, 3.1, 3.2) are out of scope.
