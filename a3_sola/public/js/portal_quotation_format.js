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
		form.querySelectorAll("[data-qf-section]").forEach(function (s) {
			s.hidden = s.dataset.qfLayout !== "both" && s.dataset.qfLayout !== layoutSelect.value;
		});
	}
	layoutSelect.addEventListener("change", showLayout);
	showLayout();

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
