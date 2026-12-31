/* Copyright (c) 2026, Acube Innovations and contributors
 * For license information, please see license.txt
 *
 * The lead page's "Proposal follow-up" card: mark the stage now due as done (api/outreach).
 */
(function () {
	"use strict";

	var form = document.querySelector("[data-followup-form]");
	if (!form) return;
	var status = form.querySelector("[data-followup-status]");
	var button = form.querySelector('[type="submit"]');
	var meta = document.querySelector('meta[name="csrf-token"]');

	form.addEventListener("submit", function (e) {
		e.preventDefault();
		button.disabled = true;
		status.hidden = true;
		var data = new FormData(form);
		data.append("lead", form.closest("[data-followup]").dataset.followup);
		data.append("outreach_step", form.dataset.step);
		fetch("/api/method/a3_sola.api.outreach.log_outreach", {
			method: "POST", credentials: "same-origin", body: data,
			headers: { "X-Frappe-CSRF-Token": meta ? meta.getAttribute("content") : "", "Accept": "application/json" }
		}).then(function (r) {
			if (!r.ok) throw new Error(r.status === 403 ? "You do not have permission to do that." : "That did not go through. Try again.");
			window.location.reload();
		}).catch(function (err) {
			status.textContent = err.message;
			status.dataset.tone = "error";
			status.hidden = false;
			button.disabled = false;
		});
	});
})();
