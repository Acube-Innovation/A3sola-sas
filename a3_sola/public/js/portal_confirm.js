/* The portal's own confirmation, in place of the browser's confirm box.
   window.a3sConfirm({ title, text, ok, danger }) -> Promise<boolean>: true on the OK button,
   false on Cancel, Escape or a click outside. The caller continues in .then(). */
(function () {
	"use strict";

	function esc(s) {
		return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) {
			return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
		});
	}

	window.a3sConfirm = function (o) {
		o = o || {};
		return new Promise(function (resolve) {
			var back = document.createElement("div");
			back.className = "a3s-modal";
			back.innerHTML =
				'<div class="a3s-modal__panel a3s-confirm" role="alertdialog" aria-modal="true" aria-label="' + esc(o.title) + '">' +
				'<h3 class="a3s-modal__title">' + esc(o.title) + "</h3>" +
				(o.text ? '<p class="a3s-confirm__text">' + esc(o.text) + "</p>" : "") +
				'<div class="a3s-form__actions"><button type="button" class="a3s-btn a3s-btn--primary' + (o.danger ? " a3s-btn--danger" : "") +
				'" data-ok>' + esc(o.ok || "Yes, go on") + '</button><button type="button" class="a3s-btn a3s-btn--ghost" data-cancel>Cancel</button></div>' +
				"</div>";
			var opener = document.activeElement;
			function done(yes) {
				back.remove();
				document.removeEventListener("keydown", onKey, true);
				if (opener && opener.focus) opener.focus();
				resolve(yes);
			}
			function onKey(e) {
				if (e.key === "Escape") { e.stopPropagation(); done(false); }
			}
			document.addEventListener("keydown", onKey, true);
			back.addEventListener("click", function (e) {
				if (e.target === back || e.target.closest("[data-cancel]")) done(false);
				else if (e.target.closest("[data-ok]")) done(true);
			});
			document.body.appendChild(back);
			back.querySelector("[data-ok]").focus();
		});
	};
})();
