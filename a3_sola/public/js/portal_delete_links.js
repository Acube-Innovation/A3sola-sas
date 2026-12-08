/* Copyright (c) 2026, Acube Innovations and contributors
 * For license information, please see license.txt
 *
 * The delete dialog of the Packages, Items, Bundles and BOMs pages (a3_sola.api.catalog_delete).
 * It first asks what still uses the record. Nothing: Delete goes ahead. Something: Delete is held,
 * and View connections lists those records, each opening on its portal page in a new tab, so
 * the admin can take the record off them; Check again reads the list afresh.
 *
 *   window.a3sDeleteDialog({kind, name, label, noun, note, extra: [{text, run}], done(result)})
 */
(function () {
	"use strict";

	var API = "/api/method/a3_sola.api.catalog_delete.";
	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : "";

	function esc(s) {
		return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
			return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
		});
	}
	function serverMessage(body) {
		try {
			var msgs = JSON.parse((body && body._server_messages) || "[]");
			if (msgs.length) return String(JSON.parse(msgs[0]).message || "").replace(/<[^>]*>/g, "");
		} catch (e) { /* fall through */ }
		return (body && body.exception) ? String(body.exception).split("\n").pop().replace(/^[\w.]+(Error|Exception):\s*/, "").trim() : "";
	}
	function call(method, args, get) {
		var url = API + method + (get ? "?" + new URLSearchParams(args).toString() : "");
		return fetch(url, get ? { credentials: "same-origin", headers: { Accept: "application/json" } } : {
			method: "POST", credentials: "same-origin",
			headers: { "X-Frappe-CSRF-Token": csrf, Accept: "application/json", "Content-Type": "application/json" },
			body: JSON.stringify(args)
		}).then(function (r) {
			return r.json().catch(function () { return {}; }).then(function (body) {
				if (!r.ok) throw new Error(serverMessage(body) || (r.status === 403 ? "You do not have permission to do that." : "That did not go through. Try again."));
				return body.message;
			});
		}, function () { throw new Error("Could not reach the server. Check your connection and try again."); });
	}

	window.a3sDeleteDialog = function (o) {
		var noun = o.noun || "record";
		var back = document.createElement("div");
		back.className = "a3s-modal";
		back.innerHTML = '<div class="a3s-modal__panel a3s-users__danger a3s-dellinks" role="dialog" aria-modal="true" aria-label="Delete ' + esc(noun) + '">' +
			'<div class="a3s-users__modalhead"><h3 class="a3s-modal__title">Delete ' + esc(o.label) + "?</h3>" +
			'<button type="button" class="a3s-icon-btn" data-close aria-label="Close">&times;</button></div>' +
			'<p class="a3s-users__sub" data-msg>Checking what uses it&hellip;</p>' +
			'<div class="a3s-dellinks__in-use" data-inuse hidden>' +
			'<button type="button" class="a3s-btn a3s-btn--secondary a3s-btn--sm" data-view aria-expanded="false"><span>View connections</span></button>' +
			'<button type="button" class="a3s-btn a3s-btn--ghost a3s-btn--sm" data-recheck><span>Check again</span></button></div>' +
			'<ul class="a3s-dellinks__list" data-list hidden></ul>' +
			'<div class="a3s-form__actions"><button type="button" class="a3s-btn a3s-users__btn-danger" data-yes disabled><span>Delete ' + esc(noun) + "</span></button>" +
			(o.extra || []).map(function (x, i) { return '<button type="button" class="a3s-btn a3s-btn--secondary" data-extra="' + i + '" hidden>' + esc(x.text) + "</button>"; }).join("") +
			'<button type="button" class="a3s-btn a3s-btn--ghost" data-close>Cancel</button></div>' +
			'<p class="a3s-attach__status" data-status role="status" aria-live="polite" hidden></p></div>';
		var msg = back.querySelector("[data-msg]");
		var inUse = back.querySelector("[data-inuse]");
		var list = back.querySelector("[data-list]");
		var view = back.querySelector("[data-view]");
		var yes = back.querySelector("[data-yes]");
		var status = back.querySelector("[data-status]");

		function setStatus(text, tone) { status.textContent = text || ""; status.dataset.tone = tone || ""; status.hidden = !text; }
		function close() { back.remove(); document.removeEventListener("keydown", onKey); }
		function onKey(e) { if (e.key === "Escape") close(); }

		function show(res) {
			var links = res.links || [];
			var count = res.count || links.length;
			back.querySelectorAll("[data-extra]").forEach(function (b) { b.hidden = !count; });
			inUse.hidden = !count;
			yes.disabled = !!count;
			if (!count) {
				list.hidden = true;
				msg.textContent = "Nothing uses this " + noun + ". " + (o.note || "It is deleted for good, though an administrator can restore it from Deleted Documents.");
				return;
			}
			msg.innerHTML = "<b>" + count + (count === 1 ? " record uses" : " records use") + " this " + esc(noun) + "</b>, so it cannot be deleted yet. " +
				"Open each one and take the " + esc(noun) + " off it, or delete it, then Check again.";
			view.querySelector("span").textContent = "View connections (" + count + ")";
			list.innerHTML = links.map(function (l) {
				var name = l.url ? '<a href="' + esc(l.url) + '" target="_blank" rel="noopener">' + esc(l.name) + "</a>" : "<span>" + esc(l.name) + "</span>";
				return '<li><span class="a3s-dellinks__kind">' + esc(l.label) + "</span>" + name +
					(l.title ? '<span class="a3s-dellinks__meta">' + esc(l.title) + "</span>" : "") +
					(l.status ? '<span class="a3s-dellinks__meta">' + esc(l.status) + "</span>" : "") +
					(l.url ? "" : '<span class="a3s-dellinks__meta">No portal page</span>') + "</li>";
			}).join("") + (count > links.length ? '<li class="a3s-dellinks__meta">and ' + (count - links.length) + " more</li>" : "");
		}
		function check() {
			setStatus("");
			yes.disabled = true;
			return call("connections", { kind: o.kind, name: o.name }, true).then(show)
				.catch(function (err) { msg.textContent = ""; setStatus(err.message, "error"); });
		}

		document.addEventListener("keydown", onKey);
		back.addEventListener("click", function (e) { if (e.target === back || e.target.closest("[data-close]")) close(); });
		view.addEventListener("click", function () {
			list.hidden = !list.hidden;
			view.setAttribute("aria-expanded", String(!list.hidden));
		});
		back.querySelector("[data-recheck]").addEventListener("click", function () { check(); });
		yes.addEventListener("click", function () {
			yes.disabled = true;
			setStatus("Deleting…");
			call("delete", { kind: o.kind, name: o.name }).then(function (r) {
				if (!r.deleted) { setStatus(""); show(r); list.hidden = false; view.setAttribute("aria-expanded", "true"); return; }
				close();
				if (o.done) o.done(r);
			}).catch(function (err) { yes.disabled = false; setStatus(err.message, "error"); });
		});
		back.querySelectorAll("[data-extra]").forEach(function (b) {
			b.addEventListener("click", function () {
				b.disabled = true;
				Promise.resolve(o.extra[+b.dataset.extra].run()).then(close)
					.catch(function (err) { b.disabled = false; setStatus(err.message, "error"); });
			});
		});
		document.body.appendChild(back);
		back.querySelector("[data-close]").focus();
		check();
	};
})();
