/* Copyright (c) 2026, Acube Innovations and contributors
 * For license information, please see license.txt
 *
 * The portal's record edit form - the Lead page and every collection edit page. The
 * form names its own endpoint (and collection slug) in data attributes. The sections are long cards down the left; the step bar above
 * them tracks which one is in view and scrolls to a section when its step is clicked.
 * Every control is in the one form, so a save posts all of them. Gathers every named control, posts them
 * with the lead's name to update_lead, and does no validation of its own beyond a
 * courtesy check - the server validates against the doctype and is the only thing that
 * decides what is written.
 */
(function () {
	"use strict";

	var form = document.getElementById("a3s-lead-edit-form") || document.getElementById("a3s-record-edit-form");
	if (!form) return;

	var name = form.dataset.name;
	var slug = form.dataset.slug || "";
	var endpoint = form.dataset.endpoint || "a3_sola.api.leads.update_lead";
	var viewRoute = form.dataset.view || "/a3solaportal/leads";
	var submits = Array.prototype.slice.call(form.querySelectorAll("[data-submit]"));
	var statuses = Array.prototype.slice.call(form.querySelectorAll("[data-status]"));
	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : "";
	var submitLabel = submits.length ? submits[0].textContent : "Save changes";
	var submitHtml = submits.map(function (btn) { return btn.innerHTML; });

	/* ---------------------------------------------------------------- steps */
	var steps = Array.prototype.slice.call(form.querySelectorAll(".a3s-wizard__step"));
	var panels = Array.prototype.slice.call(form.querySelectorAll(".a3s-wizard__panel"));
	var nav = form.querySelector(".a3s-edit__nav");
	var fill = document.getElementById("a3s-wizard-fill");
	var current = -1;
	var scrollingTo = null;

	/* Controls that count: named, and not hidden by a show-when rule. */
	function controls(root) {
		return Array.prototype.filter.call(root.querySelectorAll("input, select, textarea"), function (el) {
			var rule = el.closest("[data-show-when]");
			return el.name && !(rule && rule.hidden);
		});
	}

	/* ------------------------------------------------- collapsible sections */
	/* One section open at a time: opening one closes the rest. */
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
	var expandAll = form.querySelector("[data-expand-all]");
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

	/* ---------------------------------------------------- show-when rules */
	/* A field that only applies to one answer shows with it, as the desk's depends_on does:
	   "field" shows while that field is ticked or filled, "field=value" while it holds it,
	   "field=a|b" while it holds either. */
	var conditional = Array.prototype.slice.call(form.querySelectorAll("[data-show-when]"));
	function applyRules() {
		conditional.forEach(function (wrap) {
			var parts = wrap.dataset.showWhen.split("=");
			var source = form.elements[parts[0]];
			if (!source) return;
			var on;
			if (parts.length > 1) on = parts.slice(1).join("=").split("|").indexOf(source.value) !== -1;
			else on = source.type === "checkbox" ? source.checked : String(source.value || "").trim() !== "";
			wrap.hidden = !on;
			if (on) prefill(wrap);
		});
		Array.prototype.forEach.call(form.querySelectorAll(".a3s-edit__group"), function (group) {
			var fields = group.querySelectorAll(".a3s-field");
			group.hidden = fields.length > 0 && Array.prototype.every.call(fields, function (f) { return f.hidden; });
		});
	}
	/* A blank field the server offered a value for (data-prefill, from a linked record) takes
	   it the first time it shows, so a hidden field is never saved with a value nobody saw.
	   Once only: a box the person cleared stays clear. */
	function prefill(root) {
		Array.prototype.forEach.call(root.querySelectorAll("[data-prefill]:not([data-prefilled])"), function (el) {
			el.setAttribute("data-prefilled", "1");
			/* Blank - or still at the value that means "not yet" (a loan Not Applied: data-prefill-over). */
			var v = String(el.value || "").trim();
			var over = el.dataset.prefillOver;
			if (v !== "" && !(el.type === "number" && Number(v) === 0) && v !== over && over !== "*") return;
			if (v === el.dataset.prefill) return;
			el.value = el.dataset.prefill;
			/* A list shown as a searchable box (portal_combo_fields) shows the value it now holds. */
			if (el.tagName === "SELECT") el.dispatchEvent(new Event("change", { bubbles: true }));
			var hint = el.parentNode.querySelector("[data-prefill-hint]");
			if (hint) hint.hidden = false;
		});
	}
	Array.prototype.forEach.call(form.querySelectorAll(".a3s-field:not([data-show-when])"), prefill);

	/* A field that follows another (data-follows) takes its new value while it still matches
	   the old one, or is empty: the account holder is the consumer until it is typed over. */
	Array.prototype.forEach.call(form.querySelectorAll("[data-follows]"), function (el) {
		var source = form.elements[el.dataset.follows];
		if (!source) return;
		var was = source.value;
		source.addEventListener("input", function () {
			if (String(el.value || "").trim() === "" || el.value === was) el.value = source.value;
			was = source.value;
		});
	});

	/* A total (data-sum-of) adds up its parts as they are typed, while it is empty or still the
	   last sum; typed over, it is the person's own and stays (the server keeps it too). */
	Array.prototype.forEach.call(form.querySelectorAll("[data-sum-of]"), function (el) {
		var parts = el.dataset.sumOf.split(",").map(function (name) { return form.elements[name]; }).filter(Boolean);
		function sum() {
			var total = parts.reduce(function (acc, p) { return acc + (parseFloat(p.value) || 0); }, 0);
			return String(Math.round(total * 100) / 100);
		}
		var was = sum();
		parts.forEach(function (p) {
			p.addEventListener("input", function () {
				var now = String(el.value || "").trim();
				if (now === "" || parseFloat(now) === 0 || parseFloat(now) === parseFloat(was)) el.value = sum();
				was = sum();
				refreshCounts();
			});
		});
	});

	var sources = {};
	conditional.forEach(function (wrap) { sources[wrap.dataset.showWhen.split("=")[0]] = true; });
	Object.keys(sources).forEach(function (fieldname) {
		var el = form.elements[fieldname];
		if (el) el.addEventListener("change", function () { applyRules(); refreshCounts(); });
	});
	applyRules();

	function isFilled(el) {
		if (el.type === "checkbox") return el.checked;
		return String(el.value || "").trim() !== "";
	}

	/* The offset a section should stop at when scrolled to: below the fixed top bar
	   and the sticky step bar. */
	function topOffset() {
		/* The whole sticky block where the title and readers stick with the steps. */
		var held = nav && (nav.closest(".a3s-edit__sticky") || nav);
		var bar = held ? held.getBoundingClientRect().height : 0;
		var top = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--a3s-topbar-h")) || 64;
		return top + bar + 24;
	}

	function setCurrent(index) {
		if (index === current || index < 0 || index >= steps.length) return;
		current = index;
		steps.forEach(function (step, i) {
			var tab = step.querySelector("[role=tab]");
			step.classList.toggle("is-current", i === index);
			step.classList.toggle("is-done", i < index);
			tab.setAttribute("aria-selected", i === index ? "true" : "false");
			tab.setAttribute("tabindex", i === index ? "0" : "-1");
		});
		if (fill) fill.style.width = (steps.length > 1 ? (index / (steps.length - 1)) * 100 : 100) + "%";
	}

	function goTo(index, focusTab, instant) {
		var panel = panels[index];
		if (!panel) return;
		setOpen(panel, true);  // a section chosen, or with a field to fix, opens
		scrollingTo = index;
		setCurrent(index);
		var y = panel.getBoundingClientRect().top + window.pageYOffset - topOffset();
		window.scrollTo({ top: Math.max(y, 0), behavior: instant ? "auto" : "smooth" });
		try { history.replaceState(null, "", "#" + steps[index].dataset.key); } catch (e) { /* no-op */ }
		if (focusTab) steps[index].querySelector("[role=tab]").focus();
		/* Let the smooth scroll land before the scroll-spy takes over again. */
		clearTimeout(goTo.timer);
		goTo.timer = setTimeout(function () { scrollingTo = null; }, 700);
	}

	/* Scroll-spy: the current section is the last one whose top has passed the bar. */
	function spy() {
		if (scrollingTo !== null) return;
		var line = topOffset() + 8;
		var index = 0;
		panels.forEach(function (panel, i) {
			if (panel.getBoundingClientRect().top <= line) index = i;
		});
		/* At the very bottom the last section counts, even if it is short. */
		/* Only once scrolled: with the sections closed the page can open already at its bottom. */
		if (window.pageYOffset > 0 && window.innerHeight + window.pageYOffset >= document.documentElement.scrollHeight - 2) index = panels.length - 1;
		setCurrent(index);
	}

	var ticking = false;
	window.addEventListener("scroll", function () {
		if (ticking) return;
		ticking = true;
		requestAnimationFrame(function () { spy(); ticking = false; });
	}, { passive: true });

	steps.forEach(function (step, i) {
		var tab = step.querySelector("[role=tab]");
		tab.addEventListener("click", function () { goTo(i, false); });
		tab.addEventListener("keydown", function (event) {
			var to = null;
			if (event.key === "ArrowRight" || event.key === "ArrowDown") to = Math.min(i + 1, steps.length - 1);
			if (event.key === "ArrowLeft" || event.key === "ArrowUp") to = Math.max(i - 1, 0);
			if (event.key === "Home") to = 0;
			if (event.key === "End") to = steps.length - 1;
			if (to === null) return;
			event.preventDefault();
			goTo(to, true);
		});
	});

	/* "3 of 8 filled" under each step, and a done tick once a step is fully filled. */
	function refreshCounts() {
		panels.forEach(function (panel, i) {
			var all = controls(panel);
			var done = all.filter(isFilled).length;
			var step = steps[i];
			var count = step.querySelector("[data-count]");
			if (count) count.textContent = done + " of " + all.length + " filled";
			var inHeading = panel.querySelector("[data-panel-count]");
			if (inHeading) inHeading.textContent = done + " of " + all.length + " filled";
			step.classList.toggle("is-complete", all.length > 0 && done === all.length);
		});
	}
	form.addEventListener("input", refreshCounts);
	form.addEventListener("change", refreshCounts);
	refreshCounts();

	var wanted = (location.hash || "").replace("#", "");
	var start = steps.findIndex(function (s) { return s.dataset.key === wanted; });
	/* A hashed section on load is a plain jump; smooth scrolling is for clicks. The web
	   font lands after first paint and moves everything, so jump again once it has. */
	if (start > 0) goTo(start, false, true); else spy();
	if (start > 0 && document.fonts && document.fonts.ready) {
		document.fonts.ready.then(function () { goTo(start, false, true); });
	}

	/* ----------------------------------------------------------------- save */
	function setStatus(text, kind) {
		statuses.forEach(function (status) {
			status.textContent = text || "";
			status.classList.toggle("is-error", kind === "error");
			status.classList.toggle("is-success", kind === "success");
		});
	}

	function markInvalid(id, invalid) {
		var field = document.getElementById("f-" + id);
		if (field) field.classList.toggle("a3s-field--error", invalid);
	}

	function busy(on, label) {
		submits.forEach(function (btn, i) {
			btn.disabled = on;
			if (on) btn.textContent = label || "Saving…";
			else btn.innerHTML = submitHtml[i];
		});
	}

	/* Complete task asks every required field (marked *) that the form shows to be filled. */
	function emptyRequired() {
		var empty = [];
		Array.prototype.forEach.call(form.querySelectorAll(".a3s-field"), function (field) {
			if (!field.querySelector(".a3s-req") || !field.offsetParent) return;
			var input = field.querySelector("input:not([type=hidden]):not([type=search]), select, textarea");
			if (!input || input.disabled) return;
			var filled = input.type === "checkbox" ? input.checked : String(input.value || "").trim() !== "";
			field.classList.toggle("a3s-field--error", !filled);
			if (!filled) empty.push({ label: (field.querySelector("label") || {}).textContent || "", input: input });
		});
		return empty;
	}

	/* The task completed from here, once its document is saved (tasks.complete_from_page). */
	function completeTask(saved) {
		return fetch("/api/method/a3_sola.api.tasks.complete_from_page", {
			method: "POST", credentials: "same-origin",
			headers: { "Content-Type": "application/json", "Accept": "application/json", "X-Frappe-CSRF-Token": csrf },
			body: JSON.stringify({ slug: slug, name: saved.name })
		}).then(function (response) {
			return response.json().catch(function () { return {}; }).then(function (data) {
				if (!response.ok) throw new Error("Saved, but the task could not be completed: " +
					(serverMessage(data) || "try again on the task's page."));
				var done = data.message || {};
				return { route: done.route || saved.route || viewRoute, missing: done.missing || [] };
			});
		});
	}

	function value(fieldname) {
		var el = form.elements[fieldname];
		return el && typeof el.value === "string" ? el.value.trim() : "";
	}

	function stepFor(fieldname) {
		var el = form.elements[fieldname];
		var panel = el && el.closest ? el.closest(".a3s-wizard__panel") : null;
		return panel ? Number(panel.dataset.step) : 0;
	}

	function collect() {
		var out = { name: name };
		if (slug) out.slug = slug;
		Array.prototype.forEach.call(form.elements, function (el) {
			if (!el.name) return;
			if (el.type === "checkbox") out[el.name] = el.checked ? "1" : "0";
			else out[el.name] = el.value;
		});
		return out;
	}

	/* Pull the human-readable text out of Frappe's _server_messages envelope. */
	// Errors the server raises without a message of its own, in words a person can act on.
	var ERROR_REASONS = {
		QueryDeadlockError: "The system was busy with another change to this project and could not save. Wait a moment and press Save again - nothing was lost.",
		QueryTimeoutError: "The system was busy with another change to this project and could not save. Wait a moment and press Save again - nothing was lost.",
		TimestampMismatchError: "Someone else changed this record while you were editing. Reload the page to see their change, then save again.",
		LinkValidationError: "One of the chosen records no longer exists. Choose it again and save.",
		MandatoryError: "A required field is empty. Fill it and save again.",
		PermissionError: "You do not have permission to save this record.",
		CSRFTokenError: "Your session expired. Reload the page and save again."
	};

	function serverMessage(data) {
		try {
			var msgs = JSON.parse((data && data._server_messages) || "[]");
			var first = msgs.length ? JSON.parse(msgs[0]) : null;
			if (first && first.message) return String(first.message).replace(/<[^>]*>/g, "");
		} catch (e) { /* fall through to the error's type */ }
		if (!data) return "";
		if (ERROR_REASONS[data.exc_type]) return ERROR_REASONS[data.exc_type];
		// Any other error: its own last line, without the Python class name in front.
		var reason = String(data.exception || "").split("\n").pop().replace(/^[\w.]+(Error|Exception):\s*/, "").trim();
		return reason ? "Could not save: " + reason.replace(/<[^>]*>/g, "") : "";
	}

	var asked = false;
	form.addEventListener("submit", function (event) {
		event.preventDefault();
		var completing = !!(event.submitter && event.submitter.hasAttribute("data-complete"));
		if (completing) {
			var empty = emptyRequired();
			if (empty.length) {
				goTo(stepFor(empty[0].input.name), false);
				empty[0].input.focus({ preventScroll: false });
				setStatus("Fill the required fields to complete the task: " + empty.map(function (e) {
					return e.label.replace("*", "").trim(); }).join(", ") + ".", "error");
				return;
			}
			/* What is still empty - on this form, and in the details the task's documents print -
			   is asked for once, in a dialog (portal_task_fields.js); then the form is sent again. */
			if (!asked) {
				var submitter = event.submitter, el = form.elements;
				window.a3sTaskFields(name ? { slug: slug, name: name }
					: { installation: el.source_dt && el.source_dt.value === "Solar Installation" ? el.source.value : "",
						task_code: el.source_task ? el.source_task.value : "" }, form).then(function (go) {
					if (go) { asked = true; form.requestSubmit(submitter); }
				});
				return;
			}
			asked = false;
		}
		markInvalid("lead_name", false);
		markInvalid("company_name", false);

		/* Same rule the server enforces, checked here only to spare a round trip. */
		if (form.elements.lead_name && form.elements.company_name && !value("lead_name") && !value("company_name")) {
			goTo(stepFor("lead_name"), false);
			markInvalid("lead_name", true);
			markInvalid("company_name", true);
			setStatus("Enter a lead name or a company name.", "error");
			form.elements.lead_name.focus({ preventScroll: true });
			return;
		}

		busy(true, completing ? "Completing…" : "Saving…");
		setStatus(completing ? "Saving and completing the task…" : "Saving…");

		/* A new task with files held on its Attachments card: they can only go up once it
		   exists, and a task is completed only with its evidence - so one asked to be created
		   Completed is created In Progress, given its files, then completed. */
		var body = collect();
		var heldFiles = !form.dataset.name && window.a3sAttachHeld && window.a3sAttachHeld.count() > 0;
		var completeAfter = heldFiles && body.status === "Completed";
		if (completeAfter) body.status = "In Progress";

		function complete(saved) {
			if (!completeAfter) return Promise.resolve();
			return fetch("/api/method/a3_sola.api.portal_crud.update_record", {
				method: "POST",
				credentials: "same-origin",
				headers: { "Content-Type": "application/json", "Accept": "application/json", "X-Frappe-CSRF-Token": csrf },
				body: JSON.stringify({ slug: slug, name: saved.name, status: "Completed" })
			}).then(function (response) {
				return response.json().catch(function () { return {}; }).then(function (data) {
					if (!response.ok) throw new Error("Saved as In Progress, but it could not be completed: " +
						(serverMessage(data) || "try again on the task's page."));
				});
			});
		}

		fetch("/api/method/" + endpoint, {
			method: "POST",
			credentials: "same-origin",
			headers: {
				"Content-Type": "application/json",
				"Accept": "application/json",
				"X-Frappe-CSRF-Token": csrf
			},
			body: JSON.stringify(body)
		}).then(function (response) {
			return response.json().catch(function () { return {}; })
				.then(function (data) { return { ok: response.ok, code: response.status, data: data }; });
		}).then(function (result) {
			if (result.ok && result.data && result.data.message) {
				var saved = result.data.message;
				/* A new task's files, held on its Attachments card, go up to it now. */
				var held = heldFiles && saved.name;
				setStatus(held ? "Saved. Uploading the attachments…" : "Saved. Taking you back…", "success");
				(held ? window.a3sAttachHeld(saved.name).then(function () { return complete(saved); }, function (error) {
					throw new Error("Saved, but the attachments did not upload: " + error.message + " Add them on the task's page.");
				}) : Promise.resolve()).then(function () {
					if (!completing) return saved.route || viewRoute;
					setStatus("Saved. Completing the task…", "success");
					return completeTask(saved);
				}).then(function (next) {
					if (!completing) return window.location.assign(next);
					if (next.missing.length) {
						setStatus("Task completed. Still to add on the project: " + next.missing.join(", ") + ".", "success");
						setTimeout(function () { window.location.assign(next.route); }, 2500);
						return;
					}
					setStatus("Task completed. Taking you back to the project…", "success");
					window.location.assign(next.route);
				}, function (error) {
					/* The task exists now: shown the problem, then taken to it to finish there. */
					setStatus(error.message, "error");
					setTimeout(function () { window.location.assign(saved.route || viewRoute); }, 4000);
				});
				return;
			}
			busy(false);
			if (result.code === 403) {
				setStatus("You do not have permission to change this record.", "error");
				return;
			}
			setStatus(serverMessage(result.data) || "Could not save. Check the fields and try again.", "error");
		}).catch(function () {
			busy(false);
			setStatus("Could not reach the server. Check your connection and try again.", "error");
		});
	});

	/* ---------------------------------------------------- sticky head */
	/* A customer's title and the step bar stay at the top as one block. Scrolled down, the
	   block tightens to the title alone and the steps. */
	(function () {
		var head = document.querySelector(".a3s-page__head[data-sticky-head]");
		if (!head || !nav) return;
		var block = document.createElement("div");
		block.className = "a3s-edit__sticky";
		head.parentNode.insertBefore(block, head);
		block.appendChild(head);
		block.appendChild(nav);
		var compact = false;
		function onScroll() {
			/* Apart enough to not flicker as the block's own height changes. */
			var y = window.pageYOffset;
			var want = compact ? y > 24 : y > 160;
			if (want !== compact) { compact = want; block.classList.toggle("is-compact", compact); }
			block.classList.toggle("is-stuck", y > 4);
		}
		window.addEventListener("scroll", onScroll, { passive: true });
		onScroll();
	})();
})();
