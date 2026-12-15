/* Copyright (c) 2026, Acube Innovations and contributors
 * For license information, please see license.txt
 *
 * Before a task is completed: the details its documents print that are still empty
 * (api/task_fields), asked for in a dialog - filled there, or left, the documents then printing
 * a blank. window.a3sTaskFields({installation, task_code} or {slug, name}, form) resolves true to
 * go on completing, false when the user cancels; `form` adds the page's own empty fields. Never a
 * gate: a failed check goes on.
 */
(function () {
	"use strict";

	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : (window.csrf_token || "");

	function esc(s) {
		return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
			return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
		});
	}

	function serverMessage(body) {
		try {
			var msgs = JSON.parse((body && body._server_messages) || "[]");
			if (msgs.length) return String(JSON.parse(msgs[msgs.length - 1]).message || "").replace(/<[^>]*>/g, "");
		} catch (e) { /* fall through */ }
		return "";
	}

	function call(method, args) {
		return fetch("/api/method/a3_sola.api.task_fields." + method, {
			method: "POST", credentials: "same-origin",
			headers: { "X-Frappe-CSRF-Token": csrf, "Accept": "application/json", "Content-Type": "application/json" },
			body: JSON.stringify(args),
		}).then(function (r) {
			return r.json().catch(function () { return {}; }).then(function (body) {
				if (!r.ok) throw new Error(serverMessage(body) || "That did not save. Try again.");
				return body.message;
			});
		});
	}

	function input(f, i) {
		var id = 'id="a3s-tf-' + i + '" name="f' + i + '"';
		if (f.fieldtype === "Select") {
			return "<select " + id + '><option value=""></option>' +
				f.options.map(function (o) { return "<option>" + esc(o) + "</option>"; }).join("") + "</select>";
		}
		if (f.fieldtype === "Small Text") return "<textarea " + id + ' rows="2"></textarea>';
		if (f.fieldtype === "Date") return "<input " + id + ' type="date">';
		if (f.fieldtype === "Data") return "<input " + id + ' type="text">';
		return "<input " + id + ' type="number" step="any">';
	}

	/* The form's own fields still empty: plain inputs of fields that apply (not hidden by an
	   answer), on any step. Files, ticks and record pickers are left to the form. */
	function emptyOf(form, printed) {
		var out = [];
		Array.prototype.forEach.call(form ? form.querySelectorAll(".a3s-field") : [], function (field) {
			var panel = field.closest(".a3s-wizard__panel");
			if (field.hidden || (panel && panel.hidden)) return;
			var el = field.querySelector("input:not([type=hidden]):not([type=search]):not([type=checkbox]):not([type=radio]):not([type=file]), select, textarea");
			var label = field.querySelector("label");
			if (!el || !label || !el.name || el.disabled || el.readOnly || String(el.value || "").trim()) return;
			out.push({ label: label.textContent.replace("*", "").trim(), documents: printed[el.name] || [], source: el });
		});
		return out;
	}

	function ask(args, fields, resolve) {
		var back = document.createElement("div");
		back.className = "a3s-modal";
		back.innerHTML = '<div class="a3s-modal__panel" role="dialog" aria-modal="true" aria-label="Details still missing">' +
			'<h3 class="a3s-modal__title">Details still missing</h3>' +
			'<p class="a3s-cascade__text">These details are not filled in yet. Fill them here, or go on without them - ' +
			"a document named under a field will then print a blank there.</p>" +
			'<form class="a3s-form a3s-modal__form">' +
			fields.map(function (f, i) {
				return '<div class="a3s-field"><label for="a3s-tf-' + i + '">' + esc(f.label) + "</label>" +
					(f.source ? "<span data-slot></span>" : input(f, i)) +
					(f.documents.length ? '<p class="a3s-field__hint">Left empty, blank on: ' + esc(f.documents.join(", ")) + "</p>" : "") + "</div>";
			}).join("") +
			'<div class="a3s-form__actions"><button type="submit" class="a3s-btn a3s-btn--primary">Save and continue</button>' +
			'<button type="button" class="a3s-btn a3s-btn--ghost" data-skip>Continue without filling</button>' +
			'<button type="button" class="a3s-btn a3s-btn--ghost" data-close>Cancel</button></div>' +
			'<p class="a3s-form__status" data-status role="status" aria-live="polite"></p></form></div>';
		var form = back.querySelector("form"), status = back.querySelector("[data-status]");
		/* A field of the page's form is asked with a copy of its own input (its type, its choices). */
		fields.forEach(function (f, i) {
			if (!f.source) return;
			var copy = f.source.cloneNode(true);
			copy.id = "a3s-tf-" + i; copy.name = "f" + i; copy.required = false;
			form.children[i].querySelector("[data-slot]").replaceWith(copy);
		});
		function done(go) { back.remove(); document.removeEventListener("keydown", onKey); resolve(go); }
		function onKey(e) { if (e.key === "Escape") done(false); }
		document.addEventListener("keydown", onKey);
		back.addEventListener("click", function (e) {
			if (e.target === back || e.target.closest("[data-close]")) done(false);
			else if (e.target.closest("[data-skip]")) done(true);
		});
		document.body.appendChild(back);
		var go = form.querySelector('[type="submit"]');
		form.elements.f0.focus();
		form.addEventListener("submit", function (e) {
			e.preventDefault();
			var values = [];
			fields.forEach(function (f, i) {
				var v = form.elements["f" + i].value.trim();
				if (!v) return;
				if (!f.source) { values.push({ doctype: f.doctype, fieldname: f.fieldname, value: v }); return; }
				/* Into the page's form, which saves it; told, so what follows the field follows. */
				f.source.value = v;
				f.source.dispatchEvent(new Event("input", { bubbles: true }));
				f.source.dispatchEvent(new Event("change", { bubbles: true }));
			});
			if (!values.length) { done(true); return; }
			go.disabled = true; status.classList.remove("is-error"); status.textContent = "Saving…";
			call("fill", Object.assign({ values: values }, args)).then(function () { done(true); }, function (err) {
				go.disabled = false; status.classList.add("is-error"); status.textContent = err.message;
			});
		});
	}

	/* `form`, on a task's own page: its empty fields are asked for too, ahead of the rest. */
	window.a3sTaskFields = function (args, form) {
		return call("missing", args).then(function (r) { return r; }, function () { return { fields: [], printed: {} }; }).then(function (r) {
			var fields = emptyOf(form, r.printed || {}).concat(r.fields || []);
			if (!fields.length) return true;
			return new Promise(function (resolve) { ask(args, fields, resolve); });
		});
	};
})();
