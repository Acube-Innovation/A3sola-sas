/* A dealer's own details (a3_sola.api.dealer_portal.save_profile) and logo upload. */
(function () {
	"use strict";
	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : "";
	var form = document.querySelector("[data-profile]");
	var status = form.querySelector("[data-status]");
	var button = form.querySelector('[type="submit"]');
	var note = form.querySelector("[data-logo-status]");

	function post(method, body) {
		return fetch("/api/method/a3_sola.api." + method, { method: "POST", credentials: "same-origin",
			headers: { "X-Frappe-CSRF-Token": csrf, "Accept": "application/json" }, body: body })
			.then(function (r) {
				return r.json().catch(function () { return {}; }).then(function (b) {
					if (!r.ok || !b.message) {
						var m = b._server_messages ? JSON.parse(JSON.parse(b._server_messages)[0]).message : "That did not go through. Try again.";
						throw new Error(m.replace(/<[^>]+>/g, ""));
					}
					return b.message;
				});
			});
	}
	function say(text, tone) {
		status.textContent = text;
		status.className = "a3s-form__status" + (tone ? " is-" + tone : "");
	}
	function busy(on) { button.disabled = on; button.classList.toggle("is-busy", on); }

	form.querySelector("[data-logo-file]").addEventListener("change", function (e) {
		if (!e.target.files[0]) return;
		var body = new FormData();
		body.append("file", e.target.files[0]);
		note.textContent = "Uploading…";
		busy(true);
		post("dealers.upload_logo", body)
			.then(function (f) { form.elements.logo.value = f.file_url; note.textContent = "Logo uploaded. Save to keep it."; })
			.catch(function (err) { note.textContent = err.message; })
			.then(function () { busy(false); });
	});

	form.addEventListener("submit", function (e) {
		e.preventDefault();
		var data = {};
		form.querySelectorAll("[name]").forEach(function (el) { data[el.name] = el.value.trim(); });
		busy(true);
		say("Saving…");
		post("dealer_portal.save_profile", new URLSearchParams({ data: JSON.stringify(data) }))
			.then(function () { window.location.reload(); })
			.catch(function (err) { say(err.message, "error"); busy(false); });
	});
})();
