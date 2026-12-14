// Commerce Agent tiles for the Sales Agent Integrations page (/desk/sales-agent/sales-channels).
// Registers online-shop and courier tiles through frappe.rsa_integrations. Keys are write-only: the page never
// shows a saved key, it only says one is saved. Everything here is read only; no order or parcel is ever changed.
// Wrapped in a closure: Desk evaluates page scripts in the global scope.
(() => {
	frappe.rsa_integrations = frappe.rsa_integrations || { extensions: [], register(ext) { this.extensions.push(ext); } };

	const api = (method, args = {}) => frappe.xcall("rai_commerce_agent.platform_api." + method, args);
	const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
	const C = (d) => (d && d.ext && d.ext.commerce) || { shops: { stores: {}, couriers: {}, parcels: 0 }, store: { products: 0 }, is_admin: false };

	// Plain words for what to ask the shop's IT person; nothing here claims how a provider's API works.
	const IT = {
		shopify: [__("Admin access to the Shopify shop and its Dev Dashboard"), __("An app with read access to products, inventory and orders, installed on the store: its Client ID and secret")],
		woocommerce: [__("Admin access to the WordPress site that runs WooCommerce"), __("Someone who can create a read-only access key")],
		bigcommerce: [__("Admin access to the BigCommerce store"), __("Someone who can create a read-only access token")],
		pathao: [__("Your Pathao merchant account email and password"), __("The Pathao client id and client secret (merchant.pathao.com developer API page)")],
		redx: [__("Your RedX merchant account"), __("The RedX API token (RedX Developer API page, Request token)")],
		steadfast: [__("Your Steadfast merchant account"), __("The Steadfast API key and secret key")],
	};

	const shopState = (c) => !c ? ["off", __("Press Connect and enter the read-only keys")] : c.state === "error" ? ["warn", c.last_error || __("Last sync failed")] : ["on", c.last_sync_at ? __("Synced {0}", [c.last_sync_at.slice(0, 16)]) : __("Connected, not synced yet")];
	const courierState = (c) => !c ? ["off", __("Press Connect and enter your keys")] : c.last_error ? ["warn", c.last_error] : ["on", __("Connected")];

	const FORMS = {
		shopify: { kind: "store", id: "shopify", fields: [["address", __("Store address (your-shop.myshopify.com)"), "text"], ["key", __("Client ID (leave blank for an access token)"), "text"], ["secret", __("Client secret, or the access token"), "password"]],
			help: __("Create an app in your own Shopify Dev Dashboard, give it read access to products, inventory and orders, install it on your store, then paste its Client ID and secret. The app and the store must be in the same Shopify organization.") },
		woocommerce: { kind: "store", id: "woo", fields: [["address", __("Store address (https://...)"), "text"], ["key", __("Consumer key"), "password"], ["secret", __("Consumer secret"), "password"]],
			help: __("In WooCommerce: Settings > Advanced > REST API > Add key, with Read access.") },
		bigcommerce: { kind: "store", id: "bigcommerce", fields: [["address", __("Store hash"), "text"], ["secret", __("API token"), "password"]],
			help: __("In BigCommerce: Settings > Store-level API accounts, with read-only Orders and Products.") },
		redx: { kind: "courier", id: "redx", fields: [["api_key", __("RedX token"), "password"], ["environment", __("Environment"), "select"]],
			help: __("RedX Developer API page: Request token. Use sandbox first if you can.") },
		pathao: { kind: "courier", id: "pathao", fields: [["api_key", __("Client ID"), "text"], ["secret_key", __("Client secret"), "password"], ["account_email", __("Your Pathao email"), "text"], ["account_password", __("Your Pathao password"), "password"]],
			help: __("Limited and unofficial: parcels show Pathao's own answer as text. Your email and password are saved encrypted and used only to sign in to Pathao.") },
		steadfast: { kind: "courier", id: "steadfast", fields: [["api_key", __("API key"), "password"], ["secret_key", __("Secret key"), "password"]],
			help: __("From your Steadfast merchant API settings.") },
	};

	const connection = (d, key) => { const F = FORMS[key], c = C(d).shops; return F.kind === "store" ? c.stores[F.id] : c.couriers[F.id]; };

	const input = ([name, label, type]) => type === "select"
		? `<label>${esc(label)}<select class="form-control input-sm" data-f="${name}"><option value="production">${__("Production")}</option><option value="sandbox">${__("Sandbox")}</option></select></label>`
		: `<label>${esc(label)}<input class="form-control input-sm" data-f="${name}" type="${type}" autocomplete="${type === "password" ? "new-password" : "off"}" data-lpignore="true" data-1p-ignore></label>`;

	const itBox = (key, name) => {
		const list = IT[key];
		if (!list) return "";
		const msg = [__("Hello,"), "", __("We are connecting “{0}” to our Reckon Commerce Agent ({1}). Could you please arrange the following?", [name, window.location.origin]), "",
			...list.map((x) => "- " + x), "", __("Please send the values to me by a safe channel (not in a group chat). Thank you.")].join("\n");
		return `<div class="rd-it"><b>${__("Ask your IT person for")}</b><ul>${list.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
			<button class="btn btn-default btn-xs rc-copy" data-text="${esc(msg)}">${__("Copy a message for your IT person")}</button></div>`;
	};

	const TILES = [
		{ key: "shopify", cat: "shop", name: "Shopify", mark: "S", color: "#5e8e3e", desc: __("Read products and orders from a Shopify shop"), state: (d) => shopState(connection(d, "shopify")) },
		{ key: "woocommerce", cat: "shop", name: "WooCommerce", mark: "woo", color: "#7f54b3", desc: __("Read products and orders from WooCommerce"), state: (d) => shopState(connection(d, "woocommerce")) },
		{ key: "bigcommerce", cat: "shop", name: "BigCommerce", mark: "bc", color: "#34313f", desc: __("Read products and orders from BigCommerce"), state: (d) => shopState(connection(d, "bigcommerce")) },
		{ key: "commerce_products", cat: "shop", name: __("Your products"), glyph: "package", color: "#2563eb", desc: __("Items from your books, or a CSV file you upload"),
			state: (d) => C(d).store.products > 0 ? ["on", __("{0} products", [C(d).store.products])] : ["off", __("No products yet")] },
		{ key: "redx", cat: "shop", name: "RedX", glyph: "truck", color: "#e11d48", desc: __("Parcel status for customers who ask where their order is"), state: (d) => courierState(connection(d, "redx")) },
		{ key: "steadfast", cat: "shop", name: "Steadfast", glyph: "truck", color: "#0f766e", desc: __("Parcel status for customers who ask where their order is"), state: (d) => courierState(connection(d, "steadfast")) },
		{ key: "pathao", cat: "shop", name: "Pathao", glyph: "truck", color: "#dc2626", desc: __("Parcel status for customers (limited: Pathao's own status text, unofficial)"), state: (d) => courierState(connection(d, "pathao")) },
	];

	const row = (k, v) => (v == null || v === "" ? "" : `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`);

	function body(hub, key, d) {
		const c = C(d);
		if (key === "commerce_products") {
			const s = c.store, l = s.last_sync;
			return `<dl>${row(__("Products the assistant can sell"), s.products)}${row(__("Selling price list"), s.price_list)}
				${l ? row(__("Last import"), `${l.object}: ${l.count} (${l.status}) ${l.started_at || ""}`) : ""}</dl>
				<p><a class="btn btn-sm btn-primary" href="/desk/commerce-products">${__("Open Products and stock")}</a></p>
				<p class="rd-muted">${__("The assistant only reads products and stock. It never creates orders or changes stock.")}</p>`;
		}
		const F = FORMS[key];
		if (!F) return "";
		const tile = TILES.find((t) => t.key === key), conn = connection(d, key), connected = !!conn;
		const info = `<dl>${row(__("Connected"), connected ? __("Yes") : __("No"))}${connected ? row(__("Last synced"), conn.last_sync_at) + row(__("Last problem"), conn.last_error) : ""}${F.kind === "courier" ? row(__("Parcels followed"), c.shops.parcels) : ""}</dl>
			<p class="rd-muted">${__("Read only: the assistant reads orders and parcel status. It never creates or changes an order, parcel or payment.")}</p>`;
		if (!c.is_admin) return info + itBox(key, tile.name);
		const follow = F.kind === "courier" && connected ? `<div class="rd-it" style="border-style:solid"><b>${__("Follow a parcel")}</b>
			<label>${__("Tracking reference")}<input class="form-control input-sm" data-g="reference"></label>
			${key === "steadfast" ? `<label>${__("Reference is a")}<select class="form-control input-sm" data-g="kind"><option value="cid">${__("Consignment id")}</option><option value="invoice">${__("Invoice")}</option></select></label>` : ""}
			<button class="btn btn-default btn-sm rc-follow">${__("Follow")}</button></div>` : "";
		const hook = key === "redx" && connected ? `<div class="rd-it" style="border-style:solid"><b>${__("Status updates from RedX")}</b>
			<p class="rd-muted">${conn.webhook_set ? __("A callback address is set. Make a new one to replace it.") : __("RedX can tell us when a parcel changes. Make an address and paste it in the RedX developer page.")}</p>
			<button class="btn btn-default btn-sm rc-webhook">${conn.webhook_set ? __("Make a new address") : __("Make callback address")}</button><div class="rc-webhook-box" style="margin-top:8px"></div></div>` : "";
		const form = `<div class="rd-it" style="border-style:solid"><b>${connected ? __("Replace the saved keys") : __("Connect")}</b>
			${F.fields.map(input).join("")}
			<p class="rd-muted" style="margin:6px 0">${esc(F.help)} ${__("Keys are saved encrypted and never shown again.")}</p>
			<button class="btn btn-primary btn-sm rc-save">${__("Test and save")}</button>
			${connected && F.kind === "store" ? `<button class="btn btn-default btn-sm rc-test">${__("Test connection")}</button><button class="btn btn-default btn-sm rc-sync">${__("Sync now")}</button>` : ""}
			${connected ? `<button class="btn btn-default btn-sm rc-unlink">${__("Disconnect")}</button>` : ""}</div>`;
		return info + hook + form + follow + itBox(key, tile.name);
	}

	function bind(hub, panel, key, d) {
		const F = FORMS[key], $p = $(panel);
		const say = (message, indicator = "green") => frappe.show_alert({ message, indicator });
		const values = (scope) => { const out = {}; $p.find(`[data-${scope}]`).each((i, el) => { out[$(el).data(scope)] = el.value; }); return out; };
		const done = (message) => { say(message); return hub.refresh(); };
		$p.off(".rcx"); // the panel element is reused: drop the handlers a previous tile bound
		$p.on("click.rcx", ".rc-copy", (ev) => frappe.utils.copy_to_clipboard($(ev.currentTarget).data("text")));
		if (!F) return;
		$p.on("click.rcx", ".rc-save", () => {
			const v = values("f");
			(F.kind === "store"
				? api("connections.connect_store", { platform: F.id, address: v.address, key: v.key || "", secret: v.secret })
				: api("connections.connect_courier", { courier: F.id, api_key: v.api_key, secret_key: v.secret_key || "", environment: v.environment || "production", account_email: v.account_email || "", account_password: v.account_password || "" })
			).then(() => done(__("Connected"))).catch(() => {});
		});
		$p.on("click.rcx", ".rc-test", () => api("connections.test_store", { platform: F.id }).then((r) => say(r.message, r.ok ? "green" : "orange")));
		$p.on("click.rcx", ".rc-sync", () => {
			say(__("Reading your store..."), "blue");
			api("connections.sync_store_now", { platform: F.id }).then((r) => (r.ok ? done(__("{0} orders, {1} products read", [r.orders, r.products])) : say(r.error, "orange"))).catch(() => {});
		});
		$p.on("click.rcx", ".rc-unlink", () => frappe.confirm(__("Disconnect? The saved keys are removed. Orders already read stay."), () =>
			api(F.kind === "store" ? "connections.disconnect_store" : "connections.disconnect_courier", F.kind === "store" ? { platform: F.id } : { courier: F.id }).then(() => done(__("Disconnected")))));
		$p.on("click.rcx", ".rc-webhook", () => api("connections.create_redx_webhook").then((r) => {
			$p.find(".rc-webhook-box").html(`<p class="rd-muted">${__("Paste this address in the RedX developer page as your callback URL. It is shown only once.")}</p>
				<input class="form-control input-sm" readonly value="${esc(r.url)}" onclick="this.select()">
				<button class="btn btn-default btn-xs rc-copy" data-text="${esc(r.url)}" style="margin-top:6px">${__("Copy")}</button>`);
		}).catch(() => {}));
		$p.on("click.rcx", ".rc-follow", () => { const v = values("g"); api("connections.link_parcel", { courier: F.id, reference: v.reference, kind: v.kind || "tracking" }).then(() => done(__("Following this parcel"))).catch(() => {}); });
	}

	frappe.rsa_integrations.register({ key: "commerce", categories: [["shop", __("Online shop")]], tiles: TILES, body, bind });
})();
