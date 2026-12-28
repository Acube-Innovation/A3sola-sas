/* Administration > Items: one Item's editor (a3_sola.api.portal_catalog.item / save_item). The
   Item card asks the same for every item; the Specification card asks what its kind needs - a
   panel's make, Wp and DCR, an inverter's make, model, kW, phase and topology, a meter's make,
   amps, phase and voltage - and changes as soon as another group is chosen. */
(function () {
	"use strict";

	var API = "a3_sola.api.portal_catalog.";
	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : "";
	var data = JSON.parse(document.getElementById("a3s-item-data").textContent);
	var v = data.values;
	var form = document.querySelector("[data-item-form]");
	var status = form.querySelector("[data-status]");
	var saveBtn = form.querySelector("[data-save]");
	var specCard = document.querySelector("[data-spec-card]");
	var KIND_NAME = { panel: "Panel", inverter: "Inverter", meter: "Meter" };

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
	var statusTimer;
	function setStatus(text, tone) {
		clearTimeout(statusTimer);
		if (tone === "ok") statusTimer = setTimeout(function () { status.hidden = true; }, 4000);
		status.textContent = text || "";
		status.dataset.tone = tone || "";
		status.hidden = !text;
	}

	/* ------------------------------------------------------------------ fields */
	var uid = 0;
	function field(label, control, opts) {
		opts = opts || {};
		return '<div class="a3s-field' + (opts.wide ? " a3s-field--wide" : "") + (opts.combo ? " a3s-combo a3s-combo--field" : "") + '"' +
			(opts.combo ? " data-combo" : "") + (opts.add ? ' data-combo-add="' + opts.add + '"' : "") + (opts.show ? ' data-show-when="' + opts.show + '"' : "") + ">" +
			'<label for="' + opts.id + '">' + esc(label) + (opts.req ? ' <span class="a3s-req">*</span>' : "") + "</label>" + control +
			(opts.hint ? '<p class="a3s-field__hint">' + esc(opts.hint) + "</p>" : "") + "</div>";
	}
	function input(name, value, opts) {
		opts = opts || {};
		var id = "fld-" + name + "-" + (++uid);
		return field(opts.label, '<input id="' + id + '" name="' + name + '" type="' + (opts.type || "text") + '"' +
			(opts.step ? ' step="' + opts.step + '" min="0"' : "") + (opts.placeholder ? ' placeholder="' + esc(opts.placeholder) + '"' : "") +
			' value="' + esc(value == null ? "" : value) + '"' + (opts.req ? " required" : "") + ">", Object.assign({ id: id }, opts));
	}
	function select(name, value, choices, opts) {
		opts = opts || {};
		var id = "fld-" + name + "-" + (++uid);
		var html = '<select id="' + id + '" name="' + name + '"' + (opts.req ? " required" : "") + ">" +
			'<option value="">' + esc(opts.blank || "—") + "</option>" +
			choices.map(function (c) {
				var val = typeof c === "string" ? c : c.value, lab = typeof c === "string" ? c : c.label;
				return '<option value="' + esc(val) + '"' + (String(val) === String(value || "") ? " selected" : "") + ">" + esc(lab) + "</option>";
			}).join("") + "</select>";
		return field(opts.label, html, Object.assign({ id: id }, opts));
	}
	function check(name, value, label, opts) {
		var id = "fld-" + name + "-" + (++uid);
		return '<div class="a3s-field a3s-cat__check' + (opts && opts.wide ? " a3s-field--wide" : "") + '"><label class="a3s-check" for="' + id + '">' +
			'<input type="checkbox" id="' + id + '" name="' + name + '"' + (Number(value) ? " checked" : "") + "> " + esc(label) + "</label>" +
			(opts && opts.hint ? '<p class="a3s-field__hint">' + esc(opts.hint) + "</p>" : "") + "</div>";
	}
	function textarea(name, value, label) {
		var id = "fld-" + name + "-" + (++uid);
		return field(label, '<textarea id="' + id + '" name="' + name + '" rows="3">' + esc(value || "") + "</textarea>", { id: id, wide: true });
	}

	function kindOf(group) {
		var g = data.groups.find(function (x) { return x.value === group; });
		return g ? g.kind : null;
	}

	function renderItem() {
		var html = input("item_name", v.item_name, { label: "Item name", req: true, placeholder: "e.g. Waaree 550 Wp TOPCon" });
		if (!data.name) html += input("item_code", "", { label: "Item code", hint: "Leave blank to use the name." });
		html += select("item_group", v.item_group, data.groups, { label: "Item group", req: true, combo: true, blank: "Choose a group" });
		html += select("stock_uom", v.stock_uom, data.uoms, { label: "Unit", req: true, combo: true, blank: "Choose a unit" });
		html += input("selling_rate", v.selling_rate || "", { label: "Selling rate (₹)", type: "number", step: "any", hint: "Per " + (v.stock_uom || "unit") + ", before GST." });
		html += data.hsn.length
			? select("gst_hsn_code", v.gst_hsn_code, data.hsn, { label: "HSN code", combo: true })
			: input("gst_hsn_code", v.gst_hsn_code, { label: "HSN code" });
		html += textarea("description", (v.description || "").replace(/<[^>]*>/g, ""), "Description");
		html += check("is_stock_item", v.is_stock_item, "Keep in stock", { hint: "Untick for a service or a bundle." });
		if (data.name) html += check("disabled", v.disabled, "Disabled", { hint: "A disabled item is no longer offered." });
		form.querySelector("[data-item-fields]").innerHTML = html;
	}

	function renderSpec(kind) {
		var fields = data.spec_fields[kind || ""] || [];
		specCard.querySelector("[data-spec-title]").textContent = (KIND_NAME[kind] ? KIND_NAME[kind] + " " : "") + "Specification";
		var html = fields.map(function (f) {
			var s = data.specs[f], label = s.label;
			if (f === "make") return select(f, v[f], data.makes, { label: "Make", combo: true, add: "make" });
			if (f === "model") return select(f, v[f], data.models, { label: "Inverter model", combo: true, hint: "Form 2 and Form 3 find this inverter's papers through its model." });
			if (f === "capacity") return input(f, v[f], { label: "Capacity", hint: data.capacity_hint[kind] || "" });
			if (f === "is_dcr") return check(f, v[f], "DCR panel (Domestic Content Requirement)");
			if (f === "dcr_certificate_no") return input(f, v[f], { label: label, show: "is_dcr" });
			if (s.fieldtype === "Select") return select(f, v[f], s.options, { label: label });
			if (s.fieldtype === "Small Text") return textarea(f, v[f], label);
			return input(f, v[f], { label: label });
		}).join("");
		specCard.querySelector("[data-spec-fields]").innerHTML = html;
		showWhen();
		if (window.a3sCombo) window.a3sCombo.wireAll(specCard);
	}

	function showWhen() {
		specCard.querySelectorAll("[data-show-when]").forEach(function (el) {
			var box = form.querySelector('[name="' + el.dataset.showWhen + '"]');
			el.hidden = !(box && box.checked);
		});
	}

	/* The values on screen, kept as the group changes so nothing typed is lost. */
	function collect() {
		form.querySelectorAll("[name]").forEach(function (el) {
			v[el.name] = el.type === "checkbox" ? (el.checked ? 1 : 0) : el.value;
		});
	}

	function papersNote(kind) {
		var note = document.querySelector("[data-papers-note]");
		if (!note) return;
		var savedCard = document.querySelector("[data-attach]");
		/* A saved item keeps the card it was saved with until it is saved again in its new group. */
		if (savedCard) { note.hidden = true; return; }
		note.hidden = false;
		note.querySelector("[data-papers-text]").textContent = kind
			? (data.name ? "Save the item in this group, then attach its data sheet, test certificate and warranty card here."
				: "Save the item first, then attach its data sheet, test certificate and warranty card here.")
			: "Panels, inverters and meters keep their data sheet, test certificate and warranty card here. Choose one of their groups to add them.";
	}

	renderItem();
	renderSpec(data.kind);
	if (window.a3sCombo) window.a3sCombo.wireAll(form);
	papersNote(data.kind);

	form.addEventListener("change", function (e) {
		if (e.target.name === "item_group") {
			collect();
			var kind = kindOf(e.target.value);
			renderSpec(kind);
			papersNote(kind);
		}
		if (e.target.name === "is_dcr") showWhen();
		if (e.target.name === "stock_uom") {
			var hint = form.querySelector('[name="selling_rate"]').closest(".a3s-field").querySelector(".a3s-field__hint");
			if (hint) hint.textContent = "Per " + (e.target.value || "unit") + ", before GST.";
		}
	});

	/* "+ Add a new make" in the Make list (portal_combo.js): its name and type asked under the
	   field, the type filled in from the item group, then saved and chosen. */
	var makePanel = null, buildSelect = select;
	form.addEventListener("a3s:combo-add", function (e) {
		var select = e.target;
		if (select.name !== "make") return;
		var group = form.querySelector('[name="item_group"]').value;
		var guess = { panel: "Module", inverter: "Inverter", meter: "Energy Meter" }[kindOf(group)] ||
			(data.make_types.indexOf(group) !== -1 ? group : "");
		var wrap = select.closest("[data-combo]");
		if (makePanel) makePanel.remove();
		var panel = makePanel = document.createElement("div");
		panel.className = "a3s-section-add";
		panel.innerHTML = '<div class="a3s-section-add__grid">' +
			input("new_make", e.detail.query, { label: "Make name" }) +
			buildSelect("new_make_type", guess, data.make_types, { label: "Type", blank: "Choose a type" }) +
			'</div><div class="a3s-section-add__actions"><button type="button" class="a3s-btn a3s-btn--primary" data-add>Add make</button>' +
			'<button type="button" class="a3s-btn a3s-btn--ghost" data-cancel>Cancel</button></div>';
		wrap.parentNode.insertBefore(panel, wrap.nextSibling);
		/* Not the item's own fields: without a name, collect() leaves them out. */
		var name = panel.querySelector('[name="new_make"]'), type = panel.querySelector('[name="new_make_type"]');
		name.removeAttribute("name");
		type.removeAttribute("name");
		(name.value ? type : name).focus();
		var add = panel.querySelector("[data-add]");
		panel.querySelector("[data-cancel]").addEventListener("click", function () { panel.remove(); });
		/* Enter adds the make, never submits the item round it. */
		panel.addEventListener("keydown", function (ev) {
			if (ev.key === "Enter" && ev.target.tagName !== "BUTTON") { ev.preventDefault(); add.click(); }
		});
		add.addEventListener("click", function () {
			if (!name.value.trim()) return setStatus("Enter the make's name.", "error");
			if (!type.value) return setStatus("Choose the make's type.", "error");
			add.disabled = true;
			setStatus("Adding…", "");
			call("add_make", { make_name: name.value, component_type: type.value }).then(function (make) {
				if (!data.makes.some(function (m) { return m.value === make.value; })) {
					data.makes.push(make);
					select.add(new Option(make.label, make.value));
				}
				panel.remove();
				select.value = make.value;
				select.dispatchEvent(new Event("change", { bubbles: true }));
				setStatus("Make " + make.label + " added.", "ok");
			}).catch(function (err) { add.disabled = false; setStatus(err.message, "error"); });
		});
	});

	form.addEventListener("submit", function (e) {
		e.preventDefault();
		collect();
		if (!(v.item_name || "").trim()) return setStatus("Enter the item's name.", "error");
		if (!v.item_group) return setStatus("Choose the item group.", "error");
		if (!v.stock_uom) return setStatus("Choose the unit.", "error");
		var payload = { name: data.name };
		Object.keys(v).forEach(function (k) { payload[k] = v[k]; });
		saveBtn.disabled = true;
		saveBtn.classList.add("is-busy");
		setStatus("Saving…", "");
		call("save_item", { data: payload }).then(function (r) {
			/* Back on the item, now saved: its papers card shows for a panel, inverter or meter. */
			location.href = "/a3solaportal/items/edit?name=" + encodeURIComponent(r.name) + "&saved=1";
		}).catch(function (err) {
			saveBtn.disabled = false;
			saveBtn.classList.remove("is-busy");
			setStatus(err.message, "error");
		});
	});

	if (new URLSearchParams(location.search).get("saved")) {
		setStatus("Saved.", "ok");
		history.replaceState(null, "", location.pathname + "?name=" + encodeURIComponent(data.name));
	}
})();
