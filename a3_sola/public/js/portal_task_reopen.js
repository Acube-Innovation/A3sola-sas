/* Copyright (c) 2026, Acube Innovations and contributors
 * For license information, please see license.txt
 *
 * Reopen a completed task (api/tasks.reopen_completed): asks why, then puts the task back to
 * In Progress - its submitted document cancelled and amended into a draft that opens with
 * Edit - and goes to the task. Used by the project board's task menu
 * (window.a3sReopenTask) and by any [data-task-reopen] button on a task's own page, which
 * carries data-installation, data-code and data-name.
 */
(function () {
	"use strict";

	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : (window.csrf_token || "");

	function esc(s) {
		return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
			return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
		});
	}

	function serverMessage(body) {
		try {
			var msgs = JSON.parse((body && body._server_messages) || "[]");
			if (msgs.length) return String(JSON.parse(msgs[msgs.length - 1]).message || "").replace(/<[^>]*>/g, "");
		} catch (e) { /* fall through */ }
		return (body && body.exception) ? String(body.exception).split(":").slice(1).join(":").trim() : "";
	}

	function call(method, args) {
		return fetch("/api/method/" + method, {
			method: "POST", credentials: "same-origin",
			headers: { "X-Frappe-CSRF-Token": csrf, "Accept": "application/json", "Content-Type": "application/json" },
			body: JSON.stringify(args || {}),
		}).then(function (r) {
			return r.json().catch(function () { return {}; }).then(function (body) {
				if (!r.ok) throw new Error(serverMessage(body) || (r.status === 403 ? "You do not have permission to do that." : "That did not go through. Try again."));
				return body.message;
			});
		}, function () { throw new Error("Could not reach the server. Check your connection and try again."); });
	}

	function reopen(installation, code, name) {
		var back = document.createElement("div");
		back.className = "a3s-modal";
		back.innerHTML = '<div class="a3s-modal__panel" role="dialog" aria-modal="true" aria-label="Reopen ' + esc(name) + '">' +
			'<h3 class="a3s-modal__title">Reopen ' + esc(name) + "</h3>" +
			'<p class="a3s-cascade__text">The task goes back to In Progress so it can be changed. If it was completed by submitting its document, ' +
			"that document is cancelled and a copy opens for you to edit; submit the copy to complete the task again.</p>" +
			'<form class="a3s-form"><div class="a3s-field"><label for="a3s-reopen-reason">Reason <span class="a3s-req">*</span></label>' +
			'<textarea id="a3s-reopen-reason" name="reason" rows="3" required></textarea></div>' +
			'<div class="a3s-form__actions"><button type="submit" class="a3s-btn a3s-btn--primary">' +
			'<svg class="a3s-ic" aria-hidden="true"><use href="#ic-undo"></use></svg><span>Reopen task</span></button>' +
			'<button type="button" class="a3s-btn a3s-btn--ghost" data-close>Cancel</button></div>' +
			'<p class="a3s-form__status" data-status role="status" aria-live="polite"></p></form></div>';
		function close() { back.remove(); document.removeEventListener("keydown", onKey); }
		function onKey(e) { if (e.key === "Escape") close(); }
		document.addEventListener("keydown", onKey);
		back.addEventListener("click", function (e) { if (e.target === back || e.target.closest("[data-close]")) close(); });
		document.body.appendChild(back);
		var form = back.querySelector("form");
		var status = back.querySelector("[data-status]");
		var go = form.querySelector('[type="submit"]');
		function say(text, error) { status.textContent = text; status.classList.toggle("is-error", !!error); }
		form.elements.reason.focus();
		form.addEventListener("submit", function (e) {
			e.preventDefault();
			var reason = form.elements.reason.value.trim();
			if (!reason) { say("Say why the task is being reopened.", true); return; }
			go.disabled = true; go.classList.add("is-busy"); say("Reopening…");
			call("a3_sola.api.tasks.reopen_completed", { installation: installation, task_code: code, reason: reason })
				.then(function (r) { window.location.href = (r && r.url) || window.location.href; })
				.catch(function (err) { go.disabled = false; go.classList.remove("is-busy"); say(err.message, true); });
		});
	}

	window.a3sReopenTask = reopen;
	document.addEventListener("click", function (e) {
		var btn = e.target.closest("[data-task-reopen]");
		if (btn) reopen(btn.dataset.installation, btn.dataset.code, btn.dataset.name);
	});
})();
