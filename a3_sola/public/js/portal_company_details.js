/* Copyright (c) 2026, Acube Innovations and contributors
 * For license information, please see license.txt
 *
 * Administration > Company Details (www/a3solaportal/company-details, api/company_details).
 */
(function () {
	"use strict";

	var root = document.querySelector("[data-cd]");
	if (!root) return;
	var saveBtn = document.querySelector("[data-cd-save]");
	var status = document.querySelector("[data-cd-status]");
	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : "";
	var data = JSON.parse(document.querySelector("[data-cd-data]").textContent);

	function setStatus(text, tone) {
		status.textContent = text || "";
		status.dataset.tone = tone || "";
		status.hidden = !text;
	}

	function serverMessage(body) {
		try {
			var msgs = JSON.parse((body && body._server_messages) || "[]");
			if (msgs.length) return String(JSON.parse(msgs[0]).message || "").replace(/<[^>]*>/g, "");
		} catch (e) { /* fall through */ }
		return "";
	}

	function call(method, form) {
		return fetch("/api/method/a3_sola.api." + method, {
			method: "POST", credentials: "same-origin",
			headers: { "X-Frappe-CSRF-Token": csrf, "Accept": "application/json" }, body: form
		}).then(function (r) {
			return r.json().catch(function () { return {}; }).then(function (body) {
				if (!r.ok) throw new Error(serverMessage(body) || (r.status === 403 ? "You do not have permission to do that." : "That did not go through. Try again."));
				return body.message;
			});
		});
	}

	function fail(err) {
		setStatus(err instanceof TypeError ? "Could not reach the server. Check your connection and try again." : err.message, "error");
	}

	function el(tag, attrs, text) {
		var node = document.createElement(tag);
		Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, attrs[k]); });
		if (text) node.textContent = text;
		return node;
	}

	function upload(method, kind, file) {
		var form = new FormData();
		form.append("kind", kind);
		if (file) form.append("file", file);
		setStatus(file ? "Uploading…" : "Removing…");
		return call(method, form);
	}

	/* ---- logo, signature, stamp: applied at once */
	root.querySelectorAll("[data-cd-image]").forEach(function (field) {
		var kind = field.dataset.cdImage, input = field.querySelector('input[type="file"]'),
			img = field.querySelector("img"), remove = field.querySelector("[data-cd-image-remove]");
		function send(verb, file) {
			var api = (kind === "logo" ? "letterhead." : "company_details.") + verb;
			upload(api, kind, file).then(function (out) {
				// letterhead answers with every image, company_details with the one.
				if (kind === "logo") out = out.filter(function (i) { return i.kind === kind; })[0];
				img.src = out.src || out.url;
				img.hidden = remove.hidden = !out.url;
				input.value = "";
				setStatus(file ? "Uploaded." : "Removed.", "ok");
			}).catch(function (err) { input.value = ""; fail(err); });
		}
		input.addEventListener("change", function () { if (input.files[0]) send("upload", input.files[0]); });
		remove.addEventListener("click", function () { send("remove"); });
	});

	/* ---- bank and contact rows, drawn from `data` */
	function input(into, row, key, label, type, options) {
		var wrap = el("div", { "class": "a3s-field" }), id = "cd-row-" + (++input.n);
		var box = el(options ? "select" : "input", options ? { id: id } : { id: id, type: type || "text", maxlength: "140" });
		(options || []).forEach(function (o) { box.append(el("option", { value: o }, o)); });
		if (options && !row[key]) row[key] = options[0];
		box.value = row[key] || "";
		box.addEventListener("input", function () { row[key] = box.value; });
		wrap.append(el("label", { "for": id }, label), box);
		into.append(wrap);
	}
	input.n = 0;

	function qrField(into, row) {
		var wrap = el("div", { "class": "a3s-field" }), id = "cd-row-" + (++input.n);
		var img = el("img", { alt: "Payment QR code" });
		var file = el("input", { id: id, type: "file", accept: "image/png,image/jpeg" });
		var remove = el("button", { type: "button", "class": "a3s-btn a3s-btn--secondary a3s-btn--sm" }, "Remove QR");
		function show() {
			if (row.qr_image) img.src = row.qr_image;
			img.hidden = remove.hidden = !row.qr_image;
		}
		file.addEventListener("change", function () {
			if (!file.files[0]) return;
			upload("company_details.upload", "qr", file.files[0]).then(function (out) {
				row.qr_image = out.url;
				file.value = "";
				show();
				setStatus("Uploaded. Save to keep it.", "warn");
			}).catch(function (err) { file.value = ""; fail(err); });
		});
		remove.addEventListener("click", function () { row.qr_image = ""; show(); setStatus("Save to keep the change.", "warn"); });
		wrap.append(el("label", { "for": id }, "Payment QR code"), img, file, remove);
		into.append(wrap);
		show();
	}

	function draw(name) {
		var box = root.querySelector("[data-cd-" + name + "]"), rows = data[name];
		box.textContent = "";
		rows.forEach(function (row, i) {
			var card = el("div", { "class": "a3s-cd__row" }), grid = el("div", { "class": "a3s-form__grid" });
			var foot = el("div", { "class": "a3s-cd__row-foot" });
			if (name === "accounts") {
				input(grid, row, "account_name", "Account name");
				input(grid, row, "bank_name", "Bank");
				input(grid, row, "account_no", "Account number");
				input(grid, row, "branch", "Branch");
				input(grid, row, "ifsc", "IFSC code");
				qrField(grid, row);
				var label = el("label", { "class": "a3s-cd__default" });
				var radio = el("input", { type: "radio", name: "cd-default" });
				radio.checked = !!row.is_default;
				radio.addEventListener("change", function () {
					rows.forEach(function (r) { r.is_default = r === row ? 1 : 0; });
				});
				label.append(radio, document.createTextNode("Default"));
				foot.append(label);
			} else {
				input(grid, row, "contact_type", "Type", "", data.types);
				input(grid, row, "person_name", "Name");
				input(grid, row, "designation", "Designation");
				input(grid, row, "mobile_no", "Mobile", "tel");
				input(grid, row, "email_id", "Email", "email");
				input(grid, row, "available_hours", "Available hours");
				foot.append(el("span"));
			}
			var remove = el("button", { type: "button", "class": "a3s-btn a3s-btn--secondary a3s-btn--sm" }, "Remove");
			remove.addEventListener("click", function () {
				rows.splice(i, 1);
				if (name === "accounts" && row.is_default && rows.length) rows[0].is_default = 1;
				draw(name);
				setStatus("Save to keep the change.", "warn");
			});
			foot.append(remove);
			card.append(grid, foot);
			box.append(card);
		});
	}

	root.querySelectorAll("[data-cd-add]").forEach(function (button) {
		button.addEventListener("click", function () {
			var name = button.dataset.cdAdd;
			data[name].push(name === "accounts" ? { is_default: data[name].length ? 0 : 1 } : {});
			draw(name);
			var added = root.querySelector("[data-cd-" + name + "]").lastElementChild;
			added.querySelector("input, select").focus();
		});
	});
	draw("accounts");
	draw("contacts");

	/* ---- save */
	function collect() {
		var values = {}, address = {};
		root.querySelectorAll("[data-cd-field]").forEach(function (f) { values[f.dataset.cdField] = f.value; });
		root.querySelectorAll("[data-cd-address]").forEach(function (f) { address[f.dataset.cdAddress] = f.value; });
		return { values: values, address: address, accounts: data.accounts, contacts: data.contacts };
	}

	var saved = JSON.stringify(collect());
	window.addEventListener("beforeunload", function (e) {
		if (JSON.stringify(collect()) !== saved) { e.preventDefault(); e.returnValue = ""; }
	});

	saveBtn.addEventListener("click", function () {
		saveBtn.disabled = true;
		setStatus("Saving…");
		var sent = collect(), form = new FormData();
		Object.keys(sent).forEach(function (k) { form.append(k, JSON.stringify(sent[k])); });
		var snapshot = JSON.stringify(sent);
		call("company_details.save", form).then(function () {
			saved = snapshot;
			setStatus("Saved.", "ok");
		}).catch(fail).then(function () { saveBtn.disabled = false; });
	});
})();
