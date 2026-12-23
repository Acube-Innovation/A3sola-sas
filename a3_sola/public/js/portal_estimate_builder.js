/* Copyright (c) 2026, Acube Innovations and contributors
 * For license information, please see license.txt
 *
 * Step two of the design proposal: a tab per option chosen on step one, then Compare, then
 * Proposal. In a tab - left: the System & Options tables; middle: the chosen table's rows,
 * a row added or changed in a popup; right: what each table costs, the tax and the total,
 * and the saved option's print.
 *
 * A change is worked out on the server at once - counts, expense rows and prices are its to
 * work out - and held, with the tab's other changes, until the tab's Save. The recommended
 * option saves this estimate; any other option is saved as an estimate of its own for the
 * same lead. Additional structure, cable and discount rows are records of their own and are
 * kept as they are made, on a saved option only.
 *
 * The Proposal tab is step three: the proposal's first page over the saved options, saved to
 * api/portal_proposal.save_from_estimate, which makes the proposal (or saves it again, as a
 * new version once issued) and opens its page.
 */
(function () {
	"use strict";

	var dataEl = document.getElementById("a3s-de-data");
	if (!dataEl) return;

	var page = JSON.parse(dataEl.textContent);  // {tabs, option, root, details_route, state, proposal, open_tab}
	var COMPARE = "__compare__";
	var PROPOSAL = "__proposal__";
	var LINKED = { additional_structure: true, additional_cable: true, special_discount: true };
	var option = page.option;      // the tab on show: an option row's name, COMPARE or PROPOSAL
	var state = page.state;        // that tab as last worked out
	var proposal = page.proposal;  // the Proposal tab, as last worked out (portal_proposal.proposal_state)
	var cache = {};                // option -> state, so a tab comes back as it was left
	var pending = {};              // option -> its unsaved changes, in order
	var comparison = null;         // the last Compare, or null when it is out of date
	cache[option] = state;
	var active = (state.sections[0] || {}).key;
	var editing = null; // the row being changed, or null when adding
	var busy = false;

	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : "";
	var money = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2 });

	var $ = function (id) { return document.getElementById(id); };
	var form = $("de-form");
	var submit = $("de-submit");
	var cancel = $("de-cancel");
	var status = $("de-status");
	var pageStatus = $("de-page-status");
	var tabStatus = $("de-tab-status");
	var modal = $("de-modal");

	function el(tag, attrs, children) {
		var node = document.createElement(tag);
		Object.keys(attrs || {}).forEach(function (key) {
			if (key === "text") node.textContent = attrs[key];
			else if (key === "class") node.className = attrs[key];
			else if (attrs[key] !== null && attrs[key] !== undefined && attrs[key] !== false) node.setAttribute(key, attrs[key]);
		});
		(children || []).forEach(function (child) { if (child) node.appendChild(child); });
		return node;
	}

	function icon(name) {
		var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
		svg.setAttribute("class", "a3s-ic");
		svg.setAttribute("aria-hidden", "true");
		var use = document.createElementNS("http://www.w3.org/2000/svg", "use");
		use.setAttribute("href", "#ic-" + name);
		svg.appendChild(use);
		return svg;
	}

	function section() {
		return state.sections.find(function (s) { return s.key === active; }) || state.sections[0];
	}

	function lineAmount(key) {
		var line = state.commercials.lines.find(function (l) { return l.key === key; });
		return line ? line.amount : 0;
	}

	function tab(key) {
		return page.tabs.find(function (t) { return t.key === key; }) || null;
	}

	function changes(key) {
		return pending[key] || [];
	}

	function setStatus(text, kind, target) {
		target = target || status;
		target.textContent = text || "";
		target.classList.toggle("is-error", kind === "error");
		target.classList.toggle("is-success", kind === "success");
	}

	function serverMessage(data) {
		try {
			var msgs = JSON.parse((data && data._server_messages) || "[]");
			var last = msgs.length ? JSON.parse(msgs[msgs.length - 1]) : null;
			if (last && last.message) return String(last.message).replace(/<br\s*\/?>/g, " ").replace(/<[^>]*>/g, "");
		} catch (e) { /* fall through */ }
		return (data && data.exception) ? String(data.exception).split(":").slice(1).join(":").trim() : "";
	}

	function call(method, args) {
		return post("a3_sola.api.portal_estimate." + method, args);
	}

	function post(path, args) {
		return fetch("/api/method/" + path, {
			method: "POST",
			credentials: "same-origin",
			headers: { "Content-Type": "application/json", "Accept": "application/json", "X-Frappe-CSRF-Token": csrf },
			body: JSON.stringify(args)
		}).then(function (r) {
			return r.json().catch(function () { return {}; }).then(function (data) {
				if (!r.ok || !data.message) throw new Error(serverMessage(data) || "Could not work that out. Try again.");
				return data.message;
			});
		});
	}

	/* ------------------------------------------------------------ tabs */
	function tabStatusText(t) {
		if (!t.estimate) return "Not saved";
		if (t.estimate === page.root) return "This estimate";
		return "Saved as " + t.estimate;
	}

	function paintTabs() {
		var bar = $("de-tabs"), back = $("de-details-link");
		bar.innerHTML = "";
		page.tabs.forEach(function (t) {
			var dirty = changes(t.key).length > 0;
			var button = el("button", {
				type: "button", role: "tab", class: "a3s-de-tab" + (t.estimate ? "" : " is-unsaved"),
				"aria-selected": t.key === option ? "true" : "false", disabled: busy ? "disabled" : null
			}, [
				el("span", { class: "a3s-de-tab__top" }, [
					el("strong", { text: "Option " + t.number }),
					t.recommended ? el("span", { class: "a3s-de-tab__chip", text: "Recommended" }) : null,
					dirty ? el("span", { class: "a3s-de-tab__dot", title: "Unsaved changes", "aria-label": "Unsaved changes" }) : null
				]),
				el("span", { class: "a3s-de-tab__package", text: t.package + (t.capacity ? " · " + t.capacity : "") }),
				t.parts.length ? el("span", { class: "a3s-de-tab__parts", text: t.parts.join(" · ") }) : null,
				el("span", { class: "a3s-de-tab__state", text: tabStatusText(t) + (dirty ? " · unsaved changes" : "") })
			]);
			button.addEventListener("click", function () { selectTab(t.key); });
			var holder = el("div", { class: "a3s-de-tabwrap" }, [button]);
			/* The cross takes the option off the estimate, after asking. */
			if (page.can_remove && t.key) {
				var cross = el("button", { type: "button", class: "a3s-de-tab__x", title: "Remove Option " + t.number,
					"aria-label": "Remove Option " + t.number, disabled: busy ? "disabled" : null, text: "\u00d7" });
				cross.addEventListener("click", function (event) { event.stopPropagation(); removeOption(t); });
				holder.appendChild(cross);
			}
			bar.appendChild(holder);
		});
		if (page.tabs.length > 1) {
			var compare = el("button", {
				type: "button", role: "tab", class: "a3s-de-tab a3s-de-tab--compare",
				"aria-selected": option === COMPARE ? "true" : "false", disabled: busy ? "disabled" : null
			}, [icon("stack"), el("strong", { text: "Compare" }), el("span", { class: "a3s-de-tab__state", text: page.tabs.length + " options side by side" })]);
			compare.addEventListener("click", function () { selectTab(COMPARE); });
			bar.appendChild(compare);
		}
		/* Step three: the proposal of the saved options - made here, or saved again. */
		var existing = proposal && proposal.existing;
		var waiting = proposalWaiting();
		var proposalTab = el("button", {
			type: "button", role: "tab", class: "a3s-de-tab a3s-de-tab--compare a3s-de-tab--proposal" + (existing ? "" : " is-unsaved"),
			"aria-selected": option === PROPOSAL ? "true" : "false", disabled: busy ? "disabled" : null
		}, [
			el("span", { class: "a3s-de-tab__top" }, [icon("doc"), el("strong", { text: "Proposal" }),
				waiting.length ? el("span", { class: "a3s-de-tab__dot", title: "Options to save first", "aria-label": "Options to save first" }) : null]),
			el("span", { class: "a3s-de-tab__state", text: existing ? existing.name + " · " + existing.status : "Not made yet" })
		]);
		proposalTab.addEventListener("click", function () { selectTab(PROPOSAL); });
		bar.appendChild(proposalTab);
		/* Save all (every option saved in turn), with the way back to the details beside it -
		   up beside the title, in place of the pair painted before. */
		Array.prototype.forEach.call(document.querySelectorAll(".a3s-de-tabs__actions"), function (old) {
			if (back && old.contains(back)) old.parentNode.insertBefore(back, old);
			old.remove();
		});
		var actions = el("div", { class: "a3s-de-tabs__actions" });
		if (page.tabs.some(function (t) { return t.docstatus !== 1; })) {
			var saveAll = el("button", { type: "button", class: "a3s-square-btn a3s-square-btn--primary a3s-square-btn--labelled a3s-de-saveall-btn",
				title: "Save all options", "aria-label": "Save all options", disabled: busy ? "disabled" : null },
				[icon("save"), el("span", { text: "Save all", "aria-hidden": "true" })]);
			saveAll.addEventListener("click", saveAllOptions);
			actions.appendChild(saveAll);
		}
		if (back) actions.appendChild(back);
		var head = document.querySelector(".a3s-de-head__actions");
		if (head) {
			head.appendChild(actions);
			head.classList.add("is-holding");
		} else {
			bar.appendChild(actions);
		}
	}

	/* ---------------------------------------------- remove an option */
	/* With `work`, the dialog stays open on OK while it runs: the button spins, nothing else
	   can be pressed, and a failure closes it and rejects with the error. */
	function confirmDialog(title, text, ok, work, working) {
		var box = $("de-confirm"), okButton = $("de-confirm-ok"), cancel = $("de-confirm-cancel");
		$("de-confirm-title").textContent = title;
		$("de-confirm-text").textContent = text;
		okButton.textContent = ok;
		okButton.disabled = cancel.disabled = false;
		okButton.classList.remove("is-busy");
		okButton.removeAttribute("aria-busy");
		box.hidden = false;
		cancel.focus();
		return new Promise(function (resolve, reject) {
			var running = false;
			function close() {
				box.hidden = true;
				okButton.onclick = cancel.onclick = box.onclick = document.onkeydown = null;
				okButton.disabled = cancel.disabled = false;
				okButton.classList.remove("is-busy");
				okButton.removeAttribute("aria-busy");
			}
			function done(answer) {
				if (running) return;
				close();
				resolve(answer);
			}
			okButton.onclick = function () {
				if (!work) return done(true);
				if (running) return;
				running = true;
				okButton.disabled = cancel.disabled = true;
				okButton.classList.add("is-busy");
				okButton.setAttribute("aria-busy", "true");
				okButton.textContent = working || ok;
				Promise.resolve().then(work).then(function () {
					// Left open: the work ends by moving the page on.
					resolve(true);
				}, function (error) {
					running = false;
					close();
					reject(error);
				});
			};
			cancel.onclick = function () { done(false); };
			box.onclick = function (event) { if (event.target === box) done(false); };
			document.onkeydown = function (event) { if (event.key === "Escape") done(false); };
		});
	}

	function removeOption(t) {
		if (busy) return;
		var notes = [];
		if (t.recommended) notes.push("It is the recommended option, so the next option becomes the recommended one and this estimate is rebuilt on it.");
		if (t.estimate && t.estimate !== page.root) notes.push("It is saved as " + t.estimate + ", which is kept as an estimate of its own.");
		if (changes(t.key).length) notes.push("Its unsaved changes are lost.");
		confirmDialog("Remove Option " + t.number + "?",
			t.package + (t.parts.length ? " (" + t.parts.join(" \u00b7 ") + ")" : "") + " is taken off this estimate's options. " + notes.join(" "),
			"Remove option",
			function () {
				begin("Removing Option " + t.number + "\u2026", tabStatus);
				pending[t.key] = [];
				return call("remove_option", { name: page.root, option: t.key })
					.then(function (result) {
						// Unsaved changes in the other tabs go with the reload; it was asked.
						pending = {};
						window.location.assign(result.route);
					});
			},
			"Removing\u2026")
			.catch(function (error) { fail(error, tabStatus); });
	}

	/* A message with only OK: closed by OK, Escape or a click outside it. */
	function notice(title, text) {
		var box = $("de-notice"), okButton = $("de-notice-ok"), back = document.activeElement;
		$("de-notice-title").textContent = title;
		$("de-notice-text").textContent = text;
		box.hidden = false;
		okButton.focus();
		function close() {
			box.hidden = true;
			okButton.onclick = box.onclick = null;
			document.removeEventListener("keydown", onKey);
			if (back && back.focus) back.focus();
		}
		function onKey(event) { if (event.key === "Escape") close(); }
		okButton.onclick = close;
		box.onclick = function (event) { if (event.target === box) close(); };
		document.addEventListener("keydown", onKey);
	}

	/* --------------------------------------------------- save all options */
	function saveAllOptions() {
		if (busy) return;
		/* An option needs saving if it has changes held, or has never been saved as an estimate;
		   a submitted one is not saved again. With none, Save all says so and does nothing. */
		var needed = page.tabs.filter(function (t) { return t.docstatus !== 1 && (!t.estimate || changes(t.key).length); });
		if (!needed.length) {
			notice("Nothing to save", "All options are already saved, and there are no changes since the last save.");
			return;
		}
		var tabs = page.tabs.slice();
		var box = $("de-saveall"), list = $("de-saveall-list"), close = $("de-saveall-close");
		var saved = 0, failed = 0;
		list.innerHTML = "";
		close.disabled = true;
		$("de-saveall-title").textContent = "Saving all options";
		setStatus("", null, $("de-saveall-status"));
		box.hidden = false;
		busy = true;
		paintTabs();

		function progress(done) {
			var pct = Math.round(done * 100 / tabs.length);
			$("de-saveall-bar").style.width = pct + "%";
			$("de-saveall-progress").setAttribute("aria-valuenow", String(pct));
			$("de-saveall-count").textContent = done + " of " + tabs.length + " options";
		}
		function label(t) { return "Option " + t.number + " \u00b7 " + t.package; }

		progress(0);
		var chain = Promise.resolve();
		tabs.forEach(function (t, i) {
			chain = chain.then(function () {
				var line = el("li", { class: "is-working" }, [el("span", { text: label(t) }), el("small", { text: "Saving\u2026" })]);
				list.appendChild(line);
				if (t.docstatus === 1) {
					line.className = "is-skipped";
					line.lastChild.textContent = "Submitted as " + t.estimate + ": not changed";
					progress(i + 1);
					return;
				}
				return call("save_tab", { name: page.root, option: t.key, ops: changes(t.key) })
					.then(function (payload) {
						pending[t.key] = [];
						cache[t.key] = payload.state;
						page.tabs = payload.tabs;
						page.details_route = payload.details_route;
						page.can_remove = payload.can_remove;
						if (payload.proposal) proposal = payload.proposal;
						saved += 1;
						line.className = "is-done";
						line.lastChild.textContent = "Saved as " + payload.state.name + (payload.state.name === page.root ? " (this estimate)" : "");
					})
					.catch(function (error) {
						failed += 1;
						line.className = "is-failed";
						line.lastChild.textContent = "Not saved: " + error.message;
					})
					.then(function () { progress(i + 1); });
			});
		});
		chain.then(function () {
			busy = false;
			comparison = null;
			$("de-saveall-title").textContent = failed ? "Saved, with problems" : "All options saved";
			setStatus(failed ? saved + " saved, " + failed + " not saved: see above." : "All " + saved + " options are saved.",
				failed ? "error" : "success", $("de-saveall-status"));
			close.disabled = false;
			close.focus();
		});
	}

	$("de-saveall-close").addEventListener("click", function () {
		$("de-saveall").hidden = true;
		// The tab on show stays, now with the estimate it was saved as.
		if (option !== COMPARE && option !== PROPOSAL && cache[option]) {
			state = cache[option];
			keepActive();
		}
		paint();
		if (option === COMPARE) loadCompare();
	});

	function selectTab(key) {
		if (busy || key === option) return;
		option = key;
		setStatus("", null, tabStatus);
		setStatus("", null, pageStatus);
		if (key === COMPARE) {
			paint();
			loadCompare();
			return;
		}
		if (key === PROPOSAL) {
			paint();
			return;
		}
		if (cache[key]) {
			state = cache[key];
			keepActive();
			paint();
			return;
		}
		work(key, changes(key), "");
	}

	function keepActive() {
		if (!state.sections.some(function (s) { return s.key === active; })) active = (state.sections[0] || {}).key;
	}

	/* ------------------------------------------------------------ header */
	function paintHeader() {
		/* The title is the estimate on show: a saved option's own ID, else this estimate's. */
		var aside = option === COMPARE || option === PROPOSAL;
		var shown = !aside && state.saved && state.name ? state.name : page.root;
		$("de-title").textContent = shown + (state.title && state.title !== shown ? " · " + state.title : "");
		$("de-details-link").href = page.details_route || "#";
		$("de-details-link").hidden = !page.details_route;
		var comparing = option === COMPARE, proposing = option === PROPOSAL;
		$("de-tabhead").hidden = aside;
		$("a3s-de-builder").hidden = aside;
		$("de-compare").hidden = !comparing;
		$("de-proposal-panel").hidden = !proposing;
		/* The steps above the title: the Proposal tab is step three. */
		Array.prototype.forEach.call(document.querySelectorAll("#de-steps [data-step]"), function (step) {
			step.classList.toggle("is-current", step.dataset.step === (proposing ? "3" : "2"));
		});
		if (aside) return;

		var t = tab(option) || { number: 1, package: "", estimate: state.name, recommended: true };
		var dirty = changes(option).length > 0;
		$("de-tab-name").textContent = "Option " + t.number + (t.recommended ? " (recommended)" : "") + " · " + tabStatusText(t);
		var summary = $("de-summary");
		summary.innerHTML = "";
		state.summary.forEach(function (item) {
			summary.appendChild(el("div", {}, [el("dt", { text: item.label }), el("dd", { text: item.value || "—" })]));
		});

		/* The PDF and WhatsApp send what is saved, so they wait for the changes to be saved. */
		$("de-discard").hidden = !dirty || busy;
		var save = $("de-save");
		var canSave = state.editable && (dirty || !state.saved);
		save.hidden = !state.editable && state.saved;
		save.disabled = busy || !canSave;
		$("de-save-label").textContent = !state.saved
			? "Save as new estimate"
			: (dirty ? "Save changes" : "Saved");
		save.title = !state.saved
			? "Saves this option as an estimate of its own for the same lead"
			: (dirty ? "Saves the changes made in this tab to " + state.name : "Nothing to save in this tab");
	}

	/* --------------------------------------------------------- left: nav */
	function paintNav() {
		var nav = $("de-nav");
		nav.innerHTML = "";
		state.sections.forEach(function (s) {
			var button = el("button", {
				type: "button", role: "tab", "aria-selected": s.key === active ? "true" : "false",
				class: "a3s-de-nav__item"
			}, [
				icon(s.icon),
				el("span", { class: "a3s-de-nav__label", text: s.label }),
				el("span", { class: "a3s-de-nav__n", text: String(s.rows.length) })
			]);
			// Choosing a table shows its rows; Add (or Edit on a row) opens the popup.
			button.addEventListener("click", function () {
				active = s.key;
				setStatus("", null, pageStatus);
				paint();
			});
			nav.appendChild(el("li", {}, [button]));
		});
		if (!state.saved) {
			nav.appendChild(el("li", { class: "a3s-de-nav__note", text: "Additional structure, cable and discount can be added once this option is saved." }));
		}
	}

	/* ------------------------------------------------- middle: rows box */
	/* Amounts stay on one line: "₹ 1,95,000.00" broken after the sign reads as two numbers. */
	var MONEY = { rate: true, amount: true, system_cost: true };

	/* Whether a tab's rows can be changed: the estimate is, and the tab is not an admin's alone
	   (portal_estimate.ADMIN_EDIT - panels, inverter, balance of system, KSEB, mounting, installation). */
	function canEdit(s) { return state.editable && !(s && s.locked); }

	function paintSaved() {
		var s = section();
		$("de-saved-title").textContent = s.label;
		$("de-saved-total").textContent = money.format(s.total != null ? s.total : lineAmount(s.key));
		$("de-add").hidden = !canEdit(s);
		$("de-add").disabled = busy;
		var body = $("de-saved");
		body.innerHTML = "";
		if (state.editable && s.locked) body.appendChild(el("p", { class: "a3s-field__hint a3s-de-locked", text: "Only an admin can change the " + s.label + "." }));
		body.appendChild(s.rows.length
			? (s.compact ? compactTable(s) : savedTable(s))
			: el("p", { class: "a3s-de-empty", text: canEdit(s) ? "Nothing here yet. Use Add to enter the first one." : "Nothing here." }));
	}

	/* A row action as an icon; its name is the tooltip and what a screen reader says. */
	function iconButton(name, label, onClick, danger) {
		var button = el("button", { type: "button", class: "a3s-icon-btn" + (danger ? " a3s-icon-btn--danger" : ""),
			title: label, "aria-label": label, disabled: busy ? "disabled" : null }, [icon(name)]);
		button.addEventListener("click", onClick);
		return button;
	}

	function rowActions(row, s) {
		var actions = el("td", { class: "a3s-de-saved__actions" });
		if (row.computed) {
			actions.appendChild(el("span", { class: "a3s-badge", title: "Worked out by the estimate on every change", text: "Auto" }));
		} else if (canEdit(s)) {
			actions.appendChild(iconButton("edit", "Edit", function () { openModal(row); }));
			actions.appendChild(iconButton("trash", "Remove", function () { removeRow(row); }, true));
		}
		return actions;
	}

	/* Panels, inverters and batteries read as the Inverter Options do: the item in bold with
	   its detail under it, then the figures. The Option tick leads the row, labelled, so it
	   is not taken for an options tick: an Option is shown, not priced. */
	function compactTable(s) {
		var head = el("tr", {}, ["Item", "Qty × Rate", "Amount", ""].map(function (t, i) {
			return el("th", { scope: "col", class: i && i < 3 ? "a3s-de-money" : null, text: t });
		}));
		var rows = s.rows.map(function (row) {
			var isOption = s.has_option && Number(row.values.is_option) === 1;
			var optionLabel = null;
			if (s.has_option) {
				var tick = el("input", {
					type: "checkbox", "aria-label": "Option - shown, not added to the commercials",
					checked: isOption ? "checked" : null,
					disabled: canEdit(s) && !row.computed && !busy ? null : "disabled"
				});
				tick.addEventListener("change", function () { setOption(s, row, tick); });
				optionLabel = el("label", { class: "a3s-de-option__name", title: "Option: shown to the customer, not added to the commercials" }, [
					tick, el("span", { class: "a3s-de-option-tag", text: "Option" })
				]);
			}
			var item = el("td", {}, [
				optionLabel,
				el("strong", { class: "a3s-de-item__title" + (s.has_option ? "" : " is-first"), text: row.title || "" }),
				row.sub ? el("small", { class: "a3s-de-sub", text: row.sub }) : null,
				isOption ? el("small", { class: "a3s-de-unpriced", text: "Not priced" }) : null
			]);
			var count = row.display[s.count_field || "nos"];
			var qty = count ? count + " × " + (row.display.rate || "—") : (row.display.rate || "");
			if (row.included) qty = count ? count + " nos" : "";
			return el("tr", { class: isOption ? "is-off" : "" }, [
				item,
				el("td", { class: "a3s-de-money", text: qty }),
				row.included && !isOption
					? el("td", { class: "a3s-de-money" }, [el("span", { class: "a3s-de-included", text: "In package" })])
					: el("td", { class: "a3s-de-money a3s-de-amount", text: isOption ? "" : (row.display.amount || "") }),
				rowActions(row, s)
			]);
		});
		return el("div", { class: "a3s-de-table a3s-de-table--compact" }, [el("table", {}, [el("thead", {}, [head]), el("tbody", {}, rows)])]);
	}

	/* One table of rows, with Edit and Remove on each row typed here. */
	function savedTable(s) {
		var head = el("tr", {}, s.columns.map(function (c) { return el("th", { scope: "col", text: c.label }); }).concat([el("th", { "aria-label": "Actions" })]));
		var rows = s.rows.map(function (row) {
			var cells = s.columns.map(function (c) {
				if (row.included && MONEY[c.fieldname]) {
					return el("td", { class: "a3s-de-money" }, c.fieldname === "amount" ? [el("span", { class: "a3s-de-included", text: "In package" })] : []);
				}
				return el("td", { class: MONEY[c.fieldname] ? "a3s-de-money" : null, text: row.display[c.fieldname] || "" });
			});
			cells.push(rowActions(row, s));
			return el("tr", {}, cells);
		});
		return el("div", { class: "a3s-de-table" }, [el("table", {}, [el("thead", {}, [head]), el("tbody", {}, rows)])]);
	}

	/* ------------------------------------------------------ middle: form */
	/* The fields narrowed to what the row's Item is mapped to (a field's `only`): {fieldname:
	   [values]} - the Item's make, and any make the row already had. Set by paintForm. */
	var only = {};

	function options(field, values) {
		var list = state.choices[field.choices] || [];
		if (only[field.fieldname]) {
			var allowed = only[field.fieldname];
			return list.filter(function (o) { return allowed.indexOf(o.value) !== -1; });
		}
		if (field.filter_by) {
			var by = values[field.filter_by];
			list = list.filter(function (o) { return !o.filter || !by || o.filter === by; });
		}
		return list;
	}

	/* What `f`'s choice narrows: an Item mapped to a make offers that make alone (and the one
	   the row has, so an edit loses nothing). An Item with none leaves the list whole. */
	function narrow(f, value, keep) {
		var chosen = (state.choices[f.choices] || []).find(function (o) { return o.value === value; });
		Object.keys(f.only || {}).forEach(function (target) {
			var mapped = chosen && chosen[f.only[target]];
			if (mapped) only[target] = [mapped].concat(keep && keep[target] && keep[target] !== mapped ? [keep[target]] : []);
			else delete only[target];
		});
	}

	function fillSelect(select, field, values) {
		var keep = values[field.fieldname] || "";
		select.innerHTML = "";
		select.appendChild(el("option", { value: "", text: "—" }));
		options(field, values).forEach(function (o) {
			select.appendChild(el("option", { value: o.value, text: o.label, selected: o.value === keep ? "selected" : null }));
		});
		if (keep && select.value !== keep) select.value = "";
	}

	function currentValues() {
		var out = {};
		Array.prototype.forEach.call(form.elements, function (input) {
			if (!input.name) return;
			out[input.name] = input.type === "checkbox" ? (input.checked ? "1" : "0") : input.value;
		});
		return out;
	}

	/* A Yes/No choice is a tick box, as on the package's row form. */
	function isCheck(f) { return f.choices === "yes_no"; }
	/* The text a row prints - its specification or description - alone on its line, in a box. */
	var TEXT_FIELDS = { specification: 1, description: 1 };

	/* The row's amount, its rate times its count, as the server works it out; blank till both are. */
	function rowAmount(s) {
		var by = s.row_total || [];
		if (by.length !== 2) return null;
		var rate = $("de-fld-" + by[0]), count = $("de-fld-" + by[1]);
		if (!rate || !count || rate.value === "" || count.value === "") return null;
		return (Number(rate.value) || 0) * (Number(count.value) || 0);
	}
	function paintAmount(s) {
		var box = form.querySelector('[data-ro="amount"]');
		if (!box) return;
		var amount = rowAmount(s);
		box.innerHTML = "";
		if (amount === null) box.appendChild(el("span", { class: "a3s-table__muted", text: "Worked out when added" }));
		else box.textContent = money.format(amount);
	}

	function fieldBox(s, f, values, alone) {
		var id = "de-fld-" + f.fieldname;
		var hint = f.hint ? el("p", { class: "a3s-field__hint", text: f.hint }) : null;
		if (isCheck(f)) {
			var tick = el("input", { type: "checkbox", id: id, name: f.fieldname });
			tick.checked = values[f.fieldname] === "1";
			var check = el("label", { class: "a3s-check", title: f.hint || null }, [tick, el("span", { text: f.label })]);
			return check;
		}
		var input;
		if (f.input === "select") {
			input = el("select", { id: id, name: f.fieldname });
			fillSelect(input, f, values);
		} else if (f.input === "textarea" || (alone && TEXT_FIELDS[f.fieldname])) {
			input = el("textarea", { id: id, name: f.fieldname, rows: "2" });
			input.value = values[f.fieldname];
		} else {
			input = el("input", { id: id, name: f.fieldname, type: f.input === "number" ? "number" : "text",
				step: f.input === "number" ? "any" : null, inputmode: f.input === "number" ? "decimal" : null });
			input.value = values[f.fieldname];
		}
		var label = el("label", { for: id, text: f.label });
		if (f.reqd) label.appendChild(el("span", { class: "a3s-req", text: " *" }));
		var wrap = el("div", { class: "a3s-field" }, [label, input, hint]);
		/* A long list - an Item first on its line above all - is a search box over its choices. */
		if (f.input === "select" && (options(f, values).length > 12 || alone)) {
			wrap.classList.add("a3s-combo", "a3s-combo--field");
			wrap.setAttribute("data-combo", "");
			if (alone) wrap.setAttribute("data-combo-open", "");
		}
		return wrap;
	}

	/* The row's amount, worked out and shown, never typed (the package's Total). */
	function amountBox(s) {
		return el("div", { class: "a3s-field" }, [
			el("span", { class: "a3s-pkg__rolabel", text: s.amount_label || "Amount" }),
			el("p", { class: "a3s-pkg__ro", "data-ro": "amount" }),
			el("p", { class: "a3s-field__hint", text: "Rate x Nos." })
		]);
	}

	function paintForm() {
		var s = section();
		var noun = s.label.toLowerCase();
		$("de-form-title").textContent = (editing ? "Edit " : "Add ") + noun + " row";
		submit.textContent = editing ? "Done" : "Add row";

		var values = {};
		s.fields.forEach(function (f) {
			var v = editing ? editing.values[f.fieldname] : f.default;
			values[f.fieldname] = v === null || v === undefined ? "" : String(v);
		});
		var byName = {};
		s.fields.forEach(function (f) { byName[f.fieldname] = f; });
		only = {};
		s.fields.forEach(function (f) { if (f.only) narrow(f, values[f.fieldname], values); });

		var holder = $("de-fields");
		holder.innerHTML = "";
		/* Line by line, as the package's row form: a line of one field is full width, of three,
		   three across. Any field not placed follows, two across. */
		var placed = {};
		var lines = el("div", { class: "a3s-pkg__lines" });
		(s.lines || []).forEach(function (line) {
			var boxes = [];
			line.forEach(function (name) {
				placed[name] = 1;
				if (byName[name]) boxes.push(fieldBox(s, byName[name], values, line.length === 1));
				else if (name === "amount" && (s.row_total || []).length === 2) boxes.push(amountBox(s));
			});
			if (boxes.length) lines.appendChild(el("div", { class: "a3s-pkg__line a3s-pkg__line--" + line.length }, boxes));
		});
		if (lines.childNodes.length) holder.appendChild(lines);
		var rest = s.fields.filter(function (f) { return !placed[f.fieldname]; });
		if (rest.length) holder.appendChild(el("div", { class: "a3s-form__grid" }, rest.map(function (f) { return fieldBox(s, f, values, false); })));
		if (window.a3sCombo) window.a3sCombo.wireAll(holder);
		paintAmount(s);

		/* A make list follows the variant, type or item chosen beside it. */
		s.fields.forEach(function (f) {
			if (!f.filter_by) return;
			var source = $("de-fld-" + f.filter_by);
			if (source) source.addEventListener("change", function () {
				var target = $("de-fld-" + f.fieldname);
				fillSelect(target, f, currentValues());
				target.dispatchEvent(new Event("a3s:sync"));
			});
		});

		/* A choice that fills others (a panel's Item: its specification, Wp and DCR type) sets
		   them as it is chosen; each stays the user's to change after. */
		s.fields.forEach(function (f) {
			if (!f.fills) return;
			var source = $("de-fld-" + f.fieldname);
			if (!source) return;
			source.addEventListener("change", function () {
				/* The lists it narrows first, so the make it fills is among them. */
				if (f.only) {
					narrow(f, source.value, null);
					Object.keys(f.only).forEach(function (target) {
						var input = $("de-fld-" + target), field = byName[target];
						if (!input || !field) return;
						fillSelect(input, field, currentValues());
						input.dispatchEvent(new Event("a3s:sync"));
					});
				}
				var chosen = (state.choices[f.choices] || []).find(function (o) { return o.value === source.value; });
				if (!chosen) return;
				Object.keys(f.fills).forEach(function (target) {
					var input = $("de-fld-" + target), value = chosen[f.fills[target]];
					if (!input || value === undefined || value === null || value === "") return;
					input.value = String(value);
					input.dispatchEvent(new Event("change"));
					input.dispatchEvent(new Event("a3s:sync"));
				});
			});
		});

		/* The amount follows the rate and the count as they are typed. */
		(s.row_total || []).forEach(function (name) {
			var input = $("de-fld-" + name);
			if (input) input.addEventListener("input", function () { paintAmount(s); });
		});
	}

	/* The fields the popup requires, still empty. */
	function missingRequired() {
		return section().fields.filter(function (f) {
			var input = $("de-fld-" + f.fieldname);
			return f.reqd && input && !String(input.value || "").trim();
		});
	}

	/* -------------------------------------------------- right: commercials */
	function paintCommercials() {
		var c = state.commercials;
		var lines = $("de-com-lines");
		lines.innerHTML = "";
		/* With a package, its price covers its own items: a line shows only when something is
		   charged on it, or when it is the table being worked on. */
		var hasPackage = c.lines.some(function (l) { return l.key === "package"; });
		c.lines.filter(function (line) {
			return !hasPackage || line.key === "package" || line.key === active || Number(line.amount);
		}).forEach(function (line) {
			var isPackage = line.key === "package";
			lines.appendChild(el("li", { class: (line.key === active ? "is-active" : "") + (isPackage ? " is-package" : "") }, [
				el("span", {}, [
					isPackage ? el("small", { class: "a3s-de-com__kicker", text: "System price" }) : null,
					document.createTextNode(line.label)
				]),
				el("strong", { text: money.format(line.amount) })
			]));
		});
		var totals = $("de-com-totals");
		totals.innerHTML = "";
		/* The total, with GST only when a rate is set. The KSEB fees are paid besides it: under
		   the total, not in it. */
		var rows = [];
		if (Number(c.gst_amount)) rows.push(["GST (" + c.gst_percent + "%)", c.gst_amount, ""]);
		/* The package includes the KSEB fees: in the total, after GST. */
		if (Number(c.kseb_included)) rows.push([(c.kseb_label || "KSEB Expenses") + " (no GST)", c.kseb_included, ""]);
		rows.push(["Total", c.total, "is-grand"]);
		if (Number(c.kseb_amount)) rows.push([c.kseb_label || "KSEB Expenses", c.kseb_amount, "is-extra"]);
		rows.forEach(function (t) {
			totals.appendChild(el("div", { class: t[2] }, [el("dt", { text: t[0] }), el("dd", { text: money.format(t[1]) })]));
		});
		if (Number(c.kseb_amount)) {
			totals.appendChild(el("p", { class: "a3s-field__hint", text: "KSEB fees are paid over and above the total." }));
		}

		paintExtra();

		/* The saved option's own print, under its figures: read in the browser, or saved. */
		/* The next step under the figures: the proposal, made on the Proposal tab, where its
		   PDF is. */
		var print = $("de-com-print");
		print.innerHTML = "";
		if (state.saved && !changes(option).length) {
			var existing = proposal && proposal.existing;
			var next = el("button", { type: "button", class: "a3s-btn a3s-btn--primary a3s-de-com__pdf" },
				[icon("doc"), el("span", { text: existing ? "Open Proposal" : "Create Proposal" })]);
			next.addEventListener("click", function () { selectTab(PROPOSAL); });
			print.appendChild(el("div", { class: "a3s-de-com__print-row" }, [next]));
			print.appendChild(el("p", { class: "a3s-edit__hint", text: existing
				? "Next step: " + existing.name + " is made. Open it to see it or make it again with every saved option."
				: "Next step: make the proposal with every saved option." }));
		} else {
			print.appendChild(el("p", { class: "a3s-edit__hint", text: state.saved ? "Save the changes to make the proposal." : "Save this option to make the proposal." }));
		}
	}

	/* -------------------------------------------------- extra amount (internal) */
	/* Only an admin or a sales manager is sent it (state.extra); it is inside the system price
	   above, so the box says so, and who set it and why. */
	var extraModal = $("de-extra");
	function paintExtra() {
		var x = state.extra, extraBox = $("de-com-extra");
		extraBox.hidden = !x;
		if (!x) return;
		extraBox.innerHTML = "";
		var amount = Number(x.amount) || 0;
		extraBox.appendChild(el("div", { class: "a3s-de-extra__head" }, [
			el("span", { class: "a3s-de-extra__kicker", text: "Internal - not shown to the customer" }),
			el("strong", { text: amount ? "Extra " + money.format(amount) : "No extra amount" })
		]));
		if (amount) {
			extraBox.appendChild(el("p", { class: "a3s-de-extra__meta", text: "In the system price above. " + x.reason +
				(x.by ? " - " + x.by + (x.on ? ", " + x.on : "") : "") }));
		}
		var can = state.saved && state.editable && !busy;
		var btn = el("button", { type: "button", class: "a3s-btn a3s-btn--secondary a3s-btn--sm", disabled: can ? null : "disabled" },
			[el("span", { text: amount ? "Change extra amount" : "Add extra amount" })]);
		btn.addEventListener("click", openExtra);
		extraBox.appendChild(btn);
		if (!state.saved) extraBox.appendChild(el("p", { class: "a3s-field__hint", text: "Save this option first." }));
	}
	function openExtra() {
		var x = state.extra || {};
		$("de-extra-amount").value = Number(x.amount) ? x.amount : "";
		$("de-extra-reason").value = x.reason || "";
		$("de-extra-all").checked = false;
		setStatus("", null, $("de-extra-status"));
		extraModal.hidden = false;
		$("de-extra-amount").focus();
	}
	function closeExtra() { extraModal.hidden = true; }
	Array.prototype.forEach.call(document.querySelectorAll("[data-extra-close]"), function (b) { b.addEventListener("click", closeExtra); });
	extraModal.addEventListener("click", function (event) { if (event.target === extraModal) closeExtra(); });
	$("de-extra-form").addEventListener("submit", function (event) {
		event.preventDefault();
		var amount = Number($("de-extra-amount").value) || 0, reason = $("de-extra-reason").value.trim();
		var out = $("de-extra-status");
		if (amount < 0) { setStatus("The extra amount cannot be below zero.", "error", out); return; }
		if (amount && !reason) { setStatus("Give the reason for the extra amount.", "error", out); return; }
		var key = option;
		setStatus("Saving…", null, out);
		call("set_extra_amount", { name: page.root, option: key, amount: amount, reason: reason,
			all_options: $("de-extra-all").checked ? 1 : 0, ops: changes(key) })
			.then(function (payload) {
				closeExtra();
				/* Every option's figures change with it: worked out again as each tab opens. */
				if ($("de-extra-all").checked) Object.keys(cache).forEach(function (k) { if (k !== key) delete cache[k]; });
				apply(payload, key, amount ? "Extra amount saved: it is in the system price. Make the proposal again to show it."
					: "Extra amount removed. Make the proposal again to show it.");
			})
			.catch(function (error) { setStatus(error.message, "error", out); });
	});

	/* ------------------------------------------------------------ proposal */
	/* The options still to be saved before the proposal can be made: those never saved as an
	   estimate, and those with changes held in their tabs. */
	function proposalWaiting() {
		var out = [];
		page.tabs.forEach(function (t) {
			if (!t.estimate) out.push("Option " + t.number + " is not saved as an estimate");
			else if (changes(t.key).length) out.push("Option " + t.number + " has unsaved changes");
		});
		return out;
	}

	function paintProposal() {
		if (option !== PROPOSAL || !proposal) return;
		var existing = proposal.existing;
		var waiting = proposalWaiting();
		$("de-proposal-sub").textContent = existing
			? (existing.issued ? "Issued proposal " + existing.name + " (" + existing.status + "). Saving opens version " + existing.next_version + "; the version already sent stays as it was."
				: "Draft proposal " + existing.name + ". Saving updates it.")
			: "No proposal yet. Saving makes one of the options below, and opens it.";
		var head = $("de-proposal-head");
		head.innerHTML = "";
		if (existing) {
			head.appendChild(el("a", { class: "a3s-btn a3s-btn--ghost", href: existing.route }, [icon("eye"), el("span", { text: "View proposal" })]));
		}
		var body = $("de-proposal-rows");
		body.innerHTML = "";
		proposal.options.forEach(function (o, i) {
			var t = tab(o.key) || {};
			var saved = t.estimate || o.estimate;
			var pkg = el("td", { class: "a3s-pp__pkg" }, [
				el("div", { class: "a3s-pp__pkgtop" }, [el("strong", { text: o.package || "No package" }), o.recommended ? el("span", { class: "a3s-pp__base", text: "Base" }) : null]),
				o.capacity ? el("div", { class: "a3s-pp__pkgsub", text: o.capacity }) : null
			]);
			var est = el("td", {});
			if (saved) {
				est.appendChild(el("a", { href: "/a3solaportal/design-estimates/" + encodeURIComponent(saved) + "/design", text: saved }));
				if (changes(o.key).length) est.appendChild(el("span", { class: "a3s-pp__draft", text: "Unsaved changes" }));
			} else {
				est.appendChild(el("span", { class: "a3s-pp__draft", text: "Not saved yet" }));
			}
			body.appendChild(el("tr", { class: o.recommended ? "is-base" : "" }, [
				el("td", { text: String(i + 1) }), pkg, el("td", { text: (o.parts || []).join(" · ") || "—" }), est
			]));
		});
		var note = $("de-proposal-unsaved");
		note.textContent = waiting.length ? waiting.join(". ") + ". Save all options, then make the proposal." : "";
		note.classList.toggle("is-error", waiting.length > 0);
		$("de-proposal-saveall").hidden = !waiting.length || !page.tabs.some(function (t) { return t.docstatus !== 1; });
		var save = $("de-proposal-save");
		save.disabled = busy || waiting.length > 0 || !proposal.can_write;
		$("de-proposal-save-label").textContent = !existing ? "Create proposal"
			: (existing.issued && existing.has_versions ? "Save as version " + existing.next_version : "Save proposal");
		save.title = waiting.length ? "Save every option first." : (proposal.can_write ? "" : "You cannot change this proposal.");
	}

	$("de-proposal-saveall").addEventListener("click", saveAllOptions);

	$("de-proposal-form").addEventListener("submit", function (event) {
		event.preventDefault();
		if (busy || proposalWaiting().length) return;
		var form = $("de-proposal-form");
		var values = {};
		Array.prototype.forEach.call(form.elements, function (input) { if (input.name) values[input.name] = input.value; });
		var required = ["customer_name", "location"];
		var missing = required.filter(function (f) { return form.elements[f] && !String(form.elements[f].value || "").trim(); });
		if (missing.length) {
			setStatus("Fill in " + missing.map(function (f) { return form.elements[f].getAttribute("aria-label") || f; }).join(", ") + ".", "error", $("de-proposal-status"));
			/* Its card may be closed: open it first. */
			if (window.a3sReveal) window.a3sReveal(form.elements[missing[0]]);
			form.elements[missing[0]].focus();
			return;
		}
		busy = true;
		paintTabs();
		$("de-proposal-save").disabled = true;
		setStatus(proposal.existing ? "Saving the proposal…" : "Making the proposal…", null, $("de-proposal-status"));
		post("a3_sola.api.portal_proposal.save_from_estimate", { name: page.root, values: values })
			.then(function (result) {
				setStatus("Saved. Opening the proposal…", "success", $("de-proposal-status"));
				pending = {};
				window.location.assign(result.route);
			})
			.catch(function (error) {
				busy = false;
				paintTabs();
				paintProposal();
				setStatus(error.message, "error", $("de-proposal-status"));
			});
	});

	/* ------------------------------------------------------------- compare */
	function paintCompare() {
		var body = $("de-compare-body");
		body.innerHTML = "";
		if (!comparison) return;
		var cols = comparison;
		/* The options that cost least, tinted down the column - none while fewer than two
		   can be priced or all cost the same (portal_estimate.lowest_keys, for the PDF). */
		var priced = cols.filter(function (c) { return !c.error; });
		var lowest = Math.min.apply(null, priced.map(function (c) { return c.total; }));
		var marked = priced.length > 1 && priced.some(function (c) { return c.total !== lowest; });
		function isLowest(c) { return marked && !c.error && c.total === lowest; }

		var head = el("tr", {}, [el("th", { scope: "col", text: "" })].concat(cols.map(function (c) {
			var open = el("button", { type: "button", class: "a3s-textlink", text: "Option " + c.number });
			open.addEventListener("click", function () { selectTab(c.key); });
			return el("th", { scope: "col", class: "a3s-de-money" + (isLowest(c) ? " is-lowest" : "") }, [
				open,
				isLowest(c) ? el("span", { class: "a3s-de-compare__tag", text: "Lowest price" }) : null,
				c.recommended ? el("small", { class: "a3s-de-sub", text: "Recommended" }) : null,
				el("small", { class: "a3s-de-sub", text: (c.estimate ? (c.estimate === page.root ? "This estimate" : c.estimate) : "Not saved") + (c.unsaved ? " · unsaved changes" : "") })
			]);
		})));

		var rows = [];
		function row(label, values, cls) {
			rows.push(el("tr", { class: cls || "" }, [el("th", { scope: "row", text: label })].concat(values.map(function (v, i) {
				return el("td", { class: "a3s-de-money" + (cols[i].error ? " is-error" : "") + (isLowest(cols[i]) ? " is-lowest" : ""), text: v });
			}))));
		}
		function pick(fn) { return cols.map(function (c) { return c.error ? "" : fn(c); }); }

		row("Package", cols.map(function (c) { return c.package; }));
		row("Proposed size", pick(function (c) { return c.size; }));
		row("Panels", pick(function (c) { return c.panel_kwp; }));
		row("Solar panel", pick(function (c) { return c.panel; }));
		row("Panel qty", pick(function (c) { return c.panel_nos || "—"; }));
		/* The inverter is what the options differ in: its rows together, marked out. */
		row("Inverters", pick(function (c) { return c.inverter_kw; }), "is-inverter");
		row("Inverter", pick(function (c) { return c.inverter; }), "is-inverter");
		row("Inverter qty", pick(function (c) { return c.inverter_nos || "—"; }), "is-inverter");
		if (cols.some(function (c) { return c.battery; })) row("Battery", pick(function (c) { return c.battery || "—"; }));
		var keys = [];
		/* Lines in the order of the option with the most of them, so a battery sits where it does there. */
		cols.slice().sort(function (a, b) { return (b.lines || []).length - (a.lines || []).length; }).forEach(function (c) {
			(c.lines || []).forEach(function (l) { if (!keys.some(function (k) { return k.key === l.key; })) keys.push({ key: l.key, label: l.label }); });
		});
		function amount(c, k) {
			var line = (c.lines || []).find(function (l) { return l.key === k.key; });
			return line ? line.amount : 0;
		}
		/* A line that is nil in every option is left out, as it is in the PDF. */
		keys.filter(function (k) {
			return cols.some(function (c) { return !c.error && amount(c, k); });
		}).forEach(function (k) {
			row(k.label, pick(function (c) { return money.format(amount(c, k)); }), "is-line");
		});
		/* GST only where some option carries it; nil everywhere, it is left out like a nil line. */
		if (cols.some(function (c) { return !c.error && c.gst_amount; })) row("GST", pick(function (c) { return money.format(c.gst_amount); }));
		if (cols.some(function (c) { return !c.error && Number(c.kseb_included); })) row("KSEB Expenses (in the total)", pick(function (c) { return money.format(c.kseb_included || 0); }));
		rows.push(el("tr", { class: "is-grand" }, [el("th", { scope: "row", text: "Total" })].concat(cols.map(function (c) {
			return el("td", { class: "a3s-de-money" + (isLowest(c) ? " is-lowest" : "") },
				c.error ? [el("small", { class: "a3s-de-compare__error", text: c.error })] : [document.createTextNode(money.format(c.total))]);
		}))));
		/* The KSEB fees, paid over and above the total. */
		if (cols.some(function (c) { return !c.error && Number(c.kseb_amount); })) {
			row("KSEB Expenses (over and above)", pick(function (c) { return money.format(c.kseb_amount || 0); }), "is-line");
		}
		body.appendChild(el("table", { class: "a3s-de-compare__table" }, [el("thead", {}, [head]), el("tbody", {}, rows)]));
	}

	function loadCompare() {
		comparison = null;
		paintCompare();
		setStatus("Working out every option…", null, $("de-compare-status"));
		busy = true;
		paintTabs();
		call("compare", { name: page.root, pending: pending })
			.then(function (result) {
				comparison = result;
				setStatus(Object.keys(pending).some(function (k) { return pending[k].length; })
					? "Unsaved changes are included. Save them in their tabs to keep them." : "", null, $("de-compare-status"));
			})
			.catch(function (error) { setStatus(error.message, "error", $("de-compare-status")); })
			.then(function () { busy = false; paintTabs(); paintCompare(); });
	}

	function paint() {
		paintTabs();
		paintHeader();
		if (option === PROPOSAL) { paintProposal(); return; }
		if (option === COMPARE) return;
		paintNav();
		paintSaved();
		paintCommercials();
	}

	/* ------------------------------------------------------------- popup */
	function openModal(row) {
		if (!canEdit(section()) || busy) return;
		editing = row || null;
		submit.disabled = false;
		setStatus("");
		paintForm();
		modal.hidden = false;
		/* Adding, the first field - the Item's search box - is ready to type in, its list open. */
		var first = !editing && form.querySelector("input, select, textarea");
		if (first) first.focus();
	}

	function closeModal() {
		modal.hidden = true;
		editing = null;
	}

	$("de-add").addEventListener("click", function () { openModal(null); });
	$("de-close").addEventListener("click", closeModal);
	cancel.addEventListener("click", closeModal);
	modal.addEventListener("click", function (event) { if (event.target === modal) closeModal(); });
	document.addEventListener("keydown", function (event) { if (event.key === "Escape" && !modal.hidden) closeModal(); });

	/* ------------------------------------------------- changes and saving */
	function apply(payload, key, message, target) {
		page.tabs = payload.tabs;
		page.details_route = payload.details_route;
		if (payload.proposal) proposal = payload.proposal;
		cache[key] = payload.state;
		comparison = null;
		if (key === option) {
			state = payload.state;
			keepActive();
		}
		closeModal();
		paint();
		/* A warning from the change (sizing with Options) is shown instead of the plain message. */
		if (payload.state.warnings && payload.state.warnings.length) setStatus(payload.state.warnings.join(" "), "error", target || pageStatus);
		else setStatus(message, "success", target || pageStatus);
	}

	function begin(text, target) {
		busy = true;
		setStatus(text, null, target || pageStatus);
		paint();
	}

	function end() {
		busy = false;
		submit.disabled = false;
		paint();
	}

	function fail(error, target) {
		end();
		setStatus(error.message, "error", modal.hidden ? (target || pageStatus) : status);
	}

	/* Work a tab out with these changes; they become its unsaved changes if it works. */
	function work(key, ops, message) {
		begin("Working it out…", key === option ? pageStatus : tabStatus);
		return call("tab_state", { name: page.root, option: key, ops: ops })
			.then(function (payload) {
				pending[key] = ops;
				busy = false;
				apply(payload, key, message);
			})
			.catch(fail);
	}

	function change(item, message) {
		var key = option;
		return work(key, changes(key).concat([item]), message);
	}

	form.addEventListener("submit", function (event) {
		event.preventDefault();
		var missing = missingRequired();
		if (missing.length) {
			setStatus("Fill in " + missing.map(function (f) { return f.label; }).join(", ") + " to save this row.", "error");
			($("de-fld-" + missing[0].fieldname + "-search") || $("de-fld-" + missing[0].fieldname)).focus();
			return;
		}
		submit.disabled = true;
		setStatus("Working it out…");
		var values = currentValues();
		var row = editing ? editing.name : null;
		if (LINKED[active]) {
			linkedChange("save_linked_row", { section: active, values: values, row: row }, "Saved.");
			return;
		}
		change({ section: active, values: values, row: row }, "Changed. Save the tab to keep it.");
	});

	/* A failed change repaints the tab as it was, so the tick goes back by itself. */
	function setOption(s, row, tick) {
		change({ section: s.key, values: { is_option: tick.checked ? 1 : 0 }, row: row.name },
			tick.checked ? "Marked as an option: not added to the commercials. Save the tab to keep it."
				/* Any number of add-ons can be taken; only one panel, inverter or battery is priced. */
				: s.key === "optional_add_ons" ? "Priced: this add-on is added to the commercials. Save the tab to keep it."
				: "Priced: this row is in the commercials, and the other rows of the table are now Options. Save the tab to keep it.");
	}

	function removeRow(row) {
		if (LINKED[active]) {
			linkedChange("remove_linked_row", { section: active, row: row.name }, "Removed.");
			return;
		}
		change({ section: active, row: row.name, action: "remove" }, "Removed. Save the tab to keep it.");
	}

	/* Additional structure, cable and discount are records of their own: kept at once. */
	function linkedChange(method, args, message) {
		var key = option;
		begin("Saving…");
		call(method, Object.assign({ name: page.root, option: key, ops: changes(key) }, args))
			.then(function (payload) { busy = false; apply(payload, key, message); })
			.catch(fail);
	}

	$("de-save").addEventListener("click", function () {
		var key = option;
		var wasSaved = state.saved;
		begin(wasSaved ? "Saving…" : "Saving as a new estimate…", tabStatus);
		call("save_tab", { name: page.root, option: key, ops: changes(key) })
			.then(function (payload) {
				pending[key] = [];
				busy = false;
				apply(payload, key, wasSaved ? "Saved." : "Saved as " + payload.state.name + ", for the same lead.", tabStatus);
			})
			.catch(function (error) { fail(error, tabStatus); });
	});

	$("de-discard").addEventListener("click", function () {
		window.a3sConfirm({ title: "Discard your changes?", text: "Discard the changes made in this tab?", ok: "Discard", danger: true })
			.then(function (yes) { if (yes) work(option, [], "Changes discarded."); });
	});

	/* Unsaved changes are only in this page: leaving it asks first. */
	window.addEventListener("beforeunload", function (event) {
		if (Object.keys(pending).some(function (k) { return pending[k].length; })) {
			event.preventDefault();
			event.returnValue = "";
		}
	});

	/* Opened on the Proposal tab (?tab=proposal), else on the option's own. */
	if (page.open_tab === "proposal") option = PROPOSAL;
	paint();
})();
