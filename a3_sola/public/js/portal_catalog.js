/* Administration > Items, Bundles and BOMs: the lists (a3_sola.api.portal_catalog). One script for
   the three pages; the boot data's data-catalog says which list this is. Rows filter in the
   browser; Disable, Enable, Make default and Switch off are a click on the row;
   Duplicate opens the editor filled in from the row, as a new record. */
(function () {
	"use strict";

	var API = "a3_sola.api.portal_catalog.";
	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : "";
	var bootEl = document.getElementById("a3s-catalog-data");
	var kind = bootEl.dataset.catalog;
	var boot = JSON.parse(bootEl.textContent);
	var EDIT = "/a3solaportal/" + kind + "/edit";
	var rows = document.querySelector("[data-cat-rows]");
	var empty = document.querySelector("[data-cat-empty]");
	var pageStatus = document.querySelector("[data-page-status]");
	var firstTab = document.querySelector("[data-cat-tabs] [data-tab]");
	var state = {
		tab: firstTab ? firstTab.dataset.tab : "", q: "", item_group: "", status: "active",
		make: "", papers: "", dcr: "", phase: "", topology: "",
		component_type: "", contains_item: "", parts_min: "", parts_max: ""
	};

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
	function call(method, args) {
		return fetch("/api/method/" + API + method, {
			method: "POST", credentials: "same-origin",
			headers: { "X-Frappe-CSRF-Token": csrf, "Accept": "application/json", "Content-Type": "application/json" },
			body: JSON.stringify(args || {})
		}).then(function (r) {
			return r.json().catch(function () { return {}; }).then(function (body) {
				if (!r.ok) throw new Error(serverMessage(body) || (r.status === 403 ? "You do not have permission to do that." : "That did not go through. Try again."));
				return body.message;
			});
		}, function () { throw new Error("Could not reach the server. Check your connection and try again."); });
	}
	function setStatus(el, text, tone) {
		el.textContent = text || "";
		el.dataset.tone = tone || "";
		el.hidden = !text;
	}
	function icon(name) { return '<svg class="a3s-ic" aria-hidden="true"><use href="#ic-' + name + '"></use></svg>'; }
	function money(n) { return n ? "₹" + Number(n).toLocaleString("en-IN", { maximumFractionDigits: 2 }) : "—"; }
	function num(n) { return (Number(n) || 0).toLocaleString("en-IN", { maximumFractionDigits: 3 }); }
	function bound(value) {
		if (value === "") return null;
		var parsed = Number(value);
		return Number.isFinite(parsed) ? parsed : null;
	}
	function editLink(name, label) {
		return '<a class="a3s-table__link" href="' + EDIT + "?name=" + encodeURIComponent(name) + '">' + esc(label) + "</a>";
	}
	function editBtn(name, label) {
		return '<a class="a3s-icon-btn a3s-icon-btn--framed" href="' + EDIT + "?name=" + encodeURIComponent(name) +
			'" title="Edit" aria-label="Edit ' + esc(label) + '">' + icon("edit") + "</a>";
	}
	function copyBtn(name, label) {
		return '<a class="a3s-icon-btn a3s-icon-btn--framed" href="' + EDIT + "?copy=" + encodeURIComponent(name) +
			'" title="Duplicate" aria-label="Duplicate ' + esc(label) + '">' + icon("stack") + "</a>";
	}
	function actBtn(act, title, ic, label) {
		return '<button type="button" class="a3s-icon-btn a3s-icon-btn--framed" data-act="' + act + '" title="' + title +
			'" aria-label="' + title + " " + esc(label) + '">' + icon(ic) + "</button>";
	}
	function delBtn(label) {
		return '<button type="button" class="a3s-icon-btn a3s-icon-btn--danger" data-act="delete" title="Delete" aria-label="Delete ' +
			esc(label) + '">' + icon("trash") + "</button>";
	}
	function badge(text, tone) { return '<span class="a3s-badge a3s-badge--' + tone + '">' + esc(text) + "</span>"; }

	/* ------------------------------------------------------------------ each list's rows */
	var KINDS = { panel: "Panel", inverter: "Inverter", meter: "Meter" };
	var views = {
		items: {
			list: function () { return boot.items; },
			key: function (r) { return r.name; },
			tab: function (r, t) { return !t || (t === "other" ? !r.kind : r.kind === t); },
			keep: function (r) {
				if (state.item_group && r.item_group !== state.item_group) return false;
				if (state.status && (state.status === "active" ? !!r.disabled : !r.disabled)) return false;
				if (state.make && r.make !== state.make) return false;
				if (state.papers === "available" && !r.papers) return false;
				if (state.papers === "missing" && r.papers) return false;
				if (state.dcr && (r.kind !== "panel" || (state.dcr === "dcr" ? !r.is_dcr : !!r.is_dcr))) return false;
				if (state.phase && (r.kind !== "inverter" || r.phase !== state.phase)) return false;
				if (state.topology && (r.kind !== "inverter" || r.inverter_topology !== state.topology)) return false;
				return true;
			},
			text: function (r) { return [r.name, r.item_name, r.item_group, r.make_name, r.model, r.capacity].join(" "); },
			row: function (r) {
				var spec = [r.make_name, r.model, r.capacity].filter(Boolean).join(" · ");
				var papers = r.kind
					? '<span class="a3s-pkg__chip' + (r.papers ? " is-set" : " is-missing") + '">' + (r.papers ? r.papers + (r.papers === 1 ? " paper" : " papers") : "No papers") + "</span>"
					: '<span class="a3s-table__muted">—</span>';
				return "<td data-label=\"Item\">" + editLink(r.name, r.item_name || r.name) +
					'<span class="a3s-table__meta">' + esc(r.name !== r.item_name ? r.name + " · " : "") + esc(r.stock_uom) +
					(r.is_bundle ? " · Bundle" : "") + (r.default_bom ? " · BOM" : "") + "</span></td>" +
					'<td data-label="Group">' + esc(r.item_group) + (r.kind ? '<span class="a3s-table__meta">' + KINDS[r.kind] + "</span>" : "") + "</td>" +
					'<td data-label="Specification">' + (spec ? esc(spec) : '<span class="a3s-table__muted">—</span>') + "</td>" +
					'<td data-label="Papers">' + papers + "</td>" +
					'<td data-label="Status" class="a3s-table__status">' + (r.disabled ? badge("Disabled", "lost-quotation") : badge("Active", "converted")) + "</td>" +
					'<td><div class="a3s-users__actions">' + editBtn(r.name, r.item_name) + copyBtn(r.name, r.item_name) +
					(r.disabled ? actBtn("enable", "Enable", "check", r.item_name) : actBtn("disable", "Disable", "power", r.item_name)) + delBtn(r.item_name || r.name) + "</div></td>";
			}
		},
		bundles: {
			list: function () { return boot.bundles; },
			key: function (r) { return r.name; },
			tab: function (r, t) { return !t || (t === "active" ? !r.disabled : !!r.disabled); },
			keep: function (r) {
				if (state.component_type && !r.parts.some(function (p) {
					return (p.kind || "other") === state.component_type;
				})) return false;
				if (state.contains_item && !r.parts.some(function (p) { return p.item === state.contains_item; })) return false;
				var minParts = bound(state.parts_min);
				var maxParts = bound(state.parts_max);
				if (minParts !== null && r.parts.length < minParts) return false;
				if (maxParts !== null && r.parts.length > maxParts) return false;
				return true;
			},
			text: function (r) { return [r.name, r.label, r.description].concat(r.parts.map(function (p) { return p.label + " " + p.item; })).join(" "); },
			row: function (r) {
				var shown = r.parts.slice(0, 3).map(function (p) { return num(p.qty) + " × " + esc(p.label); }).join("<br>");
				var more = r.parts.length > 3 ? '<span class="a3s-table__meta">+ ' + (r.parts.length - 3) + " more</span>" : "";
				return '<td data-label="Bundle">' + editLink(r.name, r.label) + '<span class="a3s-table__meta">' +
					esc(r.description || (r.name !== r.label ? r.name : "")) + "</span></td>" +
					'<td data-label="Items in it">' + (shown || '<span class="a3s-table__muted">—</span>') + more + "</td>" +
					'<td data-label="Status" class="a3s-table__status">' + (r.disabled ? badge("Disabled", "lost-quotation") : badge("Active", "converted")) + "</td>" +
					'<td><div class="a3s-users__actions">' + editBtn(r.name, r.label) + copyBtn(r.name, r.label) +
					(r.disabled ? actBtn("enable", "Enable", "check", r.label) : actBtn("disable", "Disable", "power", r.label)) + delBtn(r.label) + "</div></td>";
			}
		},
		boms: {
			list: function () { return boot.boms; },
			key: function (r) { return r.name; },
			tab: function (r, t) {
				var on = r.docstatus === 1 && r.is_active;
				return !t || (t === "active" ? on : !on);
			},
			keep: function () { return true; },
			text: function (r) { return [r.name, r.item, r.label].concat(r.used_by).join(" "); },
			row: function (r) {
				var status = r.docstatus !== 1 ? badge("Draft", "open")
					: !r.is_active ? badge("Switched off", "lost-quotation")
					: r.is_default ? badge("Default", "converted") : badge("Active", "open");
				var used = r.used_by.length ? esc(r.used_by.slice(0, 2).join(", ")) +
					(r.used_by.length > 2 ? '<span class="a3s-table__meta">+ ' + (r.used_by.length - 2) + " more</span>" : "")
					: '<span class="a3s-table__muted">—</span>';
				var on = r.docstatus === 1 && r.is_active;
				return '<td data-label="BOM">' + editLink(r.name, r.label) + '<span class="a3s-table__meta">' + esc(r.name) + "</span></td>" +
					'<td data-label="Lines" class="a3s-table__num">' + r.lines + "</td>" +
					'<td data-label="Cost" class="a3s-table__num">' + money(r.total_cost) + "</td>" +
					'<td data-label="Status" class="a3s-table__status">' + status + "</td>" +
					'<td data-label="Used by">' + used + "</td>" +
					'<td><div class="a3s-users__actions">' + editBtn(r.name, r.name) + copyBtn(r.name, r.name) +
					(on && !r.is_default ? actBtn("default", "Make default", "star", r.name) : "") +
					(r.docstatus === 1 ? (on ? actBtn("off", "Switch off", "power", r.name) : actBtn("on", "Switch on", "check", r.name)) : "") +
					delBtn(r.name) + "</div></td>";
			}
		}
	};
	var view = views[kind];

	/* ------------------------------------------------------------------ render */
	function render() {
		var q = state.q.toLowerCase();
		var all = view.list();
		var base = all.filter(function (r) { return view.keep(r) && (!q || view.text(r).toLowerCase().indexOf(q) !== -1); });
		var list = base.filter(function (r) { return view.tab(r, state.tab); });
		rows.innerHTML = list.map(function (r) { return '<tr data-key="' + esc(view.key(r)) + '">' + view.row(r) + "</tr>"; }).join("");
		document.querySelectorAll("[data-cat-tabs] [data-tab]").forEach(function (b) {
			var n = b.querySelector("[data-count]");
			if (n) n.textContent = base.filter(function (r) { return view.tab(r, b.dataset.tab); }).length;
		});
		empty.hidden = list.length > 0;
		var filtered = all.length > 0;
		empty.querySelector(".a3s-empty__title").textContent = filtered ? "No match" : "No " + (kind === "boms" ? "BOMs" : kind) + " yet";
		empty.querySelector(".a3s-empty__text").textContent = filtered
			? "Try another tab or filter, or clear the search." : "Create the first one and it will appear here.";
	}
	function reload() {
		return call(kind, {}).then(function (d) { boot = d; render(); });
	}
	function find(key) { return view.list().find(function (r) { return view.key(r) === key; }); }

	document.querySelector("[data-cat-tabs]").addEventListener("click", function (e) {
		var b = e.target.closest("[data-tab]");
		if (!b) return;
		state.tab = b.dataset.tab;
		document.querySelectorAll("[data-cat-tabs] [data-tab]").forEach(function (x) { x.setAttribute("aria-selected", String(x === b)); });
		render();
	});
	document.querySelectorAll("[data-cat-filter]").forEach(function (sel) {
		sel.addEventListener(sel.tagName === "INPUT" ? "input" : "change", function () {
			state[sel.dataset.catFilter] = sel.value;
			render();
		});
	});
	document.querySelector("[data-cat-search]").addEventListener("input", function (e) { state.q = e.target.value.trim(); render(); });

	/* ------------------------------------------------------------------ row actions */
	var ACTIONS = {
		items: {
			disable: function (r) { return call("set_item_disabled", { name: r.name, disabled: 1 }).then(function () { return (r.item_name || r.name) + " is disabled. It is no longer offered."; }); },
			enable: function (r) { return call("set_item_disabled", { name: r.name, disabled: 0 }).then(function () { return (r.item_name || r.name) + " is active again."; }); }
		},
		bundles: {
			disable: function (r) { return call("set_bundle_disabled", { name: r.name, disabled: 1 }).then(function () { return r.label + " is disabled."; }); },
			enable: function (r) { return call("set_bundle_disabled", { name: r.name, disabled: 0 }).then(function () { return r.label + " is active again."; }); }
		},
		boms: {
			"default": function (r) { return call("set_bom_state", { name: r.name, action: "default" }).then(function () { return r.name + " is now the default BOM for " + r.label + "."; }); },
			off: function (r) { return call("set_bom_state", { name: r.name, action: "off" }).then(function () { return r.name + " is switched off."; }); },
			on: function (r) { return call("set_bom_state", { name: r.name, action: "on" }).then(function () { return r.name + " is switched on."; }); }
		}
	};
	/* Delete: what uses it is listed first, each on its own page (portal_delete_links.js). */
	var NOUNS = { items: ["item", "item"], bundles: ["bundle", "bundle"], boms: ["bom", "BOM"] };
	function confirmDelete(r) {
		var label = r.item_name || r.label || r.name;
		window.a3sDeleteDialog({
			kind: NOUNS[kind][0], name: r.name, label: label, noun: NOUNS[kind][1],
			done: function () { reload().then(function () { setStatus(pageStatus, "Deleted " + label + ".", "ok"); }); }
		});
	}
	rows.addEventListener("click", function (e) {
		var btn = e.target.closest("button[data-act]");
		if (!btn) return;
		var r = find(btn.closest("tr").dataset.key);
		if (r && btn.dataset.act === "delete") return confirmDelete(r);
		var act = r && ACTIONS[kind][btn.dataset.act];
		if (!act) return;
		btn.disabled = true;
		btn.classList.add("is-busy");
		act(r).then(function (msg) {
			return reload().then(function () { setStatus(pageStatus, msg, "ok"); });
		}).catch(function (err) {
			btn.disabled = false;
			btn.classList.remove("is-busy");
			setStatus(pageStatus, err.message, "error");
		});
	});

	/* A save on the editor comes back here with ?saved=<name>: say so once. */
	var saved = new URLSearchParams(location.search).get("saved");
	if (saved) {
		setStatus(pageStatus, "Saved " + saved + ".", "ok");
		history.replaceState(null, "", location.pathname);
	}
	render();
})();
