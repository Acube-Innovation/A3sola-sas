/* Accounts handles a dealer's payment request: approve, turn down, record the payment (a3_sola.api.dealers). */
(function () {
	"use strict";
	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : "";

	function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }

	function post(method, body) {
		return fetch("/api/method/a3_sola.api.dealers." + method, {
			method: "POST", credentials: "same-origin",
			headers: { "X-Frappe-CSRF-Token": csrf, "Accept": "application/json", "Content-Type": "application/json" },
			body: JSON.stringify(body)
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

	function modal(title, html, okLabel) {
		var back = document.createElement("div");
		back.className = "a3s-modal";
		back.innerHTML = '<div class="a3s-modal__panel a3s-commission-dlg" role="dialog" aria-modal="true" aria-label="' + esc(title) + '">' +
			'<h3 class="a3s-modal__title">' + esc(title) + "</h3>" + html +
			'<p class="a3s-form__status" data-status role="status" aria-live="polite"></p>' +
			'<div class="a3s-commission-dlg__actions"><button type="button" class="a3s-btn a3s-btn--secondary" data-close><span>Cancel</span></button>' +
			'<button type="button" class="a3s-btn a3s-btn--primary" data-ok><span>' + esc(okLabel) + "</span></button></div></div>";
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

	function each(sel, fn) { document.querySelectorAll(sel).forEach(fn); }

	each("[data-approve]", function (btn) {
		btn.addEventListener("click", function () {
			var dlg = modal("Approve payment request", '<p class="a3s-commission-dlg__text">Approve ' + esc(btn.dataset.approve) + "? The dealer sees it as approved, and it is ready to pay.</p>", "Approve");
			dlg.ok.addEventListener("click", function () { run(dlg, "Approving…", function () { return post("approve_request", { name: btn.dataset.approve }); }); });
		});
	});

	each("[data-reject]", function (btn) {
		btn.addEventListener("click", function () {
			var dlg = modal("Turn down request", '<p class="a3s-commission-dlg__text">Turn down ' + esc(btn.dataset.reject) + "? It is removed and the dealer can ask again.</p>", "Turn down");
			dlg.ok.addEventListener("click", function () { run(dlg, "Removing…", function () { return post("reject_request", { name: btn.dataset.reject }); }); });
		});
	});

	each("[data-pay]", function (btn) {
		btn.addEventListener("click", function () {
			var today = new Date().toISOString().slice(0, 10);
			var dlg = modal("Record payment",
				'<p class="a3s-commission-dlg__sum"><span>Amount</span><strong>' + esc(btn.dataset.amount) + "</strong></p>" +
				'<div class="a3s-form__grid"><div class="a3s-field"><label for="pr-ref">Reference number</label>' +
				'<input id="pr-ref" type="text" maxlength="140" placeholder="Cheque, UTR or receipt no." autocomplete="off"></div>' +
				'<div class="a3s-field"><label for="pr-date">Payment date</label><input id="pr-date" type="date" value="' + today + '" max="' + today + '"></div></div>', "Record payment");
			var ref = dlg.el.querySelector("#pr-ref");
			ref.focus();
			dlg.ok.addEventListener("click", function () {
				if (!ref.value.trim()) { dlg.status.textContent = "Enter the reference number."; ref.focus(); return; }
				run(dlg, "Recording…", function () {
					return post("pay_request", { name: btn.dataset.pay, reference_no: ref.value.trim(), reference_date: dlg.el.querySelector("#pr-date").value });
				});
			});
		});
	});
})();
