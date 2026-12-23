/* Administration > Global Catalogue (www/a3solaportal/global-catalogue, api/global_catalogue):
   the global items, bundles, BOMs and packages, in tabs. Tick some and import them, import all
   of a tab, or import everything; the import runs in the background and this page follows it. */
(function () {
	"use strict";

	var dataEl = document.getElementById("a3s-gcat-data");
	if (!dataEl) return;
	var data = JSON.parse(dataEl.textContent || "{}");
	var lists = data.lists || {};

	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : "";
	var API = "a3_sola.api.global_catalogue.";

	var NOUNS = { items: ["item", "items"], bundles: ["bundle", "bundles"], boms: ["BOM", "BOMs"], packages: ["package", "packages"] };

	var tabs = document.querySelector("[data-gcat-tabs]");
	var rowsEl = document.querySelector("[data-gcat-rows]");
	var emptyEl = document.querySelector("[data-gcat-empty]");
	var emptyTitle = document.querySelector("[data-gcat-empty-title]");
	var emptyText = document.querySelector("[data-gcat-empty-text]");
	var searchEl = document.querySelector("[data-gcat-search]");
	var showEl = document.querySelector("[data-gcat-show]");
	var countEl = document.querySelector("[data-gcat-count]");
	var pickAll = document.querySelector("[data-gcat-pick-all]");
	var importBtn = document.querySelector("[data-gcat-import]");
	var importLabel = document.querySelector("[data-gcat-import-label]");
	var allBtn = document.querySelector("[data-gcat-import-all]");
	var allLabel = document.querySelector("[data-gcat-all-label]");
	var everyBtn = document.querySelector("[data-gcat-all-kinds]");
	var statusEl = document.querySelector("[data-gcat-status]");
	var runEl = document.querySelector("[data-gcat-run]");
	var runText = document.querySelector("[data-gcat-run-text]");
	var runFill = document.querySelector("[data-gcat-run-fill]");

	var kind = "items";
	try { kind = localStorage.getItem("a3s-gcat-tab") || "items"; } catch (e) { /* private mode */ }
	if (!lists[kind]) kind = "items";
	var picked = {};   // kind -> {name: true}
	var running = false;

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
		return (body && body.exception) ? String(body.exception).split(":").slice(1).join(":").trim() : "";
	}

	function call(method, args, get) {
		var opts = { method: get ? "GET" : "POST", credentials: "same-origin",
			headers: { "X-Frappe-CSRF-Token": csrf, "Accept": "application/json" } };
		if (!get) { opts.headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(args || {}); }
		return fetch("/api/method/" + API + method, opts).then(function (r) {
			return r.json().catch(function () { return {}; }).then(function (body) {
				if (!r.ok) throw new Error(serverMessage(body) || (r.status === 403 ? "You do not have permission to do that." : "That did not go through. Try again."));
				return body.message;
			});
		}, function () { throw new Error("Could not reach the server. Check your connection and try again."); });
	}

	function setStatus(text, tone) {
		statusEl.textContent = text || "";
		statusEl.dataset.tone = tone || "";
		statusEl.hidden = !text;
	}

	function noun(k, n) { return NOUNS[k][n === 1 ? 0 : 1]; }
	function picks(k) { return picked[k] || (picked[k] = {}); }

	/* The rows the tab shows now: by the search and the show filter. */
	function shown() {
		var q = (searchEl.value || "").trim().toLowerCase();
		var show = showEl.value;
		return (lists[kind] || []).filter(function (r) {
			if (show === "new" && r.have) return false;
			if (show === "have" && !r.have) return false;
			return !q || (r.title + " " + r.name + " " + (r.sub || "") + " " + (r.owner || "")).toLowerCase().indexOf(q) !== -1;
		});
	}

	function counts() {
		Object.keys(NOUNS).forEach(function (k) {
			var el = tabs.querySelector('[data-count="' + k + '"]');
			var rows = lists[k] || [];
			var left = rows.filter(function (r) { return !r.have; }).length;
			if (el) { el.textContent = left; el.title = left + " of " + rows.length + " not in your catalogue yet"; }
		});
	}

	function render() {
		var rows = shown();
		var mine = picks(kind);
		rowsEl.innerHTML = rows.map(function (r) {
			var on = !!mine[r.name];
			return '<tr data-name="' + esc(r.name) + '" class="' + (r.have ? "is-have" : "") + (on ? " is-picked" : "") + '">' +
				'<td class="a3s-gcat__pick">' + (r.have ? "" : '<input type="checkbox" aria-label="Tick ' + esc(r.title) + '"' + (on ? " checked" : "") + ">") + "</td>" +
				'<td><span class="a3s-gcat__name">' + esc(r.title) + "</span>" + (r.sub ? '<span class="a3s-gcat__sub">' + esc(r.sub) + "</span>" : "") + "</td>" +
				'<td class="a3s-gcat__hide-sm">' + (r.name === r.title ? "—" : esc(r.name)) + "</td>" +
				'<td class="a3s-gcat__hide-sm">' + (r.owner ? esc(r.owner) : "—") + "</td>" +
				"<td>" + (r.have ? '<span class="a3s-pill a3s-pill--green">Imported</span>' : '<span class="a3s-pill a3s-pill--muted">Not yet</span>') + "</td></tr>";
		}).join("");
		var total = (lists[kind] || []).length;
		emptyEl.hidden = rows.length > 0;
		if (!rows.length) {
			if (!total) {
				emptyTitle.textContent = "No global " + noun(kind, 2) + " yet";
				emptyText.textContent = "When the platform team shares " + noun(kind, 2) + " with every company, they will appear here.";
			} else if (showEl.value === "new" && !searchEl.value) {
				emptyTitle.textContent = "You have every global " + noun(kind, 1);
				emptyText.textContent = "Each one is in your catalogue already.";
			} else {
				emptyTitle.textContent = "No match.";
				emptyText.textContent = "";
			}
		}
		var open = rows.filter(function (r) { return !r.have; });
		var ticked = open.filter(function (r) { return mine[r.name]; }).length;
		pickAll.checked = open.length > 0 && ticked === open.length;
		pickAll.indeterminate = ticked > 0 && ticked < open.length;
		pickAll.disabled = !open.length || running;
		var n = Object.keys(mine).length;
		var left = (lists[kind] || []).filter(function (r) { return !r.have; }).length;
		countEl.textContent = rows.length + " shown · " + n + " ticked";
		importLabel.textContent = n ? "Import " + n + " " + noun(kind, n) : "Import selected";
		importBtn.disabled = !n || running;
		allLabel.textContent = "Import all " + noun(kind, 2) + (left ? " (" + left + ")" : "");
		allBtn.disabled = !left || running;
		if (everyBtn) everyBtn.disabled = running || !Object.keys(lists).some(function (k) {
			return (lists[k] || []).some(function (r) { return !r.have; });
		});
		Array.prototype.forEach.call(rowsEl.querySelectorAll("input"), function (i) { i.disabled = running; });
		counts();
	}

	function select(k) {
		kind = k;
		try { localStorage.setItem("a3s-gcat-tab", k); } catch (e) { /* private mode */ }
		Array.prototype.forEach.call(tabs.querySelectorAll("[role=tab]"), function (b) {
			b.setAttribute("aria-selected", b.dataset.tab === k ? "true" : "false");
		});
		searchEl.placeholder = "Search " + noun(k, 2) + " or owner";
		render();
	}

	tabs.addEventListener("click", function (e) {
		var b = e.target.closest("[role=tab]");
		if (b) select(b.dataset.tab);
	});
	searchEl.addEventListener("input", render);
	showEl.addEventListener("change", render);

	rowsEl.addEventListener("click", function (e) {
		var tr = e.target.closest("tr[data-name]");
		if (!tr || tr.classList.contains("is-have") || running) return;
		var mine = picks(kind);
		var name = tr.dataset.name;
		var on = e.target.matches("input") ? e.target.checked : !mine[name];
		if (on) mine[name] = true; else delete mine[name];
		render();
	});

	pickAll.addEventListener("change", function () {
		var mine = picks(kind);
		shown().forEach(function (r) {
			if (r.have) return;
			if (pickAll.checked) mine[r.name] = true; else delete mine[r.name];
		});
		render();
	});

	/* ------------------------------------------------------------ the import */
	var STEPS = { items: "items", bundles: "bundles", boms: "BOMs", packages: "packages" };

	function follow(state) {
		if (state && state.state === "running") {
			running = true;
			runEl.hidden = false;
			var total = state.total || 0, done = state.done || 0;
			runText.textContent = total ? "Importing " + STEPS[state.step] + "… " + done + " of " + total : "Starting the import…";
			runFill.style.width = (total ? Math.round(100 * done / total) : 3) + "%";
			setStatus("");
			render();
			setTimeout(poll, 1500);
			return;
		}
		var was = running;
		running = false;
		runEl.hidden = true;
		if (state && state.state === "failed") {
			setStatus(state.text || "The import did not finish. Try again.", "error");
		} else if (state && state.state === "done" && was) {
			var r = state.result || {};
			var parts = Object.keys(STEPS).filter(function (k) { return r[k]; }).map(function (k) {
				return r[k] + " " + noun(k, r[k]);
			});
			var extra = r.copied_items - (r.items || 0);
			setStatus(parts.length
				? "Imported " + parts.join(", ") + (extra > 0 ? " (with " + extra + " " + noun("items", extra) + " they are made of)" : "") + "." +
					(r.packages ? " Packages are drafts: add your prices, then make each one Active." : "")
				: "Nothing new: you already had all of those.", "ok");
		}
		if (was) return reload();
		render();
	}

	function poll() {
		call("progress", null, true).then(follow, function (err) {
			setStatus(err.message, "error");
			setTimeout(poll, 4000);
		});
	}

	function reload() {
		return call("data", null, true).then(function (d) {
			lists = d.lists || {};
			picked = {};
			render();
		}, function (err) { setStatus(err.message, "error"); render(); });
	}

	function start(args, btn) {
		btn.disabled = true;
		btn.classList.add("is-busy");
		setStatus("");
		call("start_import", args).then(function (res) {
			btn.classList.remove("is-busy");
			follow({ state: "running", step: args.kind === "all" ? "items" : args.kind, done: 0, total: (res && res.total) || 0 });
		}, function (err) {
			btn.classList.remove("is-busy");
			setStatus(err.message, "error");
			render();
		});
	}

	importBtn.addEventListener("click", function () {
		var names = Object.keys(picks(kind));
		if (names.length) start({ kind: kind, names: names }, importBtn);
	});

	allBtn.addEventListener("click", function () {
		var left = (lists[kind] || []).filter(function (r) { return !r.have; }).length;
		if (!left) return;
		window.a3sConfirm({ title: "Import all?", text: "Import all " + left + " global " + noun(kind, left) + " into your catalogue?", ok: "Import" })
			.then(function (yes) { if (yes) start({ kind: kind, everything: 1 }, allBtn); });
	});

	if (everyBtn) everyBtn.addEventListener("click", function () {
		var left = Object.keys(NOUNS).map(function (k) {
			var n = (lists[k] || []).filter(function (r) { return !r.have; }).length;
			return n ? n + " " + noun(k, n) : "";
		}).filter(Boolean);
		if (!left.length) return;
		window.a3sConfirm({ title: "Import everything?", text: "Import everything from the global catalogue: " + left.join(", ") + "?", ok: "Import everything" })
			.then(function (yes) { if (yes) start({ kind: "all", everything: 1 }, everyBtn); });
	});

	select(kind);
	follow(data.progress);
})();
