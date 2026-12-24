/* A dealer's bills and payment requests (a3_sola.api.dealer_portal): send a bill, ask for payment. */
(function () {
	"use strict";
	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : "";

	function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }

	function post(method, body) {
		var form = body instanceof FormData;
		return fetch("/api/method/a3_sola.api.dealer_portal." + method, {
			method: "POST", credentials: "same-origin",
			headers: Object.assign({ "X-Frappe-CSRF-Token": csrf, "Accept": "application/json" }, form ? {} : { "Content-Type": "application/json" }),
			body: form ? body : JSON.stringify(body)
		}).then(function (r) {
			return r.json().catch(function () { return {}; }).then(function (b) {
				if (!r.ok || !b.message) {
					var m = b._server_messages ? JSON.parse(JSON.parse(b._server_messages)[0]).message : "That did not go through. Try again.";
					throw new Error(m.replace(/<[^>]+>/g, ""));
				}
				return b.message;
			});
		});
	}

	function modal(title, html) {
		var back = document.createElement("div");
		back.className = "a3s-modal";
		back.innerHTML = '<div class="a3s-modal__panel a3s-commission-dlg" role="dialog" aria-modal="true" aria-label="' + esc(title) + '">' +
			'<h3 class="a3s-modal__title">' + esc(title) + "</h3>" + html +
			'<p class="a3s-form__status" data-status role="status" aria-live="polite"></p>' +
			'<div class="a3s-commission-dlg__actions"><button type="button" class="a3s-btn a3s-btn--secondary" data-close><span>Cancel</span></button>' +
			'<button type="button" class="a3s-btn a3s-btn--primary" data-ok><span>Send</span></button></div></div>';
		function close() { back.remove(); document.removeEventListener("keydown", onKey); }
		function onKey(e) { if (e.key === "Escape") close(); }
		document.addEventListener("keydown", onKey);
		back.addEventListener("click", function (e) { if (e.target === back || e.target.closest("[data-close]")) close(); });
		document.body.appendChild(back);
		return { el: back, status: back.querySelector("[data-status]"), ok: back.querySelector("[data-ok]") };
	}

	function run(dlg, label, call) {
		dlg.ok.disabled = true;
		dlg.ok.classList.add("is-busy");
		dlg.status.textContent = label;
		call().then(function () { window.location.reload(); })
			.catch(function (err) { dlg.status.textContent = err.message; dlg.ok.disabled = false; dlg.ok.classList.remove("is-busy"); });
	}

	var add = document.querySelector("[data-new-bill]");
	if (add) add.addEventListener("click", function () {
		var today = new Date().toISOString().slice(0, 10);
		var dlg = modal("Submit a bill",
			'<div class="a3s-form__grid">' +
			'<div class="a3s-field"><label for="bl-no">Bill number</label><input id="bl-no" type="text" maxlength="140" autocomplete="off"></div>' +
			'<div class="a3s-field"><label for="bl-date">Bill date</label><input id="bl-date" type="date" value="' + today + '" max="' + today + '"></div>' +
			'<div class="a3s-field"><label for="bl-amt">Amount (₹)</label><input id="bl-amt" type="number" min="0.01" step="0.01" inputmode="decimal"></div>' +
			'<div class="a3s-field"><label for="bl-file">Bill (PDF, PNG or JPEG, up to 5MB)</label><input id="bl-file" type="file" accept="application/pdf,image/png,image/jpeg"></div>' +
			'<div class="a3s-field" style="grid-column:1/-1"><label for="bl-for">What it is for</label><input id="bl-for" type="text" maxlength="140" placeholder="e.g. Cables for the Kumar site" autocomplete="off"></div></div>' +
			'<p class="a3s-commission-dlg__text">The company checks your bill before it is accepted.</p>');
		var q = function (id) { return dlg.el.querySelector(id); };
		q("#bl-no").focus();
		dlg.ok.addEventListener("click", function () {
			if (!q("#bl-no").value.trim() || !q("#bl-for").value.trim() || !(parseFloat(q("#bl-amt").value) > 0) || !q("#bl-file").files[0]) {
				dlg.status.textContent = "Fill in every field and attach the bill.";
				return;
			}
			var fd = new FormData();
			fd.append("bill_no", q("#bl-no").value.trim());
			fd.append("bill_date", q("#bl-date").value);
			fd.append("amount", q("#bl-amt").value);
			fd.append("description", q("#bl-for").value.trim());
			fd.append("file", q("#bl-file").files[0]);
			run(dlg, "Sending…", function () { return post("submit_bill", fd); });
		});
	});

	document.querySelectorAll("[data-request]").forEach(function (btn) {
		btn.addEventListener("click", function () {
			var dlg = modal("Request payment",
				'<p class="a3s-commission-dlg__sum"><span>Amount</span><strong>' + esc(btn.dataset.amount) + "</strong></p>" +
				'<p class="a3s-commission-dlg__text">The company is asked to pay what is still open on ' + esc(btn.dataset.request) + ".</p>");
			dlg.ok.firstElementChild.textContent = "Request payment";
			dlg.ok.addEventListener("click", function () {
				run(dlg, "Sending…", function () { return post("request_payment", { invoice: btn.dataset.request }); });
			});
		});
	});
})();
