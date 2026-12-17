/* Copyright (c) 2026, Acube Innovations and contributors
 * For license information, please see license.txt
 *
 * Administration > Share messages (www/a3solaportal/share-messages, api/share_messages): the
 * signature and each document's message and email subject. A placeholder button types its
 * {placeholder} where the cursor last was; Restore default puts the built-in text back. Save
 * posts them all - the server keeps only what differs from the built-in.
 */
(function () {
	"use strict";

	var form = document.querySelector("[data-sm-form]");
	if (!form) return;
	var saveBtn = document.querySelector("[data-sm-save]");
	var status = document.querySelector("[data-sm-status]");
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

	function call(method, args) {
		return fetch("/api/method/" + method, {
			method: "POST", credentials: "same-origin",
			headers: { "X-Frappe-CSRF-Token": csrf, "Accept": "application/json", "Content-Type": "application/json" },
			body: JSON.stringify(args || {})
		}).then(function (r) {
			return r.json().catch(function () { return {}; }).then(function (body) {
				if (!r.ok) throw new Error(serverMessage(body) || (r.status === 403 ? "You do not have permission to do that." : "That did not go through. Try again."));
				return body.message;
			});
		});
	}

	function collect() {
		var out = { signature: form.querySelector("[data-sm-signature] [data-sm-text]").value };
		form.querySelectorAll("[data-sm-kind]").forEach(function (card) {
			out[card.dataset.smKind] = {
				message: card.querySelector("[data-sm-text]").value,
				subject: card.querySelector("[data-sm-subject]").value
			};
		});
		return out;
	}

	/* Each card's "Your own" tag, from what the server now keeps. */
	function markOwn(page) {
		form.querySelector("[data-sm-signature] [data-sm-own]").hidden = !page.signature_custom;
		page.kinds.forEach(function (k) {
			var card = form.querySelector('[data-sm-kind="' + CSS.escape(k.key) + '"]');
			if (card) card.querySelector("[data-sm-own]").hidden = !k.custom;
		});
	}

	var saved = JSON.stringify(collect());
	window.addEventListener("beforeunload", function (e) {
		if (JSON.stringify(collect()) !== saved) { e.preventDefault(); e.returnValue = ""; }
	});

	/* The field a placeholder goes into: the card's last focused one, else its message. */
	var lastField = new WeakMap();
	form.addEventListener("focusin", function (e) {
		if (e.target.matches("[data-sm-text], [data-sm-subject]")) lastField.set(e.target.closest("section"), e.target);
	});

	form.addEventListener("click", function (e) {
		var tag = e.target.closest("[data-sm-tag]");
		if (tag) {
			var card = tag.closest("section");
			var field = lastField.get(card) || card.querySelector("[data-sm-text]");
			var text = "{" + tag.dataset.smTag + "}";
			var start = field.selectionStart == null ? field.value.length : field.selectionStart;
			var end = field.selectionEnd == null ? start : field.selectionEnd;
			field.value = field.value.slice(0, start) + text + field.value.slice(end);
			field.focus();
			field.setSelectionRange(start + text.length, start + text.length);
			return;
		}
		var reset = e.target.closest("[data-sm-reset]");
		if (reset) {
			reset.closest("section").querySelectorAll("[data-default]").forEach(function (f) { f.value = f.dataset.default; });
			setStatus("Default text put back. Save to keep it.", "warn");
		}
	});

	saveBtn.addEventListener("click", function () {
		saveBtn.disabled = true;
		setStatus("Saving…");
		call("a3_sola.api.share_messages.save", { texts: collect() }).then(function (page) {
			saved = JSON.stringify(collect());
			markOwn(page);
			setStatus("Saved. Shares from now on use these texts.", "ok");
		}).catch(function (err) {
			setStatus(err instanceof TypeError ? "Could not reach the server. Check your connection and try again." : err.message, "error");
		}).then(function () { saveBtn.disabled = false; });
	});
})();
