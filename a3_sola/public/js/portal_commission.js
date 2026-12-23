/* A dealer's sale page: record a payment and release the commission (a3_sola.api.dealers). */
(function () {
	"use strict";
	var box = document.querySelector("[data-commission]");
	if (!box) return;
	var meta = document.querySelector('meta[name="csrf-token"]');
	var note = box.querySelector("[data-commission-status]");

	function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }

	function post(method, body) {
		return fetch("/api/method/a3_sola.api.dealers." + method, {
			method: "POST", credentials: "same-origin",
			headers: { "X-Frappe-CSRF-Token": meta ? meta.getAttribute("content") : "", "Accept": "application/json", "Content-Type": "application/json" },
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

	/* A modal: closes on Esc, backdrop click and [data-close]; removes itself. */
	function modal(title, html) {
		var back = document.createElement("div");
		back.className = "a3s-modal";
		back.innerHTML = '<div class="a3s-modal__panel a3s-commission-dlg" role="dialog" aria-modal="true" aria-label="' + esc(title) + '">' +
			'<h3 class="a3s-modal__title">' + esc(title) + "</h3>" + html +
			'<p class="a3s-form__status" data-status role="status" aria-live="polite"></p></div>';
		function close() { back.remove(); document.removeEventListener("keydown", onKey); }
		function onKey(e) { if (e.key === "Escape") close(); }
		document.addEventListener("keydown", onKey);
		back.addEventListener("click", function (e) { if (e.target === back || e.target.closest("[data-close]")) close(); });
		document.body.appendChild(back);
		return { el: back, close: close, status: back.querySelector("[data-status]"), ok: back.querySelector("[data-ok]") };
	}

	/* Run the call behind the dialog's confirm button; reload on success, show the reason otherwise. */
	function run(dlg, label, call) {
		dlg.ok.disabled = true;
		dlg.ok.classList.add("is-busy");
		dlg.status.textContent = label;
		call().then(function () { window.location.reload(); })
			.catch(function (err) { dlg.status.textContent = err.message; dlg.ok.disabled = false; dlg.ok.classList.remove("is-busy"); });
	}

	var actions = '<div class="a3s-commission-dlg__actions"><button type="button" class="a3s-btn a3s-btn--secondary" data-close><span>Cancel</span></button>' +
		'<button type="button" class="a3s-btn a3s-btn--primary" data-ok><span>%s</span></button></div>';

	var pay = box.querySelector("[data-pay]");
	if (pay) pay.addEventListener("click", function () {
		var today = new Date().toISOString().slice(0, 10);
		var dlg = modal(pay.dataset.label,
			'<p class="a3s-commission-dlg__sum"><span>Amount</span><strong>' + esc(pay.dataset.amount) + '</strong></p>' +
			'<div class="a3s-form__grid"><div class="a3s-field"><label for="cm-ref">Reference number</label>' +
			'<input id="cm-ref" type="text" maxlength="140" placeholder="Cheque, UTR or receipt no." autocomplete="off"></div>' +
			'<div class="a3s-field"><label for="cm-date">Payment date</label><input id="cm-date" type="date" value="' + today + '" max="' + today + '"></div></div>' +
			actions.replace("%s", "Record payment"));
		var ref = dlg.el.querySelector("#cm-ref");
		ref.focus();
		dlg.ok.addEventListener("click", function () {
			if (!ref.value.trim()) { dlg.status.textContent = "Enter the reference number."; ref.focus(); return; }
			run(dlg, "Recording…", function () {
				return post("record_payment", { invoice: box.dataset.invoice, reference_no: ref.value.trim(), reference_date: dlg.el.querySelector("#cm-date").value });
			});
		});
	});

	var rel = box.querySelector("[data-release]");
	if (rel) rel.addEventListener("click", function () {
		var dlg = modal("Release commission",
			'<p class="a3s-commission-dlg__text">The customer has paid this invoice in full. Releasing makes and submits the dealer\'s commission invoice, ready to pay.</p>' +
			actions.replace("%s", "Release commission"));
		dlg.ok.addEventListener("click", function () {
			run(dlg, "Releasing…", function () { return post("release_commission", { invoice: box.dataset.invoice }); });
		});
	});
	if (note) note.hidden = true;
})();
