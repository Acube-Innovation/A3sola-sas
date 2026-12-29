/* Copyright (c) 2026, Acube Innovations and contributors
 * For license information, please see license.txt
 *
 * Administration > Quotation Format (www/a3solaportal/quotation-format, api/quotation_format).
 * Save and Preview post the same form; Preview shows the PDF it would make without saving.
 */
(function () {
	"use strict";

	var form = document.querySelector("[data-qf-form]");
	if (!form) return;
	var saveBtn = document.querySelector("[data-qf-save]");
	var previewBtn = document.querySelector("[data-qf-preview]");
	var frame = document.querySelector("[data-qf-frame]");
	var view = document.querySelector("[data-qf-view]");
	var layoutSelect = document.querySelector("[data-qf-layout-choice]");
	var status = document.querySelector("[data-qf-status]");
	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : "";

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

	/* The response of an API method; a refusal becomes an Error with the server's words. */
	function post(method, args) {
		return fetch("/api/method/a3_sola.api.quotation_format." + method, {
			method: "POST", credentials: "same-origin",
			headers: { "X-Frappe-CSRF-Token": csrf, "Content-Type": "application/json" },
			body: JSON.stringify(args)
		}).then(function (r) {
			if (r.ok) return r;
			return r.json().catch(function () { return {}; }).then(function (body) {
				throw new Error(serverMessage(body) || (r.status === 403 ? "You do not have permission to do that." : "That did not go through. Try again."));
			});
		});
	}

	function fail(err) {
		setStatus(err instanceof TypeError ? "Could not reach the server. Check your connection and try again." : err.message, "error");
	}

	function collect() {
		var values = {}, bank = {};
		form.querySelectorAll("[data-qf]").forEach(function (f) {
			values[f.dataset.qf] = f.type === "checkbox" ? (f.checked ? 1 : 0) : f.value;
		});
		form.querySelectorAll("[data-qf-bank]").forEach(function (f) { bank[f.dataset.qfBank] = f.value; });
		return { values: values, bank: bank, layout: layoutSelect.value };
	}

	/* A setting of the other layout is out of the way, not lost: it still posts. */
	function showLayout() {
		form.querySelectorAll("[data-qf-layout]").forEach(function (s) {
			s.hidden = s.dataset.qfLayout !== "both" && s.dataset.qfLayout !== layoutSelect.value;
		});
	}
	layoutSelect.addEventListener("change", showLayout);
	showLayout();

	/* ---- lists as rows: add, edit, move, remove. The field's textarea keeps the value. */

	function el(tag, attrs, text) {
		var node = document.createElement(tag);
		Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, attrs[k]); });
		if (text) node.textContent = text;
		return node;
	}

	function button(text, label, onClick) {
		var b = el("button", { type: "button", "class": "a3s-btn a3s-btn--secondary a3s-btn--sm", "aria-label": label }, text);
		b.addEventListener("click", onClick);
		return b;
	}

	/* The up, down and remove buttons of `items[i]`. */
	function rowButtons(into, items, i, what, redraw) {
		function move(to) {
			items.splice(to, 0, items.splice(i, 1)[0]);
			redraw(true);
		}
		var up = button("↑", "Move " + what + " up", function () { move(i - 1); });
		var down = button("↓", "Move " + what + " down", function () { move(i + 1); });
		up.disabled = i === 0;
		down.disabled = i === items.length - 1;
		into.append(up, down, button("Remove", "Remove " + what, function () { items.splice(i, 1); redraw(true); }));
	}

	/* Rows for the lines of `text` in `box`; `change` takes the new text. With `indent`, a line
	   can be a sub-point: two leading spaces. */
	function lineRows(box, text, indent, emptyHint, change) {
		var rows = text.split("\n").filter(function (l) { return l.trim(); }).map(function (l) {
			return { text: l.trim(), sub: indent && /^(\s\s|\t)/.test(l) };
		});
		function write() {
			change(rows.filter(function (r) { return r.text.trim(); }).map(function (r) {
				return (r.sub ? "  " : "") + r.text.trim();
			}).join("\n"));
		}
		function draw(changed) {
			box.textContent = "";
			rows.forEach(function (row, i) {
				var line = el("div", { "class": "a3s-qf__row" });
				var input = el("textarea", { rows: "2", "aria-label": "Point " + (i + 1) });
				input.value = row.text;
				input.addEventListener("input", function () { row.text = input.value.replace(/\n/g, " "); write(); });
				line.append(input);
				if (indent) {
					var label = el("label", { "class": "a3s-qf__check" });
					var check = el("input", { type: "checkbox" });
					check.checked = row.sub;
					check.addEventListener("change", function () { row.sub = check.checked; write(); });
					label.append(check, document.createTextNode("Sub-point"));
					line.append(label);
				}
				rowButtons(line, rows, i, "point " + (i + 1), draw);
				box.append(line);
			});
			if (!rows.length && emptyHint) box.append(el("p", { "class": "a3s-field__hint" }, emptyHint));
			box.append(button("+ Add", "Add a point", function () {
				rows.push({ text: "", sub: false });
				draw(false);
				box.querySelectorAll("textarea")[rows.length - 1].focus();
			}));
			if (changed) write();
		}
		draw(false);
	}

	var editors = [];
	form.querySelectorAll("[data-qf-rows]").forEach(function (field) {
		var box = el("div", { "class": "a3s-qf__rows" });
		field.hidden = true;
		field.after(box);
		var hint = field.dataset["default"] ? "Nothing here: the default prints. To leave a section off, untick it under Sections shown." : "";
		editors.push(function () {
			lineRows(box, field.value, field.dataset.qf === "terms" || field.dataset.qf === "schedule", hint, function (text) { field.value = text; });
		});
	});

	var sectionsField = form.querySelector('[data-qf="sections"]');
	var sectionsBox = form.querySelector("[data-qf-sections]");
	function drawSections() {
		var list = JSON.parse(sectionsField.value || "[]");
		function write() { sectionsField.value = JSON.stringify(list); }
		function draw(changed) {
			sectionsBox.textContent = "";
			list.forEach(function (section, i) {
				var card = el("div", { "class": "a3s-qf__own-section" });
				var head = el("div", { "class": "a3s-qf__row" });
				var title = el("input", { type: "text", "aria-label": "Heading of section " + (i + 1), placeholder: "Heading", maxlength: "100" });
				title.value = section.title;
				title.addEventListener("input", function () { section.title = title.value; write(); });
				head.append(title);
				rowButtons(head, list, i, "section " + (i + 1), draw);
				var rows = el("div", { "class": "a3s-qf__rows" });
				card.append(head, rows);
				sectionsBox.append(card);
				lineRows(rows, section.text, true, "", function (text) { section.text = text; write(); });
			});
			sectionsBox.append(button("+ Add a section", "Add a section", function () {
				list.push({ title: "", text: "" });
				draw(false);
				sectionsBox.querySelectorAll('input[type="text"]')[list.length - 1].focus();
			}));
			if (changed) write();
		}
		draw(false);
	}
	editors.push(drawSections);

	/* A built-in section is removed by unticking its hidden box, and added back the same way. */
	form.querySelectorAll("[data-qf-toggle]").forEach(function (toggle) {
		var card = toggle.closest("section"), box = toggle.previousElementSibling;
		function draw() {
			card.classList.toggle("is-removed", !box.checked);
			toggle.textContent = box.checked ? "Remove" : "Add back";
		}
		toggle.addEventListener("click", function () {
			box.checked = !box.checked;
			draw();
			setStatus("Save to keep the change.", "warn");
		});
		editors.push(draw);
	});

	form.querySelectorAll("[data-qf-image]").forEach(function (field) {
		var kind = field.dataset.qfImage, input = field.querySelector('input[type="file"]'),
			img = field.querySelector("img"), remove = field.querySelector("[data-qf-image-remove]");
		function send(method, file) {
			var data = new FormData();
			data.append("kind", kind);
			if (file) data.append("file", file);
			setStatus(file ? "Uploading…" : "Removing…");
			fetch("/api/method/a3_sola.api.letterhead." + method, {
				method: "POST", headers: { "X-Frappe-CSRF-Token": csrf, "Accept": "application/json" }, body: data,
			}).then(function (r) {
				return r.json().catch(function () { return {}; }).then(function (body) {
					if (!r.ok) throw new Error(serverMessage(body) || (r.status === 403 ? "You do not have permission to do that." : "That did not go through. Try again."));
					var now = body.message.filter(function (i) { return i.kind === kind; })[0];
					img.src = now.url;
					img.hidden = remove.hidden = !now.url;
					input.value = "";
					setStatus(file ? "Uploaded." : "Removed.", "ok");
				});
			}).catch(function (err) { input.value = ""; fail(err); });
		}
		input.addEventListener("change", function () { if (input.files[0]) send("upload", input.files[0]); });
		remove.addEventListener("click", function () { send("remove"); });
	});

	function drawEditors() { editors.forEach(function (draw) { draw(); }); }
	drawEditors();

	var saved = JSON.stringify(collect());
	window.addEventListener("beforeunload", function (e) {
		if (JSON.stringify(collect()) !== saved) { e.preventDefault(); e.returnValue = ""; }
	});

	form.addEventListener("click", function (e) {
		var reset = e.target.closest("[data-qf-reset]");
		if (!reset) return;
		reset.closest("section").querySelectorAll("[data-qf]").forEach(function (f) {
			if (f.type === "checkbox") f.checked = f.dataset.default === "1";
			else f.value = f.dataset.default;
		});
		drawEditors();
		setStatus("Default put back. Save to keep it.", "warn");
	});

	saveBtn.addEventListener("click", function () {
		saveBtn.disabled = true;
		setStatus("Saving…");
		var sent = collect();
		post("save", sent).then(function (r) { return r.json(); }).then(function (body) {
			saved = JSON.stringify(sent);
			var sections = form.querySelectorAll("[data-qf-section]");
			body.message.sections.forEach(function (s, i) { sections[i].querySelector("[data-qf-own]").hidden = !s.custom; });
			setStatus("Saved. Quotations now print this way.", "ok");
		}).catch(fail).then(function () { saveBtn.disabled = false; });
	});

	function closeView() {
		if (view.hidden) return;
		view.hidden = true;
		document.body.style.overflow = "";
		previewBtn.focus();
	}
	view.querySelector("[data-qf-close]").addEventListener("click", closeView);
	document.addEventListener("keydown", function (e) { if (e.key === "Escape") closeView(); });

	var url;
	if (previewBtn) previewBtn.addEventListener("click", function () {
		previewBtn.disabled = true;
		setStatus("Making the preview…");
		var args = collect();
		args.document = document.querySelector("[data-qf-document]").value;
		post("preview", args).then(function (r) { return r.blob(); }).then(function (blob) {
			if (url) URL.revokeObjectURL(url);
			url = URL.createObjectURL(new Blob([blob], { type: "application/pdf" }));
			frame.src = url;
			view.hidden = false;
			view.querySelector("[data-qf-close]").focus();
			document.body.style.overflow = "hidden";
			setStatus("");
		}).catch(fail).then(function () { previewBtn.disabled = false; });
	});
})();
