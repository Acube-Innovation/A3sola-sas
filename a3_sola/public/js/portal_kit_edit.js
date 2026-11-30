/* Administration > Bundles and BOMs: one bundle's or BOM's editor (a3_sola.api.portal_catalog).
   Both are a few details and a list of items with quantities: each line an item picked from a
   search box, its quantity and unit; "Add item" adds a line, × removes one. The boot data's
   data-kit says which this is. Saving a BOM whose lines changed makes a new version. */
(function () {
	"use strict";

	var API = "a3_sola.api.portal_catalog.";
	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : "";
	var bootEl = document.getElementById("a3s-kit-data");
	var kit = bootEl.dataset.kit;                       /* "bundles" or "boms" */
	var data = JSON.parse(bootEl.textContent);
	var v = data.values;
	var lines = data.rows.length ? data.rows.slice() : [{ item_code: "", qty: 1 }];
	var form = document.querySelector("[data-kit-form]");
	var rowsEl = form.querySelector("[data-kit-rows]");
	var status = form.querySelector("[data-status]");
	var saveBtn = form.querySelector("[data-save]");
	var parts = {};
	data.parts.forEach(function (p) { parts[p.value] = p; });

	function esc(s) {
		return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
			return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
		});
	}
	function serverMessage(body) {
		try {
			var msgs = JSON.parse((body && body._server_messages) || "[]");
			if (msgs.length) return String(JSON.parse(msgs[0]).message || "").replace(/<[^>]*>/g, "");
		} catch (e) { /* fall through */ }
		return (body && body.exception) ? String(body.exception).split("\n").pop().replace(/^[\w.]+(Error|Exception):\s*/, "").trim() : "";
	}
	function call(method, args) {
		return fetch("/api/method/" + API + method, {
			method: "POST", credentials: "same-origin",
			headers: { "X-Frappe-CSRF-Token": csrf, "Accept": "application/json", "Content-Type": "application/json" },
			body: JSON.stringify(args || {})
		}).then(function (r) {
			return r.json().catch(function () { return {}; }).then(function (body) {
				if (!r.ok) throw new Error(serverMessage(body) || (r.status === 403 ? "You do not have permission to do that." : "That did not go through. Try again."));
				return body.message;
			});
		}, function () { throw new Error("Could not reach the server. Check your connection and try again."); });
	}
	function setStatus(text, tone) {
		status.textContent = text || "";
		status.dataset.tone = tone || "";
		status.hidden = !text;
	}
	function options(choices, value, blank) {
		return '<option value="">' + esc(blank) + "</option>" + choices.map(function (c) {
			return '<option value="' + esc(c.value) + '"' + (c.value === value ? " selected" : "") + ">" + esc(c.label) +
				(c.label !== c.value ? " · " + esc(c.value) : "") + "</option>";
		}).join("");
	}
	function money(n) { return "₹" + Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 }); }

	/* ------------------------------------------------------------------ details */
	function renderFields() {
		var html = "";
		if (kit === "bundles") {
			html += '<div class="a3s-field"><label for="kit-name">Bundle name <span class="a3s-req">*</span></label>' +
				'<input id="kit-name" name="item_name" value="' + esc(v.item_name) + '" placeholder="e.g. 5 kW Hoymiles microinverter kit" required>' +
				(data.name ? '<p class="a3s-field__hint">Item ' + esc(v.item) + "</p>" : '<p class="a3s-field__hint">An item of this name is made for the bundle.</p>') + "</div>";
			html += data.name
				? '<div class="a3s-field"><label>Item group</label><input value="' + esc(v.item_group) + '" disabled></div>'
				: '<div class="a3s-field a3s-combo a3s-combo--field" data-combo><label for="kit-group">Item group <span class="a3s-req">*</span></label>' +
					'<select id="kit-group" name="item_group">' + options(data.groups, v.item_group, "Choose a group") + "</select></div>";
			html += '<div class="a3s-field a3s-field--wide"><label for="kit-desc">Description</label>' +
				'<input id="kit-desc" name="description" value="' + esc(v.description) + '"></div>';
			if (data.name) html += '<div class="a3s-field"><label class="a3s-check"><input type="checkbox" name="disabled"' + (v.disabled ? " checked" : "") + "> Disabled</label>" +
				'<p class="a3s-field__hint">A disabled bundle is no longer offered.</p></div>';
		} else {
			html += data.name
				? '<div class="a3s-field"><label>Item it makes</label><input value="' + esc((data.items.find(function (i) { return i.value === v.item; }) || {}).label || v.item) + '" disabled>' +
					'<p class="a3s-field__hint">' + esc(v.item) + "</p></div>"
				: '<div class="a3s-field a3s-combo a3s-combo--field" data-combo><label for="kit-item">Item it makes <span class="a3s-req">*</span></label>' +
					'<select id="kit-item" name="item">' + options(data.items, v.item, "Choose the item") + "</select></div>";
			html += '<div class="a3s-field"><label for="kit-qty">Quantity it makes</label>' +
				'<input id="kit-qty" name="quantity" type="number" min="0" step="any" value="' + esc(v.quantity || 1) + '">' +
				'<p class="a3s-field__hint">Usually 1: the parts below make one.</p></div>';
			if (data.name) {
				var state = v.docstatus !== 1 ? "Draft" : !v.is_active ? "Switched off" : v.is_default ? "Default BOM of the item" : "Active";
				html += '<div class="a3s-field a3s-field--wide"><p class="a3s-cat__facts"><span><b>Status</b> ' + esc(state) + "</span>" +
					"<span><b>Cost</b> " + money(v.total_cost) + "</span>" +
					(data.used_by.length ? "<span><b>Used by</b> " + esc(data.used_by.join(", ")) + "</span>" : "") + "</p>" +
					(data.used_by.length ? '<p class="a3s-field__hint">Saving a change makes a new version. Packages and settings move to it; a project keeps the BOM it has.</p>' : "") + "</div>";
			}
		}
		form.querySelector("[data-kit-fields]").innerHTML = html;
	}

	/* ------------------------------------------------------------------ lines */
	function renderLines() {
		rowsEl.innerHTML = lines.map(function (l, i) {
			var p = parts[l.item_code];
			return '<div class="a3s-cat__line" role="row" data-i="' + i + '">' +
				'<div class="a3s-field a3s-combo a3s-combo--field" data-combo role="cell"><label class="a3s-sr-only" for="ln-item-' + i + '">Item</label>' +
				'<select id="ln-item-' + i + '" data-line="item_code">' + options(data.parts, l.item_code, "Search or pick an item") + "</select></div>" +
				'<div class="a3s-field" role="cell"><label class="a3s-sr-only" for="ln-qty-' + i + '">Quantity</label>' +
				'<input id="ln-qty-' + i + '" data-line="qty" type="number" min="0" step="any" value="' + esc(l.qty) + '"></div>' +
				'<span class="a3s-cat__unit" role="cell">' + esc(p ? p.uom : "—") + "</span>" +
				'<span role="cell"><button type="button" class="a3s-icon-btn a3s-icon-btn--danger" data-remove aria-label="Remove line ' + (i + 1) + '" title="Remove">&times;</button></span>' +
				"</div>";
		}).join("");
		if (window.a3sCombo) window.a3sCombo.wireAll(rowsEl);
		var n = lines.filter(function (l) { return l.item_code; }).length;
		form.querySelector("[data-kit-count]").textContent = n ? String(n) : "";
	}

	rowsEl.addEventListener("change", function (e) {
		var row = e.target.closest("[data-i]");
		if (!row || !e.target.dataset.line) return;
		var l = lines[Number(row.dataset.i)];
		l[e.target.dataset.line] = e.target.value;
		if (e.target.dataset.line === "item_code") {
			var p = parts[e.target.value];
			row.querySelector(".a3s-cat__unit").textContent = p ? p.uom : "—";
			var n = lines.filter(function (x) { return x.item_code; }).length;
			form.querySelector("[data-kit-count]").textContent = n ? String(n) : "";
		}
	});
	rowsEl.addEventListener("input", function (e) {
		var row = e.target.closest("[data-i]");
		if (row && e.target.dataset.line === "qty") lines[Number(row.dataset.i)].qty = e.target.value;
	});
	rowsEl.addEventListener("click", function (e) {
		var btn = e.target.closest("[data-remove]");
		if (!btn) return;
		lines.splice(Number(btn.closest("[data-i]").dataset.i), 1);
		if (!lines.length) lines.push({ item_code: "", qty: 1 });
		renderLines();
	});
	form.querySelector("[data-kit-add]").addEventListener("click", function () {
		lines.push({ item_code: "", qty: 1 });
		renderLines();
		var last = rowsEl.querySelector("[data-i]:last-child input[type=search]");
		if (last) last.focus();
	});

	/* ------------------------------------------------------------------ save */
	function values() {
		var out = { name: data.name };
		form.querySelectorAll("[data-kit-fields] [name]").forEach(function (el) {
			out[el.name] = el.type === "checkbox" ? (el.checked ? 1 : 0) : el.value;
		});
		out.rows = lines.filter(function (l) { return l.item_code; }).map(function (l) { return { item_code: l.item_code, qty: l.qty }; });
		return out;
	}

	form.addEventListener("submit", function (e) {
		e.preventDefault();
		var payload = values();
		if (kit === "bundles" && !(payload.item_name || "").trim()) return setStatus("Enter the bundle's name.", "error");
		if (kit === "bundles" && !data.name && !payload.item_group) return setStatus("Choose the item group for the bundle.", "error");
		if (kit === "boms" && !data.name && !payload.item) return setStatus("Choose the item this BOM makes.", "error");
		if (!payload.rows.length) return setStatus("Add at least one item with a quantity.", "error");
		var bad = payload.rows.find(function (r) { return !(Number(r.qty) > 0); });
		if (bad) return setStatus("Enter a quantity for " + ((parts[bad.item_code] || {}).label || bad.item_code) + ".", "error");
		saveBtn.disabled = true;
		saveBtn.classList.add("is-busy");
		setStatus("Saving…", "");
		call(kit === "bundles" ? "save_bundle" : "save_bom", { data: payload }).then(function (r) {
			if (r.unchanged) {
				saveBtn.disabled = false;
				saveBtn.classList.remove("is-busy");
				return setStatus("Nothing changed, so the BOM stays as it is.", "ok");
			}
			/* A BOM saved as a new version goes back to the list, which names the new one. */
			location.href = "/a3solaportal/" + kit + "?saved=" + encodeURIComponent(r.previous ? r.name + " (replaces " + r.previous + ")" : r.name);
		}).catch(function (err) {
			saveBtn.disabled = false;
			saveBtn.classList.remove("is-busy");
			setStatus(err.message, "error");
		});
	});

	renderFields();
	renderLines();
	if (window.a3sCombo) window.a3sCombo.wireAll(form);
})();
