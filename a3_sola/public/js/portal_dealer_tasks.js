/* Copyright (c) 2026, Acube Innovations and contributors
 * For license information, please see license.txt
 *
 * Administration > Dealer Management (www/a3solaportal/dealer-tasks, api/dealer_tasks): a tick per
 * project task, and one that ticks or clears them all. The activity dropdown shows one board
 * column's tasks; tick-all and the count follow it. The dealer dropdown reloads the page with that
 * dealer's settings. Save posts the unticked tasks of every column and the sales controls, for the
 * company or the chosen dealer; Reset drops a dealer's own settings.
 */
(function () {
	"use strict";

	var set = document.querySelector("[data-dt-set]");
	if (!set) return;
	var save = document.querySelector("[data-dt-save]");
	var status = document.querySelector("[data-dt-status]");
	var all = set.querySelector("[data-dt-all]");
	var scope = document.querySelector("[data-dt-scope]");
	var dealer = document.querySelector("[data-dt-dealer]");
	var reset = document.querySelector("[data-dt-reset]");
	var controls = document.querySelector("[data-dt-controls]");
	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : "";

	function boxes() { return Array.prototype.slice.call(set.querySelectorAll("input[data-code]")); }
	function offCodes() { return boxes().filter(function (b) { return !b.checked; }).map(function (b) { return b.dataset.code; }); }
	function shown() { return boxes().filter(function (b) { return !b.closest("li").hidden; }); }
	function controlValues() {
		var out = {};
		controls.querySelectorAll("input[data-control]").forEach(function (b) { out[b.dataset.control] = b.checked ? 1 : 0; });
		return out;
	}
	function state() { return JSON.stringify([offCodes(), controlValues()]); }
	var saved = state();

	function setStatus(text, tone) {
		status.textContent = text || "";
		status.dataset.tone = tone || "";
		status.hidden = !text;
	}

	function refresh() {
		var open = shown();
		var on = open.filter(function (b) { return b.checked; }).length;
		all.checked = on === open.length;
		all.indeterminate = on > 0 && on < open.length;
		set.querySelector("[data-dt-count]").textContent = on + " of " + open.length + " ticked";
		boxes().forEach(function (b) { b.closest(".a3s-menuset__item").classList.toggle("is-off", !b.checked); });
		controls.querySelectorAll("input[data-control]").forEach(function (b) { b.closest(".a3s-menuset__item").classList.toggle("is-off", !b.checked); });
		save.disabled = state() === saved;
	}

	set.addEventListener("change", function (e) {
		if (e.target === all) shown().forEach(function (b) { b.checked = all.checked; });
		setStatus("");
		refresh();
	});
	controls.addEventListener("change", function () { setStatus(""); refresh(); });

	function post(method, form) {
		return fetch("/api/method/a3_sola.api.dealer_tasks." + method, { method: "POST", credentials: "same-origin", body: form,
			headers: { "X-Frappe-CSRF-Token": csrf, Accept: "application/json" } })
			.then(function (r) {
				return r.json().catch(function () { return {}; }).then(function (body) {
					if (!r.ok) throw new Error(r.status === 403 ? "Only an administrator can change dealer settings." : "That did not save. Try again.");
					return body;
				});
			});
	}

	if (dealer) dealer.addEventListener("change", function () {
		function go() { window.location.assign(window.location.pathname + (dealer.value ? "?dealer=" + encodeURIComponent(dealer.value) : "")); }
		if (state() === saved) return go();
		window.a3sConfirm({ title: "Leave without saving?", text: "Your changes to these settings are not saved.", ok: "Leave" })
			.then(function (yes) { if (yes) go(); else dealer.value = dealer.dataset.was || ""; });
	});
	if (dealer) dealer.dataset.was = dealer.value;

	if (reset) reset.addEventListener("click", function () {
		window.a3sConfirm({ title: "Drop this dealer's settings?", text: "Drop this dealer's own settings? They follow the company default again.", ok: "Drop them", danger: true }).then(function (yes) {
			if (!yes) return;
			var form = new FormData();
			form.append("dealer", reset.dataset.dealer);
			post("reset", form).then(function () { window.location.reload(); }).catch(function (err) { setStatus(err.message, "error"); });
		});
	});

	save.addEventListener("click", function () {
		save.disabled = true;
		setStatus("Saving…");
		var form = new FormData();
		form.append("off_codes", JSON.stringify(offCodes()));
		form.append("controls", JSON.stringify(controlValues()));
		if (dealer && dealer.value) form.append("dealer", dealer.value);
		post("save", form)
			.then(function () {
				// A dealer's first save gives him his own settings: reload to show it and the Reset button.
				if (dealer && dealer.value && !reset) { window.location.reload(); return; }
				saved = state();
				setStatus(dealer && dealer.value ? "Saved. This dealer works by these settings from now on." : "Saved. Dealers work by these settings from now on.", "ok");
				refresh();
			})
			.catch(function (err) { setStatus(err.message, "error"); refresh(); });
	});

	if (scope) scope.addEventListener("change", function () {
		boxes().forEach(function (b) { var li = b.closest("li"); li.hidden = !!scope.value && li.dataset.scope !== scope.value; });
		refresh();
	});

	refresh();
})();
