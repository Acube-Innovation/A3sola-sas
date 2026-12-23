/* Administration > Roof Types (www/a3solaportal/roof-types, api/roof_types): the company's roof
   types in a table; a row opens a pop-up to change its rates per kW and its structure BOMs by
   panel capacity, and "New roof type" opens the same pop-up blank. */
(function () {
	"use strict";

	var dataEl = document.getElementById("a3s-roof-data");
	if (!dataEl) return;
	var data = JSON.parse(dataEl.textContent || "{}");

	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : "";
	var API = "a3_sola.api.roof_types.";

	var rowsEl = document.querySelector("[data-roof-rows]");
	var emptyEl = document.querySelector("[data-roof-empty]");
	var statusEl = document.querySelector("[data-roof-status]");
	var money = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2 });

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
		return (body && body.exception) ? String(body.exception).split(":").slice(1).join(":").trim() : "";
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

	function setStatus(el, text, tone) {
		el.textContent = text || "";
		el.dataset.tone = tone || "";
		el.hidden = !text;
		if (el.classList.contains("a3s-form__status")) {
			el.classList.toggle("is-error", tone === "error");
			el.classList.toggle("is-success", tone === "ok");
		}
	}

	function kw(n) { return (Math.round(Number(n || 0) * 100) / 100).toString(); }
	function rate(n) { return Number(n) ? money.format(Number(n)) : '<span class="a3s-table__muted">—</span>'; }

	/* ------------------------------------------------------------------ the table */
	function render() {
		var roofs = data.roofs || [];
		emptyEl.hidden = roofs.length > 0;
		rowsEl.parentNode.hidden = !roofs.length;
		rowsEl.innerHTML = roofs.map(function (r, i) {
			var boms = (r.structure_boms || []).map(function (b) {
				return '<span class="a3s-pill a3s-pill--sky" title="' + esc(b.bom) + '">' + esc(kw(b.panel_capacity_kw)) + ' kW</span>';
			}).join("");
			return '<tr tabindex="0" data-i="' + i + '" aria-label="Edit ' + esc(r.roof_type) + '">' +
				'<td><span class="a3s-roofs__name">' + esc(r.roof_type) + '</span><span class="a3s-table__meta">' + esc(r.name) + '</span></td>' +
				'<td class="a3s-num">' + rate(r.mounting_structure_rate_per_kw) + '</td>' +
				'<td class="a3s-num">' + rate(r.installation_rate_per_kw) + '</td>' +
				'<td>' + (boms ? '<div class="a3s-roofs__boms">' + boms + '</div>' : '<span class="a3s-pill a3s-pill--amber">None yet</span>') + '</td>' +
				'<td class="a3s-roofs__hide-sm">' + (r.used ? esc(r.used) + (r.used === 1 ? " record" : " records") : '<span class="a3s-table__muted">—</span>') + '</td></tr>';
		}).join("");
	}

	rowsEl.addEventListener("click", function (e) {
		var tr = e.target.closest("tr[data-i]");
		if (tr) edit((data.roofs || [])[Number(tr.dataset.i)]);
	});
	rowsEl.addEventListener("keydown", function (e) {
		var tr = e.target.closest("tr[data-i]");
		if (tr && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); edit((data.roofs || [])[Number(tr.dataset.i)]); }
	});
	document.querySelector("[data-roof-new]").addEventListener("click", function () { edit(null); });

	/* ------------------------------------------------------------------ the editor */
	function modal(title) {
		var back = document.createElement("div");
		back.className = "a3s-modal";
		back.innerHTML = '<div class="a3s-modal__panel a3s-modal__panel--wide a3s-roofed" role="dialog" aria-modal="true" aria-label="' + esc(title) + '">' +
			'<h3 class="a3s-modal__title">' + esc(title) + '</h3><div data-body></div></div>';
		function close() { back.remove(); document.removeEventListener("keydown", onKey); }
		function onKey(e) { if (e.key === "Escape" && !back.querySelector(".a3s-combo__list:not([hidden])")) close(); }
		document.addEventListener("keydown", onKey);
		back.addEventListener("click", function (e) { if (e.target === back || e.target.closest("[data-close]")) close(); });
		document.body.appendChild(back);
		return { el: back, body: back.querySelector("[data-body]"), close: close };
	}

	function options(list, value, blank) {
		var have = false;
		var html = list.map(function (o) {
			if (o.value === value) have = true;
			return '<option value="' + esc(o.value) + '"' + (o.value === value ? " selected" : "") + '>' + esc(o.label) + '</option>';
		}).join("");
		// The one a roof holds is always offered, though it is no longer a choice.
		if (value && !have) html = '<option value="' + esc(value) + '" selected>' + esc(value) + '</option>' + html;
		return '<option value="">' + esc(blank) + '</option>' + html;
	}

	function field(id, label, input, wide, hint) {
		return '<div class="a3s-field' + (wide ? " a3s-field--wide" : "") + '"><label for="' + id + '">' + label + '</label>' + input +
			(hint ? '<p class="a3s-field__hint">' + hint + '</p>' : "") + '</div>';
	}

	function num(id, name, value, step) {
		return '<input id="' + id + '" name="' + name + '" type="number" min="0" step="' + (step || "0.01") + '" inputmode="decimal" value="' + esc(value || "") + '">';
	}

	function bomRow(row) {
		return '<div class="a3s-roofed__row" data-bom-row>' +
			'<input type="number" min="0" step="0.01" inputmode="decimal" placeholder="kW" aria-label="Panel capacity in kW" data-kw value="' + esc(row.panel_capacity_kw ? kw(row.panel_capacity_kw) : "") + '">' +
			'<div class="a3s-combo a3s-combo--field" data-combo><select aria-label="Structure BOM" data-bom>' + options(data.boms || [], row.bom || "", "Choose a BOM") + '</select></div>' +
			'<input type="text" placeholder="Remarks" aria-label="Remarks" data-remarks value="' + esc(row.remarks || "") + '">' +
			'<button type="button" class="a3s-icon-btn a3s-icon-btn--danger" aria-label="Remove this BOM" data-bom-remove><svg class="a3s-ic" aria-hidden="true"><use href="#ic-trash"></use></svg></button></div>';
	}

	function edit(roof) {
		var r = roof || {};
		var m = modal(roof ? "Edit " + r.roof_type : "New roof type");
		var boms = (r.structure_boms || []).slice();
		m.body.innerHTML =
			'<div class="a3s-form__grid">' +
				field("roof-name", 'Roof type <span class="a3s-req">*</span>', '<input id="roof-name" name="roof_type" required value="' + esc(r.roof_type || "") + '">', true) +
				field("roof-area", "Area per kW (sq ft)", num("roof-area", "area_per_kw_sqft", r.area_per_kw_sqft)) +
				field("roof-tilt", "Typical tilt (degrees)", num("roof-tilt", "typical_tilt_degrees", r.typical_tilt_degrees || (roof ? "" : 11))) +
			'</div>' +
			'<h4 class="a3s-roofed__part">Mounting structure</h4>' +
			'<div class="a3s-form__grid">' +
				field("roof-mrate", "Rate per kW (₹)", num("roof-mrate", "mounting_structure_rate_per_kw", r.mounting_structure_rate_per_kw)) +
				'<div class="a3s-field a3s-combo a3s-combo--field" data-combo><label for="roof-make">Make</label><select id="roof-make" name="mounting_structure_make">' +
					options(data.makes || [], r.mounting_structure_make || "", "No make") + '</select></div>' +
				field("roof-mspec", "Specification", '<textarea id="roof-mspec" name="mounting_structure_specification">' + esc(r.mounting_structure_specification || "") + '</textarea>', true) +
			'</div>' +
			'<h4 class="a3s-roofed__part">Installation</h4>' +
			'<div class="a3s-form__grid">' +
				field("roof-irate", "Rate per kW (₹)", num("roof-irate", "installation_rate_per_kw", r.installation_rate_per_kw)) +
				field("roof-ispec", "Specification", '<textarea id="roof-ispec" name="installation_specification">' + esc(r.installation_specification || "") + '</textarea>', true) +
			'</div>' +
			'<h4 class="a3s-roofed__part">Structure BOMs</h4>' +
			'<p class="a3s-field__hint">A project on this roof takes the BOM for its panel capacity, else the next larger, else the largest. ' +
				'Make one under <a href="/a3solaportal/boms">BOMs</a>; it has to be submitted.</p>' +
			'<div class="a3s-roofed__rows" data-bom-rows></div>' +
			'<button type="button" class="a3s-textlink" data-bom-add>+ Add a capacity</button>' +
			'<div class="a3s-roofed__actions">' +
				'<button type="button" class="a3s-btn a3s-btn--primary" data-save><svg class="a3s-ic" aria-hidden="true"><use href="#ic-save"></use></svg><span>' + (roof ? "Save changes" : "Create roof type") + '</span></button>' +
				'<button type="button" class="a3s-btn a3s-btn--ghost" data-close>Cancel</button>' +
				(roof && !r.used ? '<button type="button" class="a3s-btn a3s-btn--ghost a3s-roofed__delete" data-delete><svg class="a3s-ic" aria-hidden="true"><use href="#ic-trash"></use></svg><span>Delete</span></button>' : "") +
				'<p class="a3s-form__status" data-status role="status" aria-live="polite"></p>' +
			'</div>';

		var list = m.body.querySelector("[data-bom-rows]");
		var status = m.body.querySelector("[data-status]");
		function drawRows() {
			list.innerHTML = boms.length
				? '<div class="a3s-roofed__row a3s-roofed__row--head" aria-hidden="true"><span>kW</span><span>BOM</span><span>Remarks</span><span></span></div>' + boms.map(bomRow).join("")
				: '<p class="a3s-roofed__none">No structure BOMs yet. Projects on this roof will have their structure chosen by hand.</p>';
			if (window.a3sCombo) window.a3sCombo.wireAll(list);
		}
		function readRows() {
			return Array.prototype.map.call(list.querySelectorAll("[data-bom-row]"), function (el) {
				return { panel_capacity_kw: el.querySelector("[data-kw]").value, bom: el.querySelector("[data-bom]").value,
					remarks: el.querySelector("[data-remarks]").value };
			});
		}
		drawRows();
		if (window.a3sCombo) window.a3sCombo.wireAll(m.body);

		m.body.querySelector("[data-bom-add]").addEventListener("click", function () {
			boms = readRows();
			boms.push({});
			drawRows();
			var rows = list.querySelectorAll("[data-kw]");
			if (rows.length) rows[rows.length - 1].focus();
		});
		list.addEventListener("click", function (e) {
			var btn = e.target.closest("[data-bom-remove]");
			if (!btn) return;
			var all = Array.prototype.slice.call(list.querySelectorAll("[data-bom-row]"));
			boms = readRows();
			boms.splice(all.indexOf(btn.closest("[data-bom-row]")), 1);
			drawRows();
		});

		function busy(btn, on) { btn.disabled = on; btn.classList.toggle("is-busy", on); }

		var saveBtn = m.body.querySelector("[data-save]");
		saveBtn.addEventListener("click", function () {
			var payload = { name: r.name || "", structure_boms: readRows().filter(function (b) { return b.bom || Number(b.panel_capacity_kw); }) };
			Array.prototype.forEach.call(m.body.querySelectorAll(".a3s-form__grid [name]"), function (el) { payload[el.name] = el.value; });
			if (!payload.roof_type.trim()) { setStatus(status, "Give the roof type a name.", "error"); return; }
			var missing = payload.structure_boms.filter(function (b) { return !b.bom || !(Number(b.panel_capacity_kw) > 0); });
			if (missing.length) { setStatus(status, "Each structure BOM needs a capacity in kW and a BOM.", "error"); return; }
			busy(saveBtn, true);
			setStatus(status, "Saving…", "");
			call("save", { roof: payload }).then(function (res) {
				data = res.data;
				render();
				m.close();
				setStatus(statusEl, (roof ? "Saved " : "Created ") + payload.roof_type.trim() + ".", "ok");
			}).catch(function (err) {
				busy(saveBtn, false);
				setStatus(status, err.message, "error");
			});
		});

		var delBtn = m.body.querySelector("[data-delete]");
		if (delBtn) delBtn.addEventListener("click", function () {
			window.a3sConfirm({ title: "Delete this roof type?", text: "Delete the roof type " + r.roof_type + "? This cannot be undone.", ok: "Delete", danger: true }).then(function (yes) {
				if (!yes) return;
				busy(delBtn, true);
				call("delete", { name: r.name }).then(function (res) {
					data = res;
					render();
					m.close();
					setStatus(statusEl, "Deleted " + r.roof_type + ".", "ok");
				}).catch(function (err) {
					busy(delBtn, false);
					setStatus(status, err.message, "error");
				});
			});
		});

		var first = m.body.querySelector("#roof-name");
		if (first) first.focus();
	}

	render();
})();
