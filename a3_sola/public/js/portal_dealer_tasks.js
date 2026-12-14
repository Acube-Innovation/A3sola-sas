/* Copyright (c) 2026, Acube Innovations and contributors
 * For license information, please see license.txt
 *
 * Administration > Dealer Tasks (www/a3solaportal/dealer-tasks, api/dealer_tasks): a tick per
 * project task, and one that ticks or clears them all. Save posts the unticked tasks.
 */
(function () {
	"use strict";

	var set = document.querySelector("[data-dt-set]");
	if (!set) return;
	var save = document.querySelector("[data-dt-save]");
	var status = document.querySelector("[data-dt-status]");
	var all = set.querySelector("[data-dt-all]");
	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : "";

	function boxes() { return Array.prototype.slice.call(set.querySelectorAll("input[data-code]")); }
	function offCodes() { return boxes().filter(function (b) { return !b.checked; }).map(function (b) { return b.dataset.code; }); }
	var saved = JSON.stringify(offCodes());

	function setStatus(text, tone) {
		status.textContent = text || "";
		status.dataset.tone = tone || "";
		status.hidden = !text;
	}

	function refresh() {
		var open = boxes();
		var on = open.filter(function (b) { return b.checked; }).length;
		all.checked = on === open.length;
		all.indeterminate = on > 0 && on < open.length;
		set.querySelector("[data-dt-count]").textContent = on + " of " + open.length + " ticked";
		boxes().forEach(function (b) { b.closest(".a3s-menuset__item").classList.toggle("is-off", !b.checked); });
		save.disabled = JSON.stringify(offCodes()) === saved;
	}

	set.addEventListener("change", function (e) {
		if (e.target === all) boxes().forEach(function (b) { b.checked = all.checked; });
		setStatus("");
		refresh();
	});

	save.addEventListener("click", function () {
		save.disabled = true;
		setStatus("Saving…");
		var form = new FormData();
		form.append("off_codes", JSON.stringify(offCodes()));
		fetch("/api/method/a3_sola.api.dealer_tasks.save", { method: "POST", credentials: "same-origin", body: form,
			headers: { "X-Frappe-CSRF-Token": csrf, Accept: "application/json" } })
			.then(function (r) {
				return r.json().catch(function () { return {}; }).then(function (body) {
					if (!r.ok) throw new Error(r.status === 403 ? "Only an administrator can change dealer tasks." : "That did not save. Try again.");
					return body;
				});
			})
			.then(function () {
				saved = JSON.stringify(offCodes());
				setStatus("Saved. Dealers work the ticked tasks from now on.", "ok");
				refresh();
			})
			.catch(function (err) { setStatus(err.message, "error"); refresh(); });
	});

	refresh();
})();
