/* Copyright (c) 2026, Acube Innovations and contributors
 * For license information, please see license.txt
 *
 * The proposal's version-history actions. Each one posts to the same whitelisted endpoint
 * the desk calls, so the history is written in one place regardless of where somebody is
 * working, and the page reloads to show what the server actually recorded rather than
 * guessing at it.
 */
(function () {
	"use strict";

	/* ---- the version actions: Generate in Next steps, the rest in the history */
	var panels = Array.prototype.slice.call(document.querySelectorAll("[data-proposal-actions]"));
	if (!panels.length) return;

	var name = panels[0].dataset.name;
	var status = panels[0].querySelector("[data-proposal-status]");
	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : "";
	var ENDPOINT = "a3_sola.solar_crm.doctype.solar_proposal.solar_proposal.";

	function setStatus(text, kind) {
		if (!status) return;
		status.textContent = text || "";
		status.classList.toggle("is-error", kind === "error");
		status.classList.toggle("is-success", kind === "success");
	}

	function busy(on) {
		panels.forEach(function (panel) {
			panel.querySelectorAll("button").forEach(function (b) { b.disabled = on; });
		});
	}

	/* Frappe returns a thrown message inside _server_messages as a JSON array. */
	function serverMessage(data) {
		try {
			var msgs = JSON.parse((data && data._server_messages) || "[]");
			if (!msgs.length) return "";
			var first = JSON.parse(msgs[0]);
			return (first && first.message) ? String(first.message).replace(/<[^>]*>/g, "") : "";
		} catch (e) {
			return "";
		}
	}

	/* Text into HTML, for labels built from record names. */
	function esc(text) {
		return String(text == null ? "" : text).replace(/[&<>"]/g, function (c) {
			return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
		});
	}

	/* What Create quotation and Revise choose from (portal_proposal_next.html). */
	var choices = (function () {
		var node = document.getElementById("a3s-proposal-choices");
		try { return node ? JSON.parse(node.textContent) : {}; } catch (e) { return {}; }
	})();
	var money = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });

	function post(method, args, working) {
		busy(true);
		setStatus(working);
		return fetch("/api/method/" + ENDPOINT + method, {
			method: "POST",
			credentials: "same-origin",
			headers: {
				"Content-Type": "application/json",
				"Accept": "application/json",
				"X-Frappe-CSRF-Token": csrf
			},
			body: JSON.stringify(Object.assign({ solar_proposal: name }, args || {}))
		}).then(function (response) {
			return response.json().catch(function () { return {}; })
				.then(function (data) { return { ok: response.ok, code: response.status, data: data }; });
		}).then(function (result) {
			if (result.ok) {
				var route = result.data && result.data.message && result.data.message.route;
				setStatus(route ? "Done. Opening it…" : "Saved. Refreshing…", "success");
				if (route) window.location.assign(route);
				else window.location.reload();
				return;
			}
			busy(false);
			if (result.code === 403) {
				setStatus("You do not have permission to do that.", "error");
				return;
			}
			setStatus(serverMessage(result.data) || "That did not go through. Try again.", "error");
		}).catch(function () {
			busy(false);
			setStatus("Could not reach the server. Check your connection and try again.", "error");
		});
	}

	/* ---- a small dialog, so an action can ask for what it needs ----------
	   A field is a select, a textarea, a text input, a list of radios ({value, title,
	   sub, tags}), or a part the action builds itself (`render`, returning a node). */
	function ask(title, fields, submitLabel, onSubmit, opts) {
		opts = opts || {};
		var back = document.createElement("div");
		back.className = "a3s-modal";
		back.innerHTML =
			'<div class="a3s-modal__panel' + (opts.wide ? " a3s-modal__panel--wide" : "") + '" role="dialog" aria-modal="true" aria-label="' + title + '">' +
			'<h3 class="a3s-modal__title">' + title + "</h3>" +
			'<form class="a3s-form a3s-modal__form"></form>' +
			"</div>";
		var form = back.querySelector("form");

		fields.forEach(function (f) {
			var wrap = document.createElement("div");
			wrap.className = "a3s-field";
			if (f.render) {
				wrap.appendChild(f.render());
				form.appendChild(wrap);
				return;
			}
			if (f.type === "radios") {
				wrap.innerHTML = '<fieldset class="a3s-choices-set"><legend>' + esc(f.label) + "</legend>" +
					'<div class="a3s-choices a3s-choices--scroll" data-radios="' + f.name + '">' +
					f.options.map(function (o) { return radio(f.name, o, String(o.value) === String(f.value)); }).join("") +
					"</div>" +
					(f.empty ? '<p class="a3s-field__hint" data-radios-empty' + (f.options.length ? " hidden" : "") + ">" + esc(f.empty) + "</p>" : "") +
					(f.hint ? '<p class="a3s-field__hint">' + esc(f.hint) + "</p>" : "") + "</fieldset>";
				form.appendChild(wrap);
				return;
			}
			var id = "mf-" + f.name;
			var control;
			if (f.type === "select") {
				control = '<select id="' + id + '" name="' + f.name + '">' +
					f.options.map(function (o) {
						var value = typeof o === "object" ? o.value : o;
						var label = typeof o === "object" ? o.label : o;
						return '<option value="' + esc(value) + '"' + (String(value) === String(f.value) ? " selected" : "") + ">" +
							esc(label) + "</option>";
					}).join("") +
					"</select>";
			} else if (f.type === "textarea") {
				control = '<textarea id="' + id + '" name="' + f.name + '" rows="3"></textarea>';
			} else {
				control = '<input type="text" id="' + id + '" name="' + f.name + '" value="' + (f.value || "") + '">';
			}
			wrap.innerHTML = '<label for="' + id + '">' + esc(f.label) + "</label>" + control +
				(f.hint ? '<p class="a3s-field__hint">' + esc(f.hint) + "</p>" : "");
			form.appendChild(wrap);
		});

		var actions = document.createElement("div");
		actions.className = "a3s-form__actions";
		actions.innerHTML =
			'<button type="submit" class="a3s-btn a3s-btn--primary">' + submitLabel + "</button>" +
			'<button type="button" class="a3s-btn a3s-btn--ghost" data-close>Cancel</button>';
		form.appendChild(actions);

		function close() { back.remove(); document.removeEventListener("keydown", onKey); }
		function onKey(e) { if (e.key === "Escape") close(); }
		document.addEventListener("keydown", onKey);
		back.addEventListener("click", function (e) { if (e.target === back || e.target.hasAttribute("data-close")) close(); });
		form.addEventListener("submit", function (e) {
			e.preventDefault();
			var values = {};
			fields.forEach(function (f) {
				if (!f.name) return;
				// One radio alone is the input itself, whose value is there checked or not.
				var el = form.elements[f.name];
				var value = el && el.type === "radio" ? (el.checked ? el.value : "") : (el && el.value) || "";
				values[f.name] = value.trim();
			});
			close();
			onSubmit(values);
		});

		document.body.appendChild(back);
		var first = form.querySelector("input:checked") || form.querySelector("input, select, textarea");
		if (first) first.focus();
		return { form: form, close: close };
	}

	/* One radio of a list (or a checkbox, `type`): a bold title with its tags, a smaller line
	   under it, and an amount at the right. One `taken` cannot be chosen, ever. */
	function radio(name, o, checked, type) {
		return '<label class="a3s-choice">' +
			'<input type="' + (type || "radio") + '" name="' + esc(name) + '" value="' + esc(o.value) + '"' +
			(checked ? " checked" : "") + (o.taken ? " disabled data-taken" : "") + ">" +
			'<span class="a3s-choice__text">' +
			'<span class="a3s-choice__title">' + esc(o.title) +
			(o.tags || []).map(function (t) { return ' <span class="a3s-pill a3s-pill--' + t.tone + '">' + esc(t.text) + "</span>"; }).join("") +
			"</span>" +
			(o.sub ? '<span class="a3s-choice__sub">' + esc(o.sub) + "</span>" : "") +
			"</span>" +
			(o.amount ? '<span class="a3s-choice__amount">' + esc(o.amount) + "</span>" : "") +
			"</label>";
	}

	/* A design estimate as Revise lists it: its package, then what it is built with. */
	function estimateRadio(e, fresh) {
		var tags = (e.versions || []).map(function (n) { return { tone: "muted", text: "Version " + n }; });
		if (fresh) tags.unshift({ tone: "green", text: "New" });
		return { value: e.value, title: e.package, sub: e.detail, tags: tags, amount: e.cost ? money.format(e.cost) : "" };
	}

	/* Revise's "new options": a package, the options of it ticked, and a button that saves
	   each as a design estimate (portal_proposal.add_option), one after another - the green
	   bar runs once for each - and adds it to the estimates above; the first is chosen.
	   onCreated(entry, first): `first` is the first made by this press of the button. */
	function newOptionPart(packages, onCreated) {
		var box = document.createElement("div");
		box.className = "a3s-revise-new";
		box.innerHTML =
			'<p class="a3s-revise-new__title">Add new options from a package</p>' +
			'<div class="a3s-field"><label for="mf-new-package">Package</label>' +
			'<select id="mf-new-package" data-new-package><option value="">Choose a package…</option>' +
			packages.map(function (p, i) {
				return '<option value="' + i + '">' + esc(p.label) + (p.capacity ? " · " + esc(p.capacity) : "") + "</option>";
			}).join("") +
			"</select></div>" +
			'<fieldset class="a3s-choices-set" data-new-options hidden><legend>Options of this package · tick each to add</legend>' +
			'<div class="a3s-choices" data-new-list></div></fieldset>' +
			'<div class="a3s-revise-new__actions">' +
			'<button type="button" class="a3s-btn a3s-btn--secondary" data-new-create disabled>' +
			'<svg class="a3s-ic" aria-hidden="true"><use href="#ic-calc"></use></svg><span data-new-label>Create design estimate</span></button>' +
			"</div>" +
			'<div class="a3s-revise-new__run" data-new-run hidden>' +
			'<div class="a3s-progress a3s-progress--green" data-new-progress role="progressbar" aria-label="Creating the design estimates"' +
			' aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"><span class="a3s-progress__fill"></span></div>' +
			'<span class="a3s-revise-new__count" data-new-count></span></div>' +
			'<p class="a3s-form__status" data-new-status role="status" aria-live="polite"></p>' +
			'<p class="a3s-field__hint">The packages for this design’s connection, system and subsidy. Each option ticked is saved as a design estimate of its own, an option of this design, and added above, the first one chosen. The new version has them all as its options.</p>';

		var select = box.querySelector("[data-new-package]");
		var optionsSet = box.querySelector("[data-new-options]");
		var list = box.querySelector("[data-new-list]");
		var create = box.querySelector("[data-new-create]");
		var label = box.querySelector("[data-new-label]");
		var run = box.querySelector("[data-new-run]");
		var progress = box.querySelector("[data-new-progress]");
		var fill = progress.querySelector(".a3s-progress__fill");
		var count = box.querySelector("[data-new-count]");
		var note = box.querySelector("[data-new-status]");
		var timer = null;

		function say(text, kind) {
			note.textContent = text || "";
			note.classList.toggle("is-error", kind === "error");
			note.classList.toggle("is-success", kind === "success");
		}
		/* The options ticked, in the package's order. */
		function chosen() {
			var pkg = packages[select.value];
			if (!pkg) return [];
			return Array.prototype.map.call(list.querySelectorAll("input:checked"), function (input) {
				return { pkg: pkg, option: pkg.options[Number(input.value)], input: input };
			});
		}
		function sync() {
			var n = chosen().length;
			create.disabled = !n;
			label.textContent = n > 1 ? "Create " + n + " design estimates" : "Create design estimate";
		}
		function paint() {
			var pkg = packages[select.value];
			optionsSet.hidden = !pkg;
			var options = pkg ? pkg.options : [];
			// One design estimate for each option: one that has it already is chosen above, not
			// made again. The package's default option ticked to begin with, else its first free.
			var free = options.filter(function (o) { return !o.exists; });
			var preset = options.indexOf(free.filter(function (o) { return o["default"]; })[0] || free[0]);
			list.innerHTML = options.map(function (o, i) {
				return radio("new_option", {
					value: i, title: o.inverter,
					sub: o.exists ? o.panel + " · already " + o.exists + ", choose it above" : o.panel,
					tags: (o["default"] ? [{ tone: "amber", text: "Default" }] : [])
						.concat(o.exists ? [{ tone: "muted", text: "Already made" }] : []),
					amount: o.cost ? money.format(o.cost) : "",
					taken: !!o.exists
				}, i === preset, "checkbox");
			}).join("");
			sync();
			say(pkg && !free.length ? "Every option of " + pkg.label + " has its design estimate already: choose it above." : "");
		}
		/* No real progress to report: the bar starts empty, moves on its own towards 90% and
		   fills when the server answers - once for each estimate. */
		function bar(on, done) {
			clearInterval(timer);
			run.hidden = !on && !done;
			if (on) {
				var width = 6;
				fill.classList.add("is-reset");
				fill.style.width = width + "%";
				void fill.offsetWidth;  // starts again from empty, without sliding back
				fill.classList.remove("is-reset");
				progress.setAttribute("aria-valuenow", width);
				timer = setInterval(function () {
					width += (90 - width) * 0.07;
					fill.style.width = width.toFixed(1) + "%";
					progress.setAttribute("aria-valuenow", Math.round(width));
				}, 200);
				return;
			}
			fill.style.width = done ? "100%" : "0%";
			progress.setAttribute("aria-valuenow", done ? 100 : 0);
		}
		function working(on) {
			var form = box.closest("form");
			if (form) Array.prototype.forEach.call(form.querySelectorAll("button, select, input, textarea"), function (el) {
				if (el.hasAttribute("data-close")) return;
				el.disabled = on || el.hasAttribute("data-taken");
			});
			if (!on) sync();
			// Re-enabled wholesale: the dialog's own rules (Open version) are applied again.
			if (form && !on) form.dispatchEvent(new Event("change"));
		}
		function addOption(pick) {
			return fetch("/api/method/a3_sola.api.portal_proposal.add_option", {
				method: "POST",
				credentials: "same-origin",
				headers: { "Content-Type": "application/json", "Accept": "application/json", "X-Frappe-CSRF-Token": csrf },
				body: JSON.stringify({
					solar_proposal: name, solar_package: pick.pkg.value,
					pricing_option: pick.option.pricing_option || null, inverter_make: pick.option.inverter_make || null
				})
			}).then(function (response) {
				return response.json().catch(function () { return {}; })
					.then(function (data) { return { ok: response.ok, code: response.status, data: data }; });
			});
		}

		select.addEventListener("change", paint);
		list.addEventListener("change", sync);
		create.addEventListener("click", function () {
			var picks = chosen();
			if (!picks.length) return;
			var made = [];
			function names() { return made.map(function (e) { return e.value; }).join(", "); }
			function fail(text) {
				working(false);
				bar(false);
				count.textContent = "";
				say((made.length ? "Created " + names() + ". " : "") + text, "error");
			}
			function next(i) {
				if (i === picks.length) {
					working(false);
					setTimeout(function () { run.hidden = true; }, 900);
					select.value = "";
					paint();
					say(made.length > 1
						? "Created " + names() + ". The first is chosen above; the new version has them all as its options."
						: "Created " + names() + " and chosen above. Open the version to quote it.", "success");
					return;
				}
				var pick = picks[i];
				count.textContent = picks.length > 1 ? (i + 1) + " of " + picks.length : "";
				bar(true);
				say("Creating the design estimate for " + pick.pkg.label + " · " + pick.option.inverter + "…");
				addOption(pick).then(function (result) {
					var entry = result.ok && result.data && result.data.message;
					if (!entry) {
						fail(result.code === 403 ? "You do not have permission to create a design estimate."
							: serverMessage(result.data) || "The design estimate was not created. Try again.");
						return;
					}
					bar(false, true);
					pick.input.checked = false;  // made: not made again if the rest are tried again
					pick.option.exists = entry.value;  // and taken, if the package is chosen again
					made.push(entry);
					onCreated(entry, made.length === 1);
					// The full bar is seen before the next one starts.
					setTimeout(function () { next(i + 1); }, 700);
				}).catch(function () {
					fail("Could not reach the server. Check your connection and try again.");
				});
			}
			working(true);
			next(0);
		});
		return box;
	}

	var ACTIONS = {
		generate: function () {
			post("generate_proposal", {}, "Rendering the proposal…");
		},
		dispatch: function () {
			ask("Record dispatch", [
				{ name: "sent_via", label: "Sent via", type: "select", options: ["WhatsApp", "Email", "Printed", "Hand Delivered"] }
			], "Record", function (v) { post("record_dispatch", v, "Recording dispatch…"); });
		},
		response: function () {
			ask("Response from client", [
				{ name: "outcome", label: "Outcome", type: "select", options: ["Accepted", "Revision Requested", "Rejected", "Lost"] },
				{ name: "client_comments", label: "Comments from client", type: "textarea" },
				{ name: "lost_reason", label: "Lost reason (if rejected or lost)", type: "textarea" }
			], "Record", function (v) { post("record_response", v, "Recording the response…"); });
		},
		revise: function () {
			/* Which design estimate the next version quotes, one of a list - none chosen to begin
			   with, and the version is not opened until one is; under it, new ones made from a
			   package's options, which join the list, the first chosen. */
			var estimates = choices.estimates || [];
			var created = [];  // the estimates made here: the new version's options as well
			var lastNew = null;
			var at = 0;
			var dialog;
			var fields = [{
				name: "solar_design_estimate", label: "Design estimate this version quotes", type: "radios",
				options: estimates.map(function (e) { return estimateRadio(e); }),
				empty: "This customer has no design estimate yet: add one from a package below.",
				hint: "Choose one, or add new options from a package below. A changed design saved as a new " +
					"estimate keeps the earlier versions' designs as they were sent."
			}];
			if ((choices.packages || []).length) {
				fields.push({
					render: function () {
						return newOptionPart(choices.packages, function (entry, first) {
							created.push(entry.value);
							// Reopened before the page reloads, it is still there, where it is now.
							if (first) at = 0;
							estimates.splice(at++, 0, entry);
							// Those made by one press of Create at the top, in the order made; the first chosen.
							var group = dialog.form.querySelector('[data-radios="solar_design_estimate"]');
							var html = radio("solar_design_estimate", estimateRadio(entry, true), first);
							if (first || !lastNew) {
								group.insertAdjacentHTML("afterbegin", html);
								lastNew = group.firstElementChild;
							} else {
								lastNew.insertAdjacentHTML("afterend", html);
								lastNew = lastNew.nextElementSibling;
							}
							if (first) {
								lastNew.querySelector("input").checked = true;
								dialog.form.dispatchEvent(new Event("change"));
							}
							var empty = dialog.form.querySelector("[data-radios-empty]");
							if (empty) empty.hidden = true;
							lastNew.scrollIntoView({ block: "nearest" });
						});
					}
				});
			}
			fields.push({ name: "notes", label: "Why this revision", type: "textarea" });
			var next = choices.next_version ? "Open version " + choices.next_version : "Open version";
			dialog = ask("Revise proposal", fields, next, function (v) {
				if (!v.solar_design_estimate) return;
				if (created.length) v.options = created;
				post("add_version", v, "Opening " + next.replace("Open v", "v") + "…");
			}, { wide: true });
			// Open version only with a design estimate chosen for it.
			var open = dialog.form.querySelector('[type="submit"]');
			function needsChoice() {
				var none = !dialog.form.querySelector('[name="solar_design_estimate"]:checked');
				open.disabled = none;
				open.title = none ? "Choose the design estimate this version quotes first." : "";
			}
			dialog.form.addEventListener("change", needsChoice);
			needsChoice();
		},
		quotation: function () {
			if (!(choices.versions || []).length) {
				post("create_quotation", {}, "Building the quotation…");
				return;
			}
			/* The quotation is the newest version's that has none (versions come newest first);
			   the client may take any of the proposal's options, of that version or an earlier
			   one, listed as Revise lists estimates. Its own estimate is chosen to begin with. */
			var version = choices.versions.filter(function (v) { return !v.quotation; })[0];
			if (!version) {
				setStatus("Every version has its quotation already.", "error");
				return;
			}
			var estimates = choices.quote_estimates || [];
			ask("Create quotation", [{
				name: "solar_design_estimate", label: "Which version did the client accept?", type: "radios",
				options: estimates.map(function (e) { return estimateRadio(e); }),
				value: version.estimate || (estimates[0] || {}).value,
				empty: "This proposal has no design estimate to quote.",
				hint: "The quotation is version " + version.version_no + "'s, which is recorded as Accepted, " +
					"and is priced from the design estimate chosen."
			}], "Create quotation", function (v) {
				if (!v.solar_design_estimate) {
					setStatus("Choose the design estimate the client accepted.", "error");
					return;
				}
				post("create_quotation", { version_no: version.version_no, solar_design_estimate: v.solar_design_estimate },
					"Building the quotation…");
			}, { wide: true });
		}
	};

	panels.forEach(function (panel) {
		panel.addEventListener("click", function (event) {
			var button = event.target.closest("[data-act]");
			if (!button) return;
			var action = ACTIONS[button.dataset.act];
			if (!action) return;
			// Say how it went where it was asked.
			status = panel.querySelector("[data-proposal-status]") || status;
			action();
		});
	});
})();
