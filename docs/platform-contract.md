# Platform contract (Prompt 0.1)

> **History notice (2026-12-14):** written for the standalone product. Since the merge into the Sales Agent (`merge-with-sales-agent.md`), the following are **retired and kept only as history**: the `RAI` DocType prefix and `RAI Tenant Settings` (now `Commerce Settings` with only `selling_price_list` and `stock_buffer`; fields such as `autonomy_mode`, `kill_switch` and the daily AI budget are gone), the prepaid ledger and top-up flow (sections 3 and "Ledger decision", "Top-up flow"), the per-tenant WhatsApp sender and webhook and Meta app credentials, the LLM gateway, consent/opt-out and policy reuse (parts of section 5), the support access log proposal, and the roles `Commerce Agent Admin/Manager/User` and the `tenant_role_prefix` model (section "Role model"). The module now uses the Sales Agent roles `Reckon Sales Agent Admin/Manager/User` and has no roles of its own. Still valid: how tenants and Companies are created (section 1), plan limits (section 2), tenant isolation facts (sections 4 and 7), how a module registers (section 5b, seed handler is now `rai_commerce_agent.seed.run_commerce_seed`) and the server facts.

Status: **draft for review**. Read-only inspection of source. No bench site was available, so nothing here was run; every claim is from reading code.

## 0. What was inspected

| Item | Path | Version |
|---|---|---|
| Platform | `D:\zakir\FrapeeProject\Reckon SaaS Platform\reckon_saas_platform\` (Python package; the app root is the parent folder) | git `4e51236`, 2026-12-01 |
| Sales agent | `D:\zakir\FrapeeProject\reckon_sales_agent\reckon_sales_agent\` | git `409a6da`, 2026-11-19 |
| Design | SDD docx, sections 2, 3, 4 and prompt 0.1 | 2026-11-30 |

Paths below are relative to those package folders. `P:` = platform, `S:` = sales agent.

**Owner decision (2026-12-02):** Reckon AI - Commerce Agent is subscribed and managed under `reckon_saas_platform` (the `Reckon SaaS Platform` source above). `Reckon Distribution SaaS\reckon_distribution` (git `3da1f7d`, 2026-11-17) is a **read-only reference** for how a product module is managed (`D:` = that package, see section 5b). Nothing was written there. Its `reckon_saas_platform\` subfolder holds no source (only `__pycache__`, `saas_platform\doctype`, `tests`, `www`), so it is not a second platform copy. The two `_worktrees\*` platform copies and `reckon_sales_agent1` were not looked at.

Platform supports Frappe `>=15,<17` (`pyproject.toml`) and declares `required_apps = ["frappe", "erpnext"]` (`P:hooks.py:39`). Its ruff target is py310; the SDD asks for Python 3.11+ (see question 7).

Status legend: **CONFIRMED** (read in code), **MISSING** (not in the platform, with a proposal), **UNKNOWN** (could not be determined).

---

## 1. How tenants and Companies are created

**CONFIRMED.** The platform creates both; our app must never create tenants.

Flow (`P:saas.py`):
1. `public_signup` (L185, guest, POST) -> `create_registration` (L1016) stores a **SaaS Registration**. Email link and SMS OTP verification (`confirm_registration_email` L1169, `confirm_registration_phone` L1199), reCAPTCHA (`verify_signup_captcha` L389), rate limits.
2. `_start_provisioning_if_verified` (L1273) -> `enqueue_registration_provisioning` (L1385) -> `provision_registration` (L1397, runs as Administrator) -> `_provision_registration` (L1411), all inside one savepoint:
   - `_create_tenant_company` (L2099): ERPNext `Company`, `default_currency="BDT"`, `country="Bangladesh"`, abbr from `_unique_abbr`. **Currency and country are hard-coded**, relevant to the international phase.
   - `_create_tenant_admin_user` (L2121 area): User with the module's `admin_role`.
   - `_create_registration_subscription` (L1519): **SaaS Subscription** (Trial or Pending).
   - `_assign_company_admin`: **Tenant User Assignment** (user, company, role_profile, active, valid_from/to). `get_user_companies` in `P:tenant_security.py:133` reads it.
   - **SaaS Payment** (Pending Verification), then `ensure_tenant_seed_job` (L1557) creates a **Tenant Provisioning Job** keyed `company:seed_version`.
   - `run_tenant_seed_job` (L1584) calls each module's `seed_handler` (`module_registry.get_seed_handlers`, `P:module_registry.py:50`) with `(company=, seed_version=)`; get-or-create, savepoint, status Complete/Failed, re-runnable.
3. Paddle card payments finish via `paddle.finish_registration_payment`; manual payments via `verify_payment` (L1674) and `mark_registration_paid` (L1286).
4. Adding a module to an existing company: `add_module_subscription` (L652) -> `seed_added_module` (L636).

**How an app plugs in:** the `reckon_saas_modules` hook (`P:module_registry.get_saas_modules`, L10). Reference implementation: `S:hooks.py:99` -> `S:saas_module.get_module_definition`. Keys: `key`, `label`, `description`, `workspace`, `home_route`, `admin_role`, `roles`, `seed_handler`, `subscription_features`, `desk_pages`, `desk_doctypes`, `desk_reference_doctypes`, `desk_reports`. `sync_saas_modules` (`module_registry.py:60`) creates the SaaS Module record; `install.after_app_install` registers it on install.

**Consequences for us:**
- **RAI Tenant Settings is not created by the platform** (it knows nothing of our app). Proposal: our `seed_handler` (`rai_commerce_agent.seed.run_ai_agent_seed`) does a get-or-create of RAI Tenant Settings per company. The sales agent does the same: `S:usage.get_settings` creates Sales Agent Settings lazily with safe defaults, and has `S:seed.run_sales_agent_seed`.
- Tenant creation is **web signup only**: no whitelisted "create tenant" function for programmatic use. Our `ai.reckon.tech` hand-off must go through the platform's signup page or `public_signup`. UNKNOWN whether it can carry a pre-selected module/plan (see question 3).
- Vendor staff's own company (Reckon Technologies Ltd.) holds all modules without subscription (`P:vendor.py`, `is_vendor_company`, name from `site_config` key `reckon_vendor_company`).

## 2. Where plans and limits live

**CONFIRMED, but limited.**

- **SaaS Plan** DocType (`P:saas_platform/doctype/saas_plan/saas_plan.json`). Fields: `plan_name`, `plan_version`, `saas_module`, `covered_modules` (module keys, one per line), `enabled`, `currency`, `price`, `billing_cycle`, `trial_days`, `grace_days`, `max_users`, `max_storage_mb`, `ai_fill_enabled`, `ai_fill_daily_limit`, `ai_fill_create_enabled`, `features` (text), yearly fields, `comparison_features` (child table), Paddle price ids/signatures.
- **SaaS Subscription** copies price, plan version, grace days at signup and links company, plan and module (`_create_registration_subscription`).
- Limit resolution: `P:plan_limits.plan_limit(company, field)` reads live subscriptions (`tenant_security.LIVE_SUBSCRIPTION_STATUSES`) and applies `entitlements.effective_limit` (blank or 0 = unlimited, otherwise best plan wins). Used for storage (`check_file_storage`, File `before_insert`) and users (`tenant_security.company_user_limit`, `assert_user_limit_allows`).
- Entitlement check: `P:saas.is_subscription_active(company, saas_module=)` (L1734), `get_company_module_keys(company)` (L1947), `has_operational_access` (L1915, cached; trial, paid period, grace), `assert_operational_access` (L1892). Request gate: `P:saas_gate.enforce_operational_access` (a `before_request` hook).
- Per-user module profile: `P:team.module_profile` (imported by `S:access.py`, `S:tenant.has_sales_agent_access`). `team.py` was not read in depth.

**MISSING:**
| Item | Proposal |
|---|---|
| Per-module, per-plan limits (agents included, messages per month, channels, stores, budget) | Read from `RAI Tenant Settings` (as SDD section 4 says), seeded from a code-defined plan table keyed by SaaS Plan name, until a generic `limits` JSON/child table exists on SaaS Plan. Raise a platform task. |
| A platform API to read "my plan's limits for module X" | Our own `tenancy/plan.py` wrapper over `plan_limits.plan_limit` + `get_company_subscription` (`P:saas.py:1988`) so a later platform API changes one file. |
| Multi-currency tenants | Platform hard-codes BDT/Bangladesh at Company creation. Needs a platform change before the international phase. |

## 3. How the prepaid ledger is reserved and charged

**MISSING. There is no prepaid ledger, wallet or balance in the platform.**

Evidence: grep for `ledger|prepaid|wallet|balance|reserve` in `saas.py`, `plan_limits.py`, `plan_billing.py`, `erp_billing.py` and the SaaS Subscription doctype finds nothing relevant (the only hits are the comment "wallets" at `saas.py:1355` and "Suppliers, prices, balances" at L1605, both unrelated). Billing in the platform is **subscription-based**: SaaS Plan -> SaaS Subscription -> SaaS Invoice/SaaS Payment (`P:invoices.py`, `P:erp_billing.py` posts Sales Invoice and Payment Entry in ERPNext), with Paddle card checkout (`P:paddle.py`) and manual payment verification. Renewal: `invoices.create_renewal_invoices` (daily).

What exists instead (the closest pattern, in the sales agent): `S:usage.py`
- `reserve(company, usage_type, quantity, reference)` checks the monthly limit and inserts a **Sales Usage Ledger** row. It is a **count quota**, not money: no currency, no top-up, no refund or release, no idempotency key.
- `get_used`, `get_limit`, `remaining`, `usage_summary`, `QuotaExceeded`.
- Also **Sales Provider Budget** and **Sales Provider Usage** DocTypes (provider spend tracking; not inspected in detail).

**Proposal** (matches the SDD fallback): `billing/ledger_bridge.py` defines an interface `reserve(company, minor_units, currency, idempotency_key) -> reservation_id`, `charge(reservation_id, final_minor_units)`, `release(reservation_id)`, `balance(company)`. Ship a **fake ledger** for tests and an interim implementation that stores `RAI Usage Ledger` rows (company, currency, minor units, idempotency_key unique) in our own app, with top-ups recorded by the vendor. Raise a platform task for a real prepaid wallet (SaaS Wallet + SaaS Wallet Entry, Paddle one-off top-ups, vendor adjustments with audit). Do not build the wallet in our app; two billing systems is what SDD section 2 says to avoid.

## 4. How admin and support access is audited

**Partly CONFIRMED; audit of vendor/support access is MISSING.**

What exists:
- Vendor role **Reckon Vendor Superuser** ("Vendor SaaS plan and tenant support control", `P:constants.py:15`). `TENANT_BYPASS_ROLES = {Administrator, System Manager, Reckon Vendor Superuser}` (`constants.py:18`). `tenant_security.user_can_bypass_tenant` (L27) lets them see all companies; a user with an active Tenant User Assignment never bypasses, even with those roles (L35-38), and `validate_user_tenant_roles` (User `validate` hook) blocks granting them.
- Vendor-only DocTypes: `saas_security.get_vendor_only_query` / `has_vendor_only_permission` for SaaS Plan, Subscription, Payment, Invoice, Registration, Coupon, Platform Settings, Tenant Provisioning Job.
- Scoping audit (static, not access audit): `P:tenant_audit.py` (`find_unscoped`, `audit_modules`, `assert_scoped`, `log_gaps` on `after_migrate`) lists tenant-openable DocTypes lacking a `permission_query_conditions` + `has_permission` pair. `P:api_scoping_audit.get_audit` feeds a Desk page. **We must pass this audit**: every DocType in our module's `desk_doctypes` needs both hooks, or must be declared in `desk_reference_doctypes`.
- `P:company_edit.validate_company_edit`: tenants cannot edit protected Company fields.
- `track_changes` is on only for Tenant User Assignment (found in doctype JSON).

**MISSING:**
| Item | Proposal |
|---|---|
| Log of a vendor or support person viewing a tenant's data | Our own `RAI Support Access Log` DocType (company, user, doctype, name, timestamp, reason) written by a `has_permission`/`permission_query` helper when `user_can_bypass_tenant` is true, plus a read-only Support role for our DocTypes. Raise a platform task for a platform-wide version. |
| Time-limited, tenant-visible support grant | Reuse Tenant User Assignment `valid_from`/`valid_to` (they exist), with a platform "support assignment" flow; ask the platform owner. |

Pattern to copy for our own action audit: `S:usage.log_activity` -> **Sales Agent Activity** (append-only: `validate` throws on edit, `on_trash` only allows Administrator). Note: its JSON still grants System Manager write/delete; immutability is enforced in code only.

## 5. Reusable from reckon_sales_agent

Honest summary: the **patterns are reusable, the code is not importable as a library** for most items. Each is wired to `Sales *` DocTypes and sales-agent settings. SDD section 2 allows "reuse or extract to a small shared package". Recommendation: **extract** the pure parts to a shared package, and copy the Frappe-bound parts as thin wrappers over `RAI *` DocTypes. Decision is yours (question 2).

| Capability | Where | Reuse assessment |
|---|---|---|
| **Policy engine** | `S:agents/policy.py`: pure Python, no Frappe import. `decide(action, context) -> Decision(outcome, reason, agent)`; outcomes `ALLOW / NEEDS_APPROVAL / DEFER / BLOCKED`; `MATRIX` of action -> (agent, rule); context keys `suppressed, consent, kill_switch, approved, approval_current, within_limits, channel_allows, require_review`. Unknown actions need a person. | **Highly reusable as is** (extract). Gap vs our rules: it has Allow/NeedsApproval/Defer/Blocked, not the SDD's **Run / Ask / Block**, and no per-action **risk level** or "high-risk COD -> Ask". We need our own MATRIX and a risk input; map Run=ALLOW, Ask=NEEDS_APPROVAL, Block=BLOCKED. Tool-risk immutability (CLAUDE.md rule 8) is not covered. |
| **Approval fingerprint** | `S:agents/approvals.py` (`fingerprint`, `approval_current`) | Reusable pattern: approval invalid if content changed after approval. |
| **Content check** | `S:agents/content.py` `check_step`, `check_steps` (numbers/claims against approved knowledge and pricing, banned phrases); `S:agents/content_agent.py` (~L127-142, optional Claude "unsupported_claims" check); `S:campaigns/presend.py` (email/SMS/WhatsApp pre-send advice, placeholder detection) and `spamscore.py` | **Pattern reusable, code not.** It is tuned for marketing email text. For us the checks that matter are different: price/stock mentioned in a reply must match tool output. Reuse `_numbers`-style number-grounding idea and the banned-phrase check; write our own grounding check. |
| **Kill switch** | A boolean `kill_switch` field on **Sales Agent Settings** (`sales_agent_settings.json`), read per company at send time: `S:campaigns/engine.py:400`, `S:automation/engine.py:199`, `S:agents/engagement_agent.py:57` (passed to `policy.decide`), `S:agents/omni.py:339`. Paused sends stay queued. | **Pattern reusable**: field on RAI Tenant Settings + checked in `sender.py` and the policy executor. **MISSING platform-wide kill switch** (vendor stops all tenants): not found. Proposal: a vendor flag in our own settings single DocType, checked beside the tenant flag. |
| **Audit** | `S:usage.log_activity` -> Sales Agent Activity (fields: company, action, agent, policy_outcome, actor_type, actor, reference, summary max 1000 chars, correlation_id) | Reusable pattern; make `RAI Agent Run`/`RAI Audit Event` equivalents. Add the immutability to permissions, not only code. |
| **Consent and opt-out** | `S:campaigns/suppression.py`: `is_suppressed(company, email/phone/website, channel)`, `suppress(...)`; hashed values via `S:discovery/normalize.value_hash`; **Sales Suppression Entry** DocType (company, entry_type, value_hash, channel, active). Consent as fields on the prospect (`sms_consent`, `whatsapp_consent`, `consent_source`; seen in `S:agents/omni.py:58,76`, `S:agents/chat.py:271`). `S:agents/compliance.py`: calling hours (`calling_allowed`, Asia/Dhaka), `scan`/`enforce` consistency job. `STOP_WORDS` in `presend.py:19` (note it includes Bangla). | **Pattern reusable.** We need a WhatsApp-specific model on top: 24-hour customer-service window, templates, per-channel opt-in. None of that exists in the sales agent's suppression code (the window is not modelled there; WhatsApp is only partly covered). Write `sender.py` ourselves. |
| **Metering / quota** | `S:usage.py` (see section 3): `assert_entitled`, `reserve`, `get_used`, `get_limit`, `usage_summary`; `S:limits_math.py`; `S:api_limits.py` | Count-based and monthly. Reusable for message counts; **not money**, not per-day budget. For the LLM gateway's daily budget and per-turn limit we write new code. |
| **Tenancy stamping** | `S:tenant.py`: `validate_company_document` (a `validate` doc_event for every DocType; uses `P:tenant_security.validate_tenant_owned_doc` + `validate_tenant_company_immutable`, sets `company` from the tenant, rejects a mismatch), `current_company`, `is_system_actor`, `protect_fields`, `get_tenant_doc`. `S:crm_tenancy.py`: `assert_links_in_company` (linked records must be in the same company), `permission_query`/`has_permission` for scoped doctypes (L156, L187). `S:hooks.py:113-145` wires the hooks. | **Directly reusable in structure.** Our `tenancy/` can import the platform helpers (`P:tenant_security`: `bind_doc_to_tenant`, `get_tenant_owned_query`, `has_tenant_owned_permission`, `require_tenant`, `guarded_background_job_company`, `get_user_companies`) rather than copy them. Our `set_tenant()` / `get_tenant()` context (SDD section 4) has **no equivalent**: the platform resolves tenant from the session user only, so background jobs, webhooks and API-key calls (no session company) need our own context helper. |
| **Roles from assignment** | `S:access.py` (`sync_tenant_user_access`, role profile -> roles; Tenant User Assignment `on_update` hook) | Reusable pattern for our module roles. |
| **Module registration** | `S:saas_module.py`, `S:hooks.py:99` | Copy as the template for ours. |
| **WhatsApp Embedded Signup** | `S:agents/whatsapp_signup.py` (Graph API `v23.0`, `exchange_code`, `finish`), `S:api_channels.py` | Exists, but **the Meta API version and flow must be verified against Meta's current docs** before we reuse it (CLAUDE.md rule 10). Not verified here. |
| **Queues** | `frappe.enqueue(..., queue="short"/"long", timeout=...)` (e.g. `S:agents/orchestrator.py:570`) | Standard queues only. A custom `rai_agent` / `rai_sync` queue needs a `common_site_config.json` / supervisor change (see section 6). |
| **Webhook pattern** | `P:paddle.webhook` (L592): raw body, `verify_signature`, 401 on bad signature, event id stored once (`Paddle Webhook Event`, `if frappe.db.exists(EVENT_DOCTYPE, event_id)`), returns fast and queues, `reprocess_event` | Good template for `meta_webhook.py`. |

## 5b. How a module is managed on the platform (reference: reckon_distribution)

Read-only. `D:` = `Reckon Distribution SaaS\reckon_distribution`. It follows the same contract as the sales agent, so this is the checklist our app must satisfy to be subscribed and managed by `reckon_saas_platform`.

| Step | How `reckon_distribution` does it | What we do |
|---|---|---|
| Dependency | `required_apps = ["erpnext", "reckon_saas_platform", "reckon_accounts"]` (`D:hooks.py:21`). Install order: platform first, then module (README). | `required_apps = ["frappe", "erpnext", "reckon_saas_platform"]`. Whether we need anything else (like `reckon_accounts`) is not known. |
| Register as a module | `reckon_saas_modules = ["reckon_distribution.saas_module.get_module_definition"]` (`D:hooks.py:119`). Definition returns `key`, `label`, `description`, `workspace`, `home_route`, `admin_role`, `roles`, `seed_handler`, `subscription_features`, `desk_pages`, `desk_doctypes`, `desk_reference_doctypes`, `desk_reports` (`D:saas_module.py`). | Module key `commerce_agent` (proposed, unconfirmed), `seed_handler = rai_commerce_agent.seed.run_ai_agent_seed`. |
| Subscription and billing | **None in the module.** It only re-exports platform functions (`D:saas.py`: `is_subscription_active`, `has_operational_access`, `get_company_subscription`, ...). Plans, SaaS Subscription, payment and invoice all live in the platform. | Same: call `P:saas.is_subscription_active(company, saas_module=KEY)` / `get_company_module_keys`; never store billing state ourselves. A SaaS Plan with our `saas_module` must be created by the vendor in the platform. |
| Request gate | Platform `saas_gate` blocks unsubscribed tenants; module adds its own `before_request`/`after_request` Desk guard (`D:desk_guard.restrict_distribution_desk_request`, `redirect_distribution_desk_response`) that limits a Distribution-only user to listed pages, DocTypes and reports (`ALLOWED_DISTRIBUTION_*`). | Provide `desk_pages`/`desk_doctypes` lists; the platform's `desk_module_guard.enforce_module_desk_access` handles the union across modules. Whether we need our own guard is a question for the SDD Desk design (our UI is a Vue PWA, not Desk). |
| Roles from assignment | `ROLE_MAP` (Company Admin -> `Reckon Distribution Admin`, ...) in `D:team_access.py`; `sync_tenant_user_access` as a `Tenant User Assignment` `after_insert`/`on_update` doc_event (`D:desk_guard.py:440`, hooked in `D:hooks.py`). `get_module_admin_role` in the platform reads the module's `admin_role`. | Our own roles (`Reckon AI Agent Admin/Manager/User`, names proposed) and the same `sync_tenant_user_access`; the sales agent's `S:access.py` is the cleaner copy. |
| Tenant isolation | Every module DocType listed in `permission_query_conditions` with `reckon_saas_platform.tenant_security.get_tenant_owned_query` and in `has_permission` with `has_tenant_owned_permission` (`D:hooks.py:126-210`). Shared masters (Customer, Item...) use module-specific `get_shared_master_query`. A `Tenant Security Test Record` doctype is used by tests. | Exactly this for every `RAI *` DocType. This is the hook pair the platform's `tenant_audit` checks. |
| Company field on forms | `doctype_js` + `before_validate` -> `company_context.bind_form_company` (`D:hooks.py:213-218`). | `validate_company_document` pattern from sales agent covers server side; no Desk form JS needed for our Vue UI. |
| Seed | `run_distribution_seed(company, seed_version)` (`D:seed.py`): get-or-create per-company settings DocType, never clones business data, returns a dict. | `run_ai_agent_seed`: get-or-create RAI Tenant Settings. Idempotent. |
| Install / migrate | `after_install`, `after_migrate` (`D:install.py`): roles, permissions, tenant User Permission sync, layout. Fixtures list the roles (`D:hooks.py` `fixtures`). | Roles as fixtures; migrate-time repair kept small. |
| Tenant User Permission | Design `docs/distribution-tenant-isolation-final-design.md`: one active Company per normal user, one standard `User Permission` (Allow Company, default, applies to all doctypes) per active assignment, removed when deactivated; a user with two active companies is rejected. | Note the platform's own `resolve_tenant` instead raises for multi-company users with no company given (`tenant_security.py:159`); confirm which rule applies to us (question 9). |
| Tests | `tests/test_distribution_module_scope.py`, `test_company_permission_service.py`, `test_desk_guard_read_only.py`; `docs/multi-company-isolation-test.md`. Not read in depth. | Our two-tenant leak suite. |
| Apps screen | `add_to_apps_screen` with `has_permission` (`D:hooks.py:23-33`); platform `desk_apps.get_apps` filters the Apps menu to subscribed modules. | Same entry, our route. |

What the reference confirms about the gaps in section 8: Distribution has **no ledger, no usage metering, no support audit and no per-tenant secret store either**. Those are not "module-managed" concerns on this platform today, so our proposals stand.

## 6. The SDD's "what the platform provides" table, filled in

| Need | Status | Evidence / proposal |
|---|---|---|
| Sign-up and site setup | **CONFIRMED** (web signup only) | Section 1. Our `seed_handler` creates RAI Tenant Settings. |
| Plans and limits | **CONFIRMED, partial** | Section 2. Only users, storage, trial, grace and Fill-with-AI fields. Module limits live in RAI Tenant Settings. |
| Prepaid ledger | **MISSING** | Section 3. `ledger_bridge.py` + fake + interim own ledger. |
| Admin and support access audit | **MISSING** (access log); scoping audit CONFIRMED | Section 4. |
| Single sign-on | **CONFIRMED** (same Frappe site and session) | Same site `app.reckon.tech`; login via Frappe; module routed by `desk_apps.py` and `marketing.website_user_home_page`. No separate SSO to ai.reckon.tech: the public site is static and hands off to signup. |
| Secrets storage | **CONFIRMED pattern** | **SaaS Platform Settings** (vendor-only single) holds Paddle, reCAPTCHA, BulkSMSBD keys as Password fields read with `get_password` (`P:paddle._password`, `credential_name`, sandbox/production field pairs). Per-tenant secrets (a shop's Meta token, courier keys): **no per-tenant secret store in the platform**. Proposal: Password fields on RAI Channel Connection / RAI Tenant Settings (Frappe encrypts Password fields in `__Auth`); never in the repo or `site_config`. |
| Queues | **CONFIRMED (default)**, custom queues **UNKNOWN** | Only `short`, `default`, `long` are used. Whether the production bench defines `rai_agent` / `rai_sync` workers is not visible from code (question 5). Fallback: use `long`/`default` with our own concurrency guard. |
| Meta app access | **UNKNOWN** | No Meta app id/secret in the platform. The sales agent has per-tenant WhatsApp/social connect code but where the Meta app credentials live was not determined (`S:agents/social_connect.py`, `S:api_channels.py`). Tech Provider status is a business fact, not in code (question 4). |
| Frappe/Python version | **CONFIRMED range** | Frappe `>=15,<17`; code has Frappe 16 notes (`S:usage.py` qb aggregate). Actual installed version on app.reckon.tech: UNKNOWN. |

## 7. Isolation facts we will rely on (and test)

- Tenant scope = **Tenant User Assignment** rows (active, validity dates). Not the Company's default alone. Users with several companies make `resolve_tenant` raise unless a company is passed (`tenant_security.py:159`); we must handle multi-company users explicitly.
- `permission_query_conditions` fail closed (`1=0`) when a user has no resolvable tenant (`get_tenant_owned_query`, L221).
- `has_permission` write/create/delete: `getattr(doc,"company") in get_user_companies(user)` (`has_tenant_owned_permission`, L235).
- System/background context: `frappe.set_user("Administrator")` jobs bypass everything; there is **no `set_tenant`**, so our rule "job without company fails loudly" is ours to implement (`guarded_background_job_company` checks a user, not a job).
- The platform ships a two-tenant leak pattern only as unit tests with a stub (`tests/frappe_stub.py`); `S:tests` was not examined. **No evidence of a running integration test on a real bench.** The sales agent README says "not yet verified on a bench site".

## 8. Summary of MISSING items

1. Prepaid ledger (reserve, charge, release, balance, top-up): proposal in section 3.
2. Per-module plan limits (agents, messages, stores, budget): RAI Tenant Settings, seeded from a code table.
3. Support/vendor access audit log: RAI Support Access Log.
4. Platform-wide kill switch: vendor flag in our settings.
5. Tenant context for jobs, webhooks and API keys (`set_tenant`/`get_tenant`): ours.
6. Per-tenant secret store: Password fields on RAI doctypes.
7. Programmatic tenant creation / pre-selected module hand-off from ai.reckon.tech: use signup page; ask platform owner.
8. Non-BDT Company creation: platform change needed before international.
9. Custom queues (`rai_agent`, `rai_sync`): bench config, not code.

## 9. Could not determine

- Whether the two `_worktrees\*` platform copies differ from the main one (the owner confirmed `Reckon SaaS Platform` is the host).
- Whether `reckon_sales_agent` and the platform run together on a live bench; no bench in this checkout, nothing executed, no tests run.
- Installed Frappe/ERPNext/Python versions and worker/queue configuration on app.reckon.tech.
- Where Meta app credentials live and whether the Tech Provider app exists.
- Contents of `P:team.py` / `team_catalog.py` (module profiles), `Sales Provider Budget`/`Usage`, and the sales agent's tests.
- Whether `docs/sdd.md` exists elsewhere. This repo has no `docs/sdd.md` or `docs/reckon-ai-sdd.md`; I read the SDD from the `.docx` in the repo root. (CLAUDE.md names `docs/reckon-ai-sdd.md`; the prompt names `docs/sdd.md`.)

## 10. Owner decisions (2026-12-02) and what is still open

Decided:
1. **Roles:** `Commerce Agent Admin` (and, by the same pattern, `Commerce Agent Manager` and `Commerce Agent User`). Module key `commerce_agent` accepted.
2. **Shared code:** `rai_commerce_agent` is self-contained. Nothing is shared with other Reckon apps (no import from, or change to, `reckon_sales_agent`). The only shared code is the host `reckon_saas_platform`, used **read-only** (import its helpers; never edit it). So policy executor, suppression/consent, metering, audit and kill switch are written in our app, using the sales agent only as a pattern to read.
3. **Sign-up:** keep platform sign-up; no separate tenant creation.
4. **Meta app credentials:** our own configurable settings (Password fields), not platform-held.
5. **Queue:** `rai_commerce_agent` (one queue; replaces the SDD's `rai_agent` and `rai_sync`). Needs a bench worker entry, which is configuration we do not edit; ask whoever runs the bench.
6. **SDD source:** the `.docx` in the repo root is the canonical copy.

Still open:
- ~~Prepaid wallet~~ **Decided: interim ledger in our app, integrated with ERPNext** (see below). Original options: The platform has no wallet. Choose one: (a) the platform team builds one, and we use the fake ledger until then; (b) we keep an interim ledger inside our app (`RAI Usage Ledger`) and bill from it; (c) no prepaid ledger in v1, plan limits only. Section 3 assumes (b) with a fake for tests.
- **Multi-company users:** platform `resolve_tenant` (error unless a company is passed) or Distribution's one-active-company rule. Default to the platform's rule unless told otherwise.
- Meta Tech Provider status and Embedded Signup approval: still unknown.
- Whether the platform signup can carry a pre-selected module: unknown; sign-up stays on the platform.

### Ledger decision (updated)
Interim `RAI Usage Ledger` in our app (company, currency, integer minor units, unique idempotency key, reserve/charge/release), behind `billing/ledger_bridge.py`.

**ERPNext posting follows the platform, we do not build our own.** The platform already posts to the vendor's books: `P:erp_billing.py`. When "Post to ERPNext" is on in SaaS Platform Settings (`erp_invoicing_enabled`, `erp_company`), each **SaaS Invoice** becomes a submitted ERPNext **Sales Invoice** for a Customer named after the tenant Company (`create_sales_invoice`, `ensure_customer`, `ensure_item`), and when the invoice is Paid a **Payment Entry** settles it (`record_payment`, via ERPNext `get_payment_entry`). Foreign currency stays in its own receivable and bank accounts (`ensure_currency_account`). Failures are noted on the invoice (`erp_error`) and retried daily by `sync_pending`; they never block a signup or payment.

So for our ledger:
- **Top-up** = a platform **SaaS Invoice** (paid by the platform's existing Paddle or manual payment flow). The platform's `erp_billing` posts it to ERPNext with no code from us. Our ledger **credits only when that invoice is Paid** (we read it, and listen to its status change; we do not write ERPNext ourselves).
- **Usage charges** (messages, AI cost) are debited from our ledger only. They create **no** ERPNext entry in v1.
- Our app never creates Sales Invoice, Payment Entry or Journal Entry, and never touches `erp_company`.

**Gap in the platform:** a SaaS Invoice today is built from a SaaS Subscription (plan, period). A top-up has no plan or period. How a top-up becomes a SaaS Invoice (a new invoice type or a special item) is **MISSING** and needs a platform change, which we cannot make (platform is read-only for us). Until then top-ups are recorded by the vendor in our ledger by hand and the vendor books them in ERPNext as usual. Accounting treatment (prepaid balance as liability or income) is for the vendor's accountant; not decided here.

### Server facts (read-only SSH, 2026-12-02, `MLAdmin@20.193.248.133`, bench `/home/reckon/frappe-bench`)
- Frappe **16.55.2**, ERPNext **16.34.2**; `reckon_saas_platform` 0.0.1, `reckon_sales_agent` 0.1.0, `reckon_distribution` 0.1.0 are installed on that bench. So target **Frappe 16**.
- Bench virtualenv Python **3.14.7** (system `python3` is 3.12.3). SDD says 3.11+: satisfied. Avoid libraries not yet supporting 3.14.
- Sites seen: `distribution.reckon.tech`, `erp.reckon.tech`, `erp2.reckon.tech`, `erpdev2.reckon.tech` (list was cut at 10 lines). **No `app.reckon.tech` site directory** on this server, so the SaaS platform site named in the SDD is not there. Open question.
- Workers (supervisor `frappe-bench.conf`): `short,default`; `long,default,short`; `long`. **No custom queue exists.** `rai_commerce_agent` needs a new supervisor worker program and a `workers` entry, which is production configuration we do not edit; the bench owner must add it. Until then `frappe.enqueue(queue="long")` is the fallback.
- `background_workers: 1`, `gunicorn_workers: 5` in `common_site_config.json` (values only; redis URLs not recorded here).
- Other apps on the bench: `frappe_whatsapp`, `crm`, `telephony`, `reckon_accounts`, `reckon_copilot` and more. `frappe_whatsapp` may overlap with our WhatsApp work; not examined.
- This is a **production** host. Only read commands were run; no files were changed.

### New open questions
- Top-up as a platform invoice: the platform has no invoice type without a subscription/period. Who adds it (platform owner), and is hand-entered top-ups acceptable meanwhile?
- **Resolved (owner, 2026-12-02): the install site is `distribution.reckon.tech`, and the domain `app.reckon.tech` points to it.** (Earlier note: the only site on that server with `reckon_saas_platform` installed is **`distribution.reckon.tech`** (also has reckon_distribution, reckon_sales_agent, reckon_accounts, frappe_whatsapp, crm, reckon_aura_theme, reckon_loyalty, reckon_hrms). `app.reckon.tech` is not a site folder; it is a domain alias.)
- `frappe_whatsapp`: see the finding below; **Decided (2026-12-02): own sender.** We do not depend on or extend it.

### Platform recheck (2026-12-02)
- Top-up still **MISSING**: `SaaS Invoice` fields (`subscription`, `plan`, `period_start/end`, ...) all hang off a subscription; `invoices.create_invoice(subscription_name, ...)` takes only a subscription; `paddle.py:775` states one-off charges are not sold ("nothing here sells those"). No credit/top-up/add-on-credit code anywhere in the platform.
- Server copy of `reckon_saas_platform` is version 0.0.1 on `main`; same layout as local. Not diffed against local (git refused: dubious ownership; I did not change that).
- Sites with the platform: `distribution.reckon.tech` only (`erp.reckon.tech`, `erp2.reckon.tech` do not have it; `erpdev2.reckon.tech` errored on `list-apps`, not investigated; `distribution-test.localhost` not checked).

### frappe_whatsapp finding (read-only, server `apps/frappe_whatsapp`, v1.0.12)
- Third-party open-source app (author Shridhar Patil), installed on `distribution.reckon.tech`. Direct Meta WhatsApp Cloud API client.
- DocTypes: WhatsApp Account, Settings, Message, Templates, Notification, Flow, Bulk message, Recipient list, Profiles. **No `company` field in any DocType JSON (grep found none) and no `permission_query_conditions` / `has_permission` hooks** (commented-out examples only). So it is **not tenant-isolated**: any user with role access sees every account and message on the site.
- Webhook is one global guest endpoint (`frappe_whatsapp.utils.webhook.get/post`), not per-tenant routed.
- Hard-coded API versions in its tests (v17.0, v18.0); the sales agent uses v23.0. Which Graph version is current must be verified from Meta's docs before use (CLAUDE.md rule 10).
- **Decision (owner): own sender.** Do not depend on or extend it. Keep our own `channels/sender.py` and `meta_webhook.py` (CLAUDE.md rules 1 and 4). Co-existence is safe: our DocTypes use the `RAI ` prefix, and our webhook lives under our own app path. Do not enable its webhook for our tenants' numbers (one Meta app webhook URL per app, so decide which app owns the Meta app's callback URL).

### Tenant-specific sender (owner, 2026-12-02)
Our WhatsApp sender and webhook are **per tenant**, not site-wide:
- Each tenant connects its own WhatsApp Business assets (Embedded Signup) into its own `RAI Channel Connection` (company, WABA id, phone number id, token as an encrypted Password field). No credentials are shared between tenants and none live in site config or the repo.
- `sender.py` takes the company from the tenant context, loads only that company's connection, and enforces that company's opt-outs, 24-hour window, templates and kill switch.
- `meta_webhook.py` resolves the tenant from the **phone number id** in the payload (never the request body alone); an unknown id stores nothing.
- Message, customer and conversation records are stamped with that company and covered by the permission hooks; the two-tenant leak test includes the sender and webhook.
- Meta app (one for all tenants, own configurable settings) vs tenant assets (one per tenant) are separate records.

### Top-up flow (owner, 2026-12-02): manual per tenant, with alerts
Plain meaning: "top-up" = a tenant adds prepaid credit that pays for its WhatsApp messages and AI usage. The owner decided this is **manual and per tenant** for now:
1. The system alerts the tenant (email and in-app) when its balance is low or exhausted, with how to pay.
2. The tenant pays manually (bank or mobile wallet) and submits a top-up request with the payment reference (same idea as the platform's `submit_payment_reference`).
3. A vendor user validates the payment and enters the top-up. The system then sends the tenant a confirmation email and alert.
4. The credit is a ledger row (company, currency, minor units, unique idempotency key, who entered it, payment reference). Entries are append-only; a correction is a new reversing row.
5. Sending is blocked (policy and sender checks) when the balance is empty, with an alert, never silently.
The vendor books the money in ERPNext as usual; our app writes nothing to ERPNext. Automatic card top-up through the platform stays a later option if the platform adds a top-up invoice type. No longer an open question.

### Role model found while building 0.2 (2026-12-02)
The platform has **two** ways a module gets roles. Older modules (Distribution, sales agent) use fixed global roles plus their own access sync. Newer ones (`reckon_hrms`, `reckon_crm`) set `tenant_role_prefix`, `tenant_doctypes` and `tenant_grants` in the module definition; then `P:team.py` (`tenant_modules`, `ensure_tenant_roles`, `reconcile_user`) creates `"<prefix> Admin - <Company>"` and `"<prefix> User - <Company>"` roles with Custom DocPerm on `tenant_doctypes` and keeps them in step with Tenant User Assignment. **We use the newer way** (prefix `Commerce Agent`), plus one global `Commerce Agent Admin` role as the module's `admin_role` for sign-up. The platform has only Admin and User kinds, so there is **no Manager role** (earlier "Manager" dropped).
