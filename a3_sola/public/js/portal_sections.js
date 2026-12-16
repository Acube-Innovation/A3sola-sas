/* Copyright (c) 2026, Acube Innovations and contributors
 * For license information, please see license.txt
 *
 * Collapsible sections on a record's view page, as on its edit page: each section opens
 * and closes from its heading, one open at a time, and all start closed so the page opens
 * short. A link to a section (#sec-...) opens it. The edit form has its own copy of this
 * in portal_record_edit.js, tied to its step bar; this one is for pages without a form.
 */
(function () {
	"use strict";

	var panels = Array.prototype.slice.call(document.querySelectorAll("[data-collapsible]"));
	if (!panels.length) return;

	function setOpen(panel, open) {
		panels.forEach(function (p) {
			var isThis = p === panel;
			var show = isThis ? open : (open ? false : !p.classList.contains("is-collapsed"));
			var toggle = p.querySelector(".a3s-edit__toggle");
			var body = p.querySelector(".a3s-edit__body");
			if (!toggle || !body) return;
			p.classList.toggle("is-collapsed", !show);
			body.hidden = !show;
			toggle.setAttribute("aria-expanded", show ? "true" : "false");
		});
		syncExpandAll();
	}

	/* "Expand all" under the About card opens every section; once all are open it collapses them. */
	var expandAll = document.querySelector("[data-expand-all]");
	function syncExpandAll() {
		if (!expandAll) return;
		var allOpen = panels.every(function (p) { return !p.classList.contains("is-collapsed"); });
		expandAll.textContent = allOpen ? "Collapse all" : "Expand all";
		expandAll.setAttribute("aria-expanded", allOpen ? "true" : "false");
	}
	if (expandAll) expandAll.addEventListener("click", function () {
		var open = expandAll.getAttribute("aria-expanded") !== "true";
		panels.forEach(function (p) {
			var toggle = p.querySelector(".a3s-edit__toggle");
			var body = p.querySelector(".a3s-edit__body");
			if (!toggle || !body) return;
			p.classList.toggle("is-collapsed", !open);
			body.hidden = !open;
			toggle.setAttribute("aria-expanded", open ? "true" : "false");
		});
		syncExpandAll();
	});

	panels.forEach(function (panel) {
		var toggle = panel.querySelector(".a3s-edit__toggle");
		if (toggle) toggle.addEventListener("click", function () { setOpen(panel, panel.classList.contains("is-collapsed")); });
	});

	function openFromHash() {
		var id = (location.hash || "").replace("#", "");
		var panel = id && panels.find(function (p) { return p.id === id; });
		if (!panel) return;
		setOpen(panel, true);
		panel.scrollIntoView({ block: "start" });
	}
	window.addEventListener("hashchange", openFromHash);
	openFromHash();
})();

/* Copy button beside a link fact (Google Location, website). The Clipboard API needs a secure
   page; the portal opened by its LAN address (http://192.168…) falls back to execCommand. */
(function () {
	"use strict";
	document.addEventListener("click", function (e) {
		var b = e.target.closest && e.target.closest("[data-copy-link]");
		if (!b) return;
		var text = b.getAttribute("data-copy-link");
		var done = function () { b.classList.add("is-copied"); b.title = "Copied"; setTimeout(function () { b.classList.remove("is-copied"); b.title = "Copy link"; }, 1800); };
		if (navigator.clipboard && window.isSecureContext) { navigator.clipboard.writeText(text).then(done); return; }
		var area = document.createElement("textarea");
		area.value = text; area.style.position = "fixed"; area.style.opacity = "0";
		document.body.appendChild(area); area.select();
		try { if (document.execCommand("copy")) done(); } catch (err) { /* nothing to copy with */ }
		area.remove();
	});
})();
