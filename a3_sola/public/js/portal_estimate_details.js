/* Copyright (c) 2026, Acube Innovations and contributors
 * For license information, please see license.txt
 *
 * Step one of the design estimate builder. Next saves the details and the options -
 * creating the estimate the first time - and moves on to step two, where each option is a
 * tab. The server validates; this only collects, and keeps each option row's choices to
 * what its package offers.
 */
(function () {
	"use strict";

	var form = document.getElementById("a3s-de-details");
	if (!form) return;

	var next = document.getElementById("a3s-de-next");
	var status = document.getElementById("a3s-de-status");
	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : "";

	function setStatus(text, kind) {
		status.textContent = text || "";
		status.classList.toggle("is-error", kind === "error");
	}

	function serverMessage(data) {
		try {
			var msgs = JSON.parse((data && data._server_messages) || "[]");
			var last = msgs.length ? JSON.parse(msgs[msgs.length - 1]) : null;
			if (last && last.message) return String(last.message).replace(/<br\s*\/?>/g, " ").replace(/<[^>]*>/g, "");
		} catch (e) { /* fall through */ }
		return (data && data.exception) ? String(data.exception).split(":").slice(1).join(":").trim() : "";
	}

	/* A field that only applies to one answer - the subsidy scheme - shows with that answer. */
	var conditional = form.querySelectorAll("[data-show-when]");
	function applyConditions() {
		Array.prototype.forEach.call(conditional, function (wrap) {
			var parts = wrap.dataset.showWhen.split("=");
			var source = document.getElementById("fld-" + parts[0]);
			wrap.hidden = !(source && source.value === parts.slice(1).join("="));
		});
	}
	Array.prototype.forEach.call(conditional, function (wrap) {
		var source = document.getElementById("fld-" + wrap.dataset.showWhen.split("=")[0]);
		if (source) source.addEventListener("change", applyConditions);
	});
	applyConditions();

	/* The search box over each long link field: portal_combo.js. */
	var wireCombo = window.a3sCombo.wire;
	Array.prototype.forEach.call(form.querySelectorAll("[data-combo]"), wireCombo);

	/* A lead narrows the consumers to its own, and the consumers narrow the surveys to
	   theirs; with one left, it is chosen. A choice that no longer fits is cleared. */
	var leadField = document.getElementById("fld-lead");
	var consumerField = document.getElementById("fld-solar_consumer");
	var surveyField = document.getElementById("fld-site_survey");

	function setField(select, value) {
		if (select.value === value) return;
		select.value = value;
		select.dispatchEvent(new Event("a3s:sync"));
		select.dispatchEvent(new Event("change", { bubbles: true }));
	}
	function keepOnly(select, fits) {
		var left = [];
		Array.prototype.forEach.call(select.options, function (o) {
			if (!o.value) return;
			var off = !fits(o);
			o.hidden = off;
			o.disabled = off;
			if (!off) left.push(o.value);
		});
		if (select.value && left.indexOf(select.value) === -1) setField(select, "");
		return left;
	}
	function narrow() {
		var lead = leadField ? leadField.value : "";
		var consumers = null;
		if (consumerField) {
			var mine = keepOnly(consumerField, function (o) { return !lead || o.dataset.lead === lead; });
			if (lead && !consumerField.value && mine.length === 1) setField(consumerField, mine[0]);
			consumers = consumerField.value ? [consumerField.value] : (lead ? mine : null);
		}
		if (surveyField) {
			var surveys = keepOnly(surveyField, function (o) { return !consumers || consumers.indexOf(o.dataset.consumer) !== -1; });
			if (consumers && !surveyField.value && surveys.length === 1) setField(surveyField, surveys[0]);
		}
	}
	if (leadField) leadField.addEventListener("change", narrow);
	if (consumerField) consumerField.addEventListener("change", narrow);
	narrow();

	/* A survey chosen first brings its consumer, and the consumer its lead. */
	function optionOf(select, value) {
		return Array.prototype.filter.call(select.options, function (o) { return o.value === value; })[0];
	}
	if (surveyField && consumerField) {
		surveyField.addEventListener("change", function () {
			var picked = surveyField.value && optionOf(surveyField, surveyField.value);
			if (picked && picked.dataset.consumer && !consumerField.value) setField(consumerField, picked.dataset.consumer);
		});
	}
	if (consumerField && leadField) {
		consumerField.addEventListener("change", function () {
			var picked = consumerField.value && optionOf(consumerField, consumerField.value);
			if (picked && picked.dataset.lead && !leadField.value) setField(leadField, picked.dataset.lead);
		});
	}

	/* Package Details: the package list follows the connection type - a package is listed
	   when it has an inverter of that phase - and an Off-Grid system cannot take subsidy. A
	   choice the rules no longer allow is cleared, and the page says why. */
	var phaseField = document.getElementById("fld-connection_type");
	var packageField = document.getElementById("fld-solar_package");
	var systemField = document.getElementById("fld-system_type");
	var subsidyField = document.getElementById("fld-subsidy_option");
	/* A DCR-compliant package is a subsidy package: with subsidy only those are listed, and
	   without subsidy only the rest - each is priced off its own price list. */
	function packageFits(o, phase, subsidy, system) {
		var phases = o.dataset.phases ? o.dataset.phases.split("|") : [];
		if (phase && phases.length && phases.indexOf(phase) === -1) return "phase";
		/* An On-Grid estimate is built on an On-Grid package, a Hybrid one on a Hybrid package. */
		if (system && o.dataset.systemType && o.dataset.systemType !== system) return "system";
		if (subsidy === "With Subsidy" && o.dataset.dcr === "0") return "dcr";
		if (subsidy === "Without Subsidy" && o.dataset.dcr === "1") return "subsidy";
		return "";
	}
	function droppedNote(o, why, phase, system) {
		return "\u201c" + o.textContent + "\u201d " + (why === "system"
			? "is for " + o.dataset.systemType + " systems, so it was cleared. Choose a package for " + system + "."
			: why === "dcr"
			? "is not DCR compliant, and subsidy needs DCR panels, so it was cleared. Choose a DCR package."
			: why === "subsidy"
			? "is a subsidy (DCR) package, so it was cleared. Choose a non-subsidy package."
			: why === "capacity"
			? "is a " + o.dataset.capacity + " kW package, not the capacity entered, so it was cleared."
			: "has no " + phase + " inverter, so it was cleared. Choose a " + phase + " package.");
	}
	function packageRules() {
		if (packageField) {
			var dropped = null, why = "";
			var phase = phaseField ? phaseField.value : "";
			keepOnly(packageField, function (o) {
				var off = packageFits(o, phase, subsidyField ? subsidyField.value : "", systemField ? systemField.value : "");
				if (off && o.value === packageField.value) { dropped = o; why = off; }
				return !off;
			});
			if (dropped) setStatus(droppedNote(dropped, why, phase, systemField ? systemField.value : ""));
		}
		if (subsidyField) {
			/* Subsidy is only for the subsidy tariff (LT-I, domestic), and never Off-Grid. A
			   tariff not chosen yet does not rule it out. */
			var tariff = document.getElementById("fld-tariff_code");
			var needed = subsidyField.dataset.subsidyTariff;
			var wrongTariff = !!(needed && tariff && tariff.value && tariff.value !== needed);
			var offGrid = !!systemField && systemField.value === "Off-Grid";
			var blocked = wrongTariff || offGrid;
			Array.prototype.forEach.call(subsidyField.options, function (o) {
				if (o.value === "With Subsidy") { o.disabled = blocked; o.hidden = blocked; }
			});
			if (blocked && subsidyField.value === "With Subsidy") {
				subsidyField.value = "Without Subsidy";
				subsidyField.dispatchEvent(new Event("change", { bubbles: true }));
				var picked = tariff && tariff.selectedOptions[0];
				setStatus(wrongTariff
					? "Subsidy is only for " + needed + " customers; this one is " + (picked ? picked.textContent : tariff.value) + ", so Subsidy was set to Without Subsidy."
					: "An Off-Grid system cannot take subsidy, so Subsidy was set to Without Subsidy.");
			} else if (!blocked && /^(Subsidy is only for|An Off-Grid system cannot take subsidy)/.test(status.textContent)) {
				setStatus("");  // subsidy is allowed again: the reason it was not no longer applies
			}
		}
	}
	/* Subsidy again, with no scheme chosen: the default scheme (PM Surya Ghar) comes back. */
	var schemeField = document.getElementById("fld-subsidy_scheme");
	if (subsidyField && schemeField && schemeField.dataset.default) {
		subsidyField.addEventListener("change", function () {
			if (subsidyField.value === "With Subsidy" && !schemeField.value) setField(schemeField, schemeField.dataset.default);
		});
	}
	if (phaseField) phaseField.addEventListener("change", packageRules);
	if (subsidyField) subsidyField.addEventListener("change", packageRules);
	if (systemField) systemField.addEventListener("change", packageRules);
	var tariffSelect = document.getElementById("fld-tariff_code");
	if (tariffSelect) tariffSelect.addEventListener("change", packageRules);
	packageRules();

	/* The Electricity Tariff is the chosen consumer's KSEB code, unless one was chosen here. */
	var tariffField = document.getElementById("fld-tariff_code");
	if (tariffField && consumerField) {
		var tariffFilled = tariffField.value;  // what the page or this last put there
		consumerField.addEventListener("change", function () {
			if (tariffField.value && tariffField.value !== tariffFilled) return;  // chosen by hand
			var picked = consumerField.value && optionOf(consumerField, consumerField.value);
			var code = picked && picked.dataset.tariff;
			if (code && optionOf(tariffField, code)) {
				setField(tariffField, code);
				tariffFilled = code;
			}
		});
	}

	/* The "?" beside the tariff: what the chosen KSEB code covers, kept in step with the
	   field while it is open. Closes on a click elsewhere or Escape. */
	Array.prototype.forEach.call(form.querySelectorAll("[data-help]"), function (btn) {
		var fieldname = btn.dataset.help;
		var pop = document.getElementById("help-" + fieldname);
		var select = document.getElementById("fld-" + fieldname);
		var info = {};
		try { info = JSON.parse(document.getElementById("help-data-" + fieldname).textContent) || {}; } catch (e) { /* none */ }
		function fill() {
			pop.innerHTML = "";
			var c = select && info[select.value];
			if (!c) {
				pop.appendChild(node("p", "a3s-help__empty", "Choose a tariff code to see who it applies to."));
				return;
			}
			pop.appendChild(node("p", "a3s-help__code", c.code));
			pop.appendChild(node("p", "a3s-help__name", c.name));
			var dl = node("dl", "a3s-help__rows");
			[["Supply", c.group], ["Voltage level", c.voltage], ["Usage & applicability", c.usage]].forEach(function (r) {
				if (!r[1]) return;
				var row = node("div");
				row.appendChild(node("dt", "", r[0]));
				row.appendChild(node("dd", "", r[1]));
				dl.appendChild(row);
			});
			pop.appendChild(dl);
		}
		function toggle(open) {
			if (open) fill();
			pop.hidden = !open;
			btn.setAttribute("aria-expanded", open ? "true" : "false");
		}
		btn.addEventListener("click", function (e) { e.stopPropagation(); toggle(pop.hidden); });
		pop.addEventListener("click", function (e) { e.stopPropagation(); });
		document.addEventListener("click", function () { if (!pop.hidden) toggle(false); });
		document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !pop.hidden) { toggle(false); btn.focus(); } });
		if (select) select.addEventListener("change", function () { if (!pop.hidden) fill(); });
	});

	/* The consumer's details beside the Consumer fields, refreshed as the lead or consumer
	   changes. The server reads them with the person's own permissions. */
	var profile = document.getElementById("a3s-de-profile");
	function node(tag, cls, text) {
		var n = document.createElement(tag);
		if (cls) n.className = cls;
		if (text !== undefined) n.textContent = text;
		return n;
	}
	function paintProfile(p) {
		profile.innerHTML = "";
		if (!p) {
			profile.appendChild(node("p", "a3s-de-profile__empty", "Choose a lead or a customer to see their details here."));
			return;
		}
		profile.appendChild(node("p", "a3s-de-profile__source", p.source + " \u00b7 " + p.name));
		profile.appendChild(node("p", "a3s-de-profile__name", p.title));
		var dl = node("dl", "a3s-de-profile__rows");
		(p.rows || []).forEach(function (r) {
			var row = node("div");
			row.appendChild(node("dt", "", r.label));
			row.appendChild(node("dd", "", r.value));
			dl.appendChild(row);
		});
		profile.appendChild(dl);
	}
	function refreshProfile() {
		var lead = document.getElementById("fld-lead");
		var consumer = document.getElementById("fld-solar_consumer");
		var query = "lead=" + encodeURIComponent(lead ? lead.value : "") +
			"&solar_consumer=" + encodeURIComponent(consumer ? consumer.value : "");
		profile.classList.add("is-loading");
		fetch("/api/method/a3_sola.api.portal_estimate.profile?" + query, {
			credentials: "same-origin", headers: { "Accept": "application/json" }
		}).then(function (r) { return r.json(); })
		  .then(function (data) { paintProfile(data && data.message); })
		  .catch(function () { /* keep what was shown */ })
		  .then(function () { profile.classList.remove("is-loading"); });
	}
	if (profile) {
		["fld-lead", "fld-solar_consumer"].forEach(function (id) {
			var el = document.getElementById(id);
			if (el) el.addEventListener("change", refreshProfile);
		});
	}

	/* Package & Options: one row per package offered, one of them recommended. A row's
	   subsidy scheme only shows when that row is with subsidy, and its panel, inverter and
	   battery are the ones its package offers. */
	var optionsBody = form.querySelector("[data-options]");
	var template = document.getElementById("a3s-de-option-template");
	var sizingCard = document.getElementById("a3s-de-sizing");
	var packages = {};
	try { packages = JSON.parse(document.getElementById("a3s-de-packages").textContent) || {}; } catch (e) { /* none */ }
	var money = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });

	/* The panel, inverter and battery are not chosen here: each is the package's own - its
	   default, or the inverter an option was added for (expandInverters) - carried in a hidden
	   list, and changed on the next step. Inverters are those of the row's connection type, a
	   battery only for Off-Grid and Hybrid. The inverter and the panel are shown as one text
	   ("inverter / panel"), so options of the same package tell apart. */
	function fillComponents(tr) {
		function field(name) { return tr.querySelector('[data-field="' + name + '"]'); }
		var pkg = field("solar_package");
		var info = packages[pkg ? pkg.value : ""] || null;
		var phase = field("connection_type") ? field("connection_type").value : "";
		var system = field("system_type") ? field("system_type").value : "";
		var picked = {};  // each component's chosen label, for the text below
		/* An option that is one of the package's Pricing Options takes that row's panel and
		   inverter; a row the package (or the connection) no longer has is let go. */
		var pricingInput = tr.querySelector("[data-pricing]");
		var combo = pricingRow(info, phase, pricingInput ? pricingInput.value : "");
		if (pricingInput && !combo) pricingInput.value = "";
		Array.prototype.forEach.call(tr.querySelectorAll("[data-component]"), function (select) {
			var wrap = select.closest(".a3s-de-sizing__part");
			var onlyFor = wrap && wrap.dataset.onlyFor ? wrap.dataset.onlyFor.split("|") : null;
			var applies = !onlyFor || onlyFor.indexOf(system) !== -1;
			var list = info && applies ? (info[select.dataset.component] || []) : [];
			if (select.dataset.component === "inverters" && phase) {
				list = list.filter(function (o) { return !o.phase || o.phase === phase; });
			}
			var keep = select.value || select.dataset.value || "";
			if (combo && select.dataset.component === "inverters") keep = combo.inverter;
			if (combo && select.dataset.component === "panels") keep = combo.panel;
			select.innerHTML = "";
			if (!list.length) select.appendChild(new Option("", ""));
			list.forEach(function (o) {
				var price = o.cost ? " — " + money.format(o.cost) : "";
				select.appendChild(new Option(o.label + price + (o["default"] ? " (default)" : ""), o.value));
			});
			var offered = list.some(function (o) { return o.value === keep; });
			var fallback = list.filter(function (o) { return o["default"]; })[0] || list[0];
			select.value = offered ? keep : (fallback ? fallback.value : "");
			select.dataset.value = select.value;
			var chosenOne = list.filter(function (o) { return o.value === select.value; })[0];
			picked[select.dataset.component] = chosenOne ? chosenOne.label : "";
			var text = wrap && wrap.querySelector("[data-component-text]");
			if (text) wrap.hidden = !applies || !info;
		});
		/* The inverter on one line, the panel it is costed on under it: the panel the package's
		   Pricing Options pair that inverter with (one make can come in several wattages, so
		   the make alone does not say which). */
		var shown = tr.querySelector("[data-component-text]");
		if (shown) {
			var invSel = tr.querySelector('[data-component="inverters"]');
			var invRow = info && invSel ? (info.inverters || []).filter(function (o) { return o.value === invSel.value; })[0] : null;
			var panelText = combo ? combo.panel_label : ((invRow && invRow.panel_label) || picked.panels);
			var inverterText = combo ? combo.inverter_label : picked.inverters;
			shown.textContent = [inverterText, panelText].filter(Boolean).join("\n") || "\u2014";
			shown.title = shown.textContent.replace("\n", " / ");
		}
		/* The option's price: the package built with the inverter chosen (the price list's MRP). */
		var cost = tr.querySelector("[data-package-cost]");
		var inv = tr.querySelector('[data-component="inverters"]');
		var chosen = info && inv ? (info.inverters || []).filter(function (o) { return o.value === inv.value; })[0] : null;
		var price = combo && combo.cost ? combo.cost : chosen && chosen.cost ? chosen.cost : (info ? info.package_cost : 0);
		if (cost) cost.textContent = price ? "System price " + money.format(price) : "";
	}

	/* The package's Pricing Options for a connection, the default first; one of them by name. */
	function pricingRows(info, phase) {
		var list = info ? (info.pricing || []).filter(function (o) { return !phase || !o.phase || o.phase === phase; }) : [];
		return list.filter(function (o) { return o["default"]; }).concat(list.filter(function (o) { return !o["default"]; }));
	}
	function pricingRow(info, phase, name) {
		return name ? pricingRows(info, phase).filter(function (o) { return o.value === name; })[0] || null : null;
	}

	function optionRows() {
		return optionsBody ? Array.prototype.slice.call(optionsBody.querySelectorAll("[data-option]")) : [];
	}

	/* A row lists only the packages for its connection type, and an Off-Grid row cannot take
	   subsidy. A choice the row no longer allows is cleared rather than left to fail the save. */
	function applyRowRules(tr) {
		function field(name) { return tr.querySelector('[data-field="' + name + '"]'); }
		if (tr.dataset.locked) return;  // saved as its own estimate: changed there
		var phase = field("connection_type");
		var pkg = field("solar_package");
		var system = field("system_type");
		var subsidy = field("subsidy_option");
		if (system && subsidy) {
			/* Subsidy is only for the subsidy tariff (LT-I, domestic), and never Off-Grid. */
			var tariff = document.getElementById("fld-tariff_code");
			var needed = sizingCard ? sizingCard.dataset.subsidyTariff : "";
			var wrongTariff = !!(needed && tariff && tariff.value && tariff.value !== needed);
			var blocked = wrongTariff || system.value === "Off-Grid";
			Array.prototype.forEach.call(subsidy.options, function (o) {
				if (o.value === "With Subsidy") { o.disabled = blocked; o.hidden = blocked; }
			});
			if (blocked && subsidy.value === "With Subsidy") {
				subsidy.value = "Without Subsidy";
				setStatus(wrongTariff
					? "Subsidy is only for " + needed + " customers, so the option was set to Without Subsidy."
					: "An Off-Grid system cannot take subsidy, so the option was set to Without Subsidy.");
			}
			var scheme = field("subsidy_scheme");
			if (scheme && subsidy.value === "With Subsidy" && !scheme.value && scheme.dataset["default"]) scheme.value = scheme.dataset["default"];
		}
		if (pkg) {
			var phaseValue = phase ? phase.value : "";
			var why = "";
			var options = Array.prototype.filter.call(pkg.options, function (o) { return !!o.value; });
			var reason = {};
			var fitting = options.filter(function (o) {
				reason[o.value] = packageFits(o, phaseValue, subsidy ? subsidy.value : "", system ? system.value : "");
				return !reason[o.value];
			});
			/* A capacity typed on the option lists the packages of that size; with none of that
			   size for these choices, the nearest size, and the page says so. */
			var capField = field("override_capacity_kw");
			var cap = capField ? parseFloat(capField.value) : NaN;
			var capNote = "";
			if (cap > 0 && fitting.length) {
				var size = function (o) { return parseFloat(o.dataset.capacity || "0"); };
				var keep = fitting.filter(function (o) { return Math.abs(size(o) - cap) < 0.001; });
				if (!keep.length) {
					var gap = Math.min.apply(null, fitting.map(function (o) { return Math.abs(size(o) - cap); }));
					keep = fitting.filter(function (o) { return Math.abs(Math.abs(size(o) - cap) - gap) < 0.001; });
					capNote = "No " + cap + " kW package for these choices; showing the nearest, "
						+ keep.map(size).filter(function (v, i, a) { return a.indexOf(v) === i; }).join(" / ") + " kW.";
				}
				fitting.forEach(function (o) { if (keep.indexOf(o) === -1) reason[o.value] = "capacity"; });
				fitting = keep;
			}
			options.forEach(function (o) {
				var off = reason[o.value];
				o.hidden = !!off;
				o.disabled = !!off;
				if (off && o.value === pkg.value) why = off;
			});
			var dropped = pkg.selectedOptions[0];
			var said = "";
			if (dropped && dropped.disabled) {
				pkg.value = "";
				said = droppedNote(dropped, why, phaseValue, system ? system.value : "");
				setStatus(said);
			} else if (capNote) {
				said = capNote;
				setStatus(said);
			} else if (options.length && !fitting.length) {
				/* Nothing fits: say which choice empties the list rather than show it blank. */
				var subsidyValue = subsidy ? subsidy.value : "";
				setStatus("No active package fits " + [phaseValue, system ? system.value : "", subsidyValue].filter(Boolean).join(", ") + ". "
					+ (subsidyValue === "Without Subsidy"
						? "Every package that fits is a subsidy (DCR) package - add a non-subsidy package, or choose With Subsidy."
						: "Add a package for these choices, or change them."));
			}
			/* One package left for these choices: it is the one. With a size to go by, several
			   left: the best of them - an Active package before a Draft one, else the first - and
			   the page says which. A package cleared by hand is left clear. */
			if (!pkg.value && fitting.length === 1) {
				pkg.value = fitting[0].value;
				pkg.dispatchEvent(new Event("a3s:sync"));
			} else if (!pkg.value && fitting.length > 1 && cap > 0 && tr.dataset.autoPick !== "off") {
				var best = fitting.filter(function (o) { return o.dataset.packageStatus === "Active"; })[0] || fitting[0];
				pkg.value = best.value;
				pkg.dispatchEvent(new Event("a3s:sync"));
				setStatus((said ? said + " " : "") + "\u201c" + best.textContent.trim() + "\u201d was chosen for this option as the nearest fit; choose another if it suits better.");
			}
		}
	}

	function applyRowConditions(tr) {
		applyRowRules(tr);
		fillComponents(tr);
		Array.prototype.forEach.call(tr.querySelectorAll("[data-row-show-when]"), function (wrap) {
			var parts = wrap.dataset.rowShowWhen.split("=");
			var source = tr.querySelector('[data-field="' + parts[0] + '"]');
			var on = !!source && source.value === parts.slice(1).join("=");
			wrap.hidden = !on;
			if (!on) Array.prototype.forEach.call(wrap.querySelectorAll("[data-field]"), function (el) { el.value = ""; });
		});
	}

	/* Each option row has an id of its own, so the rows it adds can be found again. */
	var uid = 0;
	function rowKey(tr) {
		function value(name) { var el = tr.querySelector('[data-field="' + name + '"]'); return el ? el.value : ""; }
		return value("solar_package") + "|" + value("connection_type");
	}

	function wireRow(tr) {
		tr.dataset.uid = String(++uid);
		if (!tr.dataset.expandedKey) tr.dataset.expandedKey = rowKey(tr);  // as it opened: nothing to add
		applyRowConditions(tr);
		/* The rules may have chosen the only package that fits as it opened: its other
		   inverters become options then too. */
		expandInverters(tr);
		tr.addEventListener("change", function (event) {
			if (event.target.matches("[data-include]")) return;
			if (event.target.matches('[data-field="solar_package"]')) tr.dataset.autoPick = event.target.value ? "" : "off";
			setStatus("");  // what the last change said no longer applies
			applyRowConditions(tr);
			expandInverters(tr);
		});
		var include = tr.querySelector("[data-include]");
		include.addEventListener("change", function () {
			if (!include.checked && tr.dataset.locked) {
				window.a3sConfirm({ title: "Leave this option out?", text: "This option is saved as its own estimate. Leave it out of this one? That estimate is kept.", ok: "Leave it out" })
					.then(function (yes) { if (!yes) include.checked = true; markIncluded(); });
				return;
			}
			markIncluded();
		});
		tr.querySelector("[data-remove-option]").addEventListener("click", function () {
			if (optionRows().length === 1) {
				setStatus("Keep at least one option.", "error");
				return;
			}
			function drop() { tr.remove(); renumber(); setStatus(""); }
			if (!tr.dataset.locked) return drop();
			window.a3sConfirm({ title: "Remove this option?", text: "This option is saved as its own estimate. Remove it from here? That estimate is kept.", ok: "Remove", danger: true })
				.then(function (yes) { if (yes) drop(); });
		});
	}

	/* Options are numbered in order, and renumbered when one is added or removed. */
	function renumber() {
		optionRows().forEach(function (tr, i) {
			var n = tr.querySelector("[data-option-number]");
			if (n) n.textContent = String(i + 1);
		});
		markIncluded();
	}

	/* The first ticked option is the recommended one - the estimate itself - unless it is
	   saved as an estimate of its own; unticked options are left out. */
	function recommendedRow() {
		return optionRows().filter(function (tr) { return tr.querySelector("[data-include]").checked && !tr.dataset.locked; })[0] || null;
	}
	function markIncluded() {
		var recommended = recommendedRow();
		optionRows().forEach(function (tr) {
			tr.classList.toggle("is-recommended", tr === recommended);
			tr.classList.toggle("is-excluded", !tr.querySelector("[data-include]").checked);
		});
	}

	/* A new option as a copy of another: usually only one thing changes. */
	function cloneRow(from) {
		var tr = template.content.querySelector("[data-option]").cloneNode(true);
		Array.prototype.forEach.call(tr.querySelectorAll("[data-field]"), function (el) {
			var source = from && from.querySelector('[data-field="' + el.dataset.field + '"]');
			if (el.dataset.component) el.dataset.value = source ? source.value : "";
			else el.value = source ? source.value : "";
		});
		return tr;
	}

	/* A package with more than one inverter for the option's connection is several options:
	   its default inverter on this one, then one option per other inverter, ticked, right
	   after it. Choosing another package (or connection) replaces the options it added. */
	function expandInverters(tr) {
		if (tr.dataset.locked || !template) return;
		var key = rowKey(tr);
		if (tr.dataset.expandedKey === key) return;
		tr.dataset.expandedKey = key;
		optionRows().forEach(function (row) {
			if (row.dataset.addedBy === tr.dataset.uid && !row.dataset.locked) row.remove();
		});
		var pkg = tr.querySelector('[data-field="solar_package"]').value;
		var phase = (tr.querySelector('[data-field="connection_type"]') || {}).value || "";
		var info = packages[pkg];
		var combos = pricingRows(info, phase);
		if (combos.length) {
			/* One option per Pricing Options row: its panel, its inverter, its price. */
			tr.querySelector("[data-pricing]").value = combos[0].value;
			fillComponents(tr);
			var last = tr;
			combos.slice(1).forEach(function (combo) {
				var row = cloneRow(tr);
				row.querySelector("[data-pricing]").value = combo.value;
				row.querySelector('[data-component="inverters"]').dataset.value = combo.inverter;
				row.querySelector('[data-component="panels"]').dataset.value = combo.panel;
				row.dataset.addedBy = tr.dataset.uid;
				row.dataset.expandedKey = key;
				last.parentNode.insertBefore(row, last.nextSibling);
				wireRow(row);
				last = row;
			});
			renumber();
			if (combos.length > 1) {
				setStatus("This package has " + combos.length + " pricing options, so each is an option of its own. Untick any you do not want.");
			}
			return;
		}
		var own0 = tr.querySelector("[data-pricing]");
		if (own0) own0.value = "";
		var inverters = info ? (info.inverters || []).filter(function (o) { return !phase || !o.phase || o.phase === phase; }) : [];
		if (inverters.length) {
			inverters = inverters.filter(function (o) { return o["default"]; }).concat(inverters.filter(function (o) { return !o["default"]; }));
			var own = tr.querySelector('[data-component="inverters"]');
			own.dataset.value = inverters[0].value;
			own.value = inverters[0].value;
			fillComponents(tr);
		}
		var after = tr;
		inverters.slice(1).forEach(function (inverter) {
			var row = cloneRow(tr);
			row.querySelector('[data-component="inverters"]').dataset.value = inverter.value;
			/* An inverter the price list builds on panels of its own takes them. */
			if (inverter.panel) row.querySelector('[data-component="panels"]').dataset.value = inverter.panel;
			row.dataset.addedBy = tr.dataset.uid;
			row.dataset.expandedKey = key;  // added for this package: adds nothing itself
			after.parentNode.insertBefore(row, after.nextSibling);
			wireRow(row);
			after = row;
		});
		renumber();
		if (inverters.length > 1) {
			setStatus("This package has " + inverters.length + " inverters, so each is an option of its own: "
				+ inverters.map(function (o) { return o.label.split(" \u00b7 ")[0]; }).join(", ")
				+ ". Untick any you do not want.");
		}
	}

	optionRows().forEach(wireRow);
	renumber();
	/* A survey chosen here gives its answers to the options not yet given a package: the
	   system, the phase found on site, the subsidy and the size (site_survey.estimate_answers);
	   the package then follows them. */
	if (surveyField) {
		surveyField.addEventListener("change", function () {
			var picked = surveyField.value && optionOf(surveyField, surveyField.value);
			if (!picked) return;
			var answers = { system_type: picked.dataset.systemType, connection_type: picked.dataset.phase,
				subsidy_option: picked.dataset.subsidy, override_capacity_kw: picked.dataset.capacity };
			optionRows().forEach(function (tr) {
				var pkg = tr.querySelector('[data-field="solar_package"]');
				if (tr.dataset.locked || (pkg && pkg.value)) return;
				var changed = false;
				Object.keys(answers).forEach(function (name) {
					var el = tr.querySelector('[data-field="' + name + '"]');
					if (!el || !answers[name] || el.value === answers[name]) return;
					el.value = answers[name];
					el.dispatchEvent(new Event("a3s:sync"));
					changed = true;
				});
				if (changed) { applyRowConditions(tr); expandInverters(tr); }
			});
		});
	}
	/* The tariff decides whether any option may take subsidy. */
	var tariffForRows = document.getElementById("fld-tariff_code");
	if (tariffForRows) tariffForRows.addEventListener("change", function () { optionRows().forEach(applyRowConditions); });

	var addOption = form.querySelector("[data-add-option]");
	if (addOption && template) {
		addOption.addEventListener("click", function () {
			var rows = optionRows();
			var tr = cloneRow(rows[rows.length - 1]);
			optionsBody.appendChild(tr);
			wireRow(tr);
			renumber();
			var first = tr.querySelector("[data-field]");
			if (first) first.focus();
		});
	}

	/* Only the ticked options are saved; the first of them is the recommended one. The panel,
	   inverter and battery go too though their lists are hidden: they are what makes one
	   option of a package differ from the next (fillComponents blanks one that does not apply). */
	function collectOptions() {
		var recommended = recommendedRow();
		return optionRows().filter(function (tr) { return tr.querySelector("[data-include]").checked; }).map(function (tr) {
			var row = { name: tr.dataset.name || null, is_recommended: tr === recommended ? 1 : 0 };
			Array.prototype.forEach.call(tr.querySelectorAll("[data-field]"), function (el) {
				if (el.dataset.component || !el.closest("[hidden]")) row[el.dataset.field] = el.value;
			});
			return row;
		});
	}

	form.addEventListener("submit", function (event) {
		event.preventDefault();
		if (optionsBody && !recommendedRow()) {
			setStatus("Tick at least one option that is not already saved as its own estimate.", "error");
			return;
		}
		var values = {};
		Array.prototype.forEach.call(form.elements, function (el) {
			if (el.name && !el.closest("[hidden]")) values[el.name] = el.value;
		});
		next.disabled = true;
		setStatus("Saving…");
		fetch("/api/method/a3_sola.api.portal_estimate.save_details", {
			method: "POST",
			credentials: "same-origin",
			headers: { "Content-Type": "application/json", "Accept": "application/json", "X-Frappe-CSRF-Token": csrf },
			body: JSON.stringify({ values: values, name: form.dataset.name || null, sizing_options: optionRows().length ? collectOptions() : null })
		}).then(function (r) {
			return r.json().catch(function () { return {}; }).then(function (data) { return { ok: r.ok, data: data }; });
		}).then(function (res) {
			if (res.ok && res.data.message) {
				window.location.assign(res.data.message.route);
				return;
			}
			next.disabled = false;
			setStatus(serverMessage(res.data) || "Could not save. Check the fields and try again.", "error");
		}).catch(function () {
			next.disabled = false;
			setStatus("Could not reach the server. Check your connection and try again.", "error");
		});
	});
})();
