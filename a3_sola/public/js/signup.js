/* Copyright (c) 2026, Acube Innovations and contributors
 * For license information, please see license.txt
 *
 * The signup form. Client-side validation is a courtesy to the visitor; the server
 * validates everything again and is the only thing that decides.
 */
(function () {
	"use strict";

	var form = document.getElementById("a3s-signup-form");
	if (!form) return;

	var STORAGE_KEY = "a3s-signup-draft";
	var cycle = form.dataset.selectedCycle === "annual" ? "annual" : "monthly";
	var quote = null;
	var step = 1;
	var other = null;
	var quoteRun = 0;

	/* The site's whitelisted methods, called the way the desk calls them: this page does not
	   load the desk's script. The token is for a visitor who is also signed in to the desk,
	   whose session Frappe guards against cross-site posts. */
	function call(method, args) {
		return fetch("/api/method/" + method, {
			method: "POST",
			credentials: "same-origin",
			headers: {
				"Content-Type": "application/json",
				"Accept": "application/json",
				"X-Frappe-CSRF-Token": form.dataset.csrf || "",
			},
			body: JSON.stringify(args || {}),
		}).then(function (response) {
			return response.json().catch(function () { return {}; }).then(function (data) {
				if (response.ok && !data.exc_type) return data;
				throw new Error(serverMessage(data) || "Something went wrong. Please try again.");
			});
		});
	}

	/* The message Frappe sends with an error, as text. */
	function serverMessage(data) {
		try {
			var messages = JSON.parse(data._server_messages || "[]").map(function (m) {
				m = typeof m === "string" ? JSON.parse(m) : m;
				return m.message || "";
			});
			var box = document.createElement("div");
			box.innerHTML = messages.join(" ");
			return box.textContent.trim();
		} catch (e) {
			return "";
		}
	}

	/* ------------------------------------------------------------ attribution */
	function captureAttribution() {
		var params = new URLSearchParams(window.location.search);
		["utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content"].forEach(function (key) {
			var field = form.querySelector('[name="' + key + '"]');
			if (field) field.value = params.get(key) || "";
		});
		var referrer = form.querySelector('[name="referrer_url"]');
		if (referrer) referrer.value = document.referrer || "";
		var landing = form.querySelector('[name="landing_page"]');
		if (landing) landing.value = window.location.pathname + window.location.search;
	}

	/* ------------------------------------------------- keep what they typed */
	function saveDraft() {
		try {
			var data = {};
			new FormData(form).forEach(function (value, key) {
				if (key !== "website_url") data[key] = value;
			});
			data._cycle = cycle;
			sessionStorage.setItem(STORAGE_KEY, JSON.stringify(data));
		} catch (e) {
			/* A private window without storage is not a reason to break the form. */
		}
	}

	function restoreDraft() {
		try {
			var raw = sessionStorage.getItem(STORAGE_KEY);
			if (!raw) return;
			var data = JSON.parse(raw);
			Object.keys(data).forEach(function (key) {
				if (key === "_cycle") return;
				var field = form.querySelector('[name="' + key + '"]');
				if (!field) return;
				if (field.type === "checkbox") field.checked = !!data[key];
				else if (field.type !== "radio") field.value = data[key];
			});
			if (data.plan_code) {
				var radio = form.querySelector('[name="plan_code"][value="' + data.plan_code + '"]');
				if (radio) radio.checked = true;
			}
			if (data._cycle) cycle = data._cycle;
		} catch (e) {
			/* Ignore a corrupt draft rather than trapping the visitor on a broken form. */
		}
	}

	/* ----------------------------------------------------------------- steps */
	function showStep(target) {
		step = target;
		form.querySelectorAll(".a3s-step").forEach(function (fieldset) {
			var isCurrent = Number(fieldset.dataset.step) === target;
			fieldset.hidden = !isCurrent;
			fieldset.classList.toggle("is-current", isCurrent);
		});
		document.querySelectorAll("#a3s-steps [data-tab]").forEach(function (tab) {
			var index = Number(tab.dataset.tab);
			tab.classList.toggle("is-current", index === target);
			tab.classList.toggle("is-done", index < target);
			tab.setAttribute("aria-selected", index === target ? "true" : "false");
			tab.tabIndex = index === target ? 0 : -1;
		});
		if (target === 4) renderReview();
		window.scrollTo({ top: form.offsetTop - 100, behavior: "smooth" });
		if (window.a3sTrack) window.a3sTrack("signup_step_completed", { step: target - 1 });
	}

	/* A step's fields as Continue checks them. `quiet` only answers, for a tab further on: the
	   step is not on screen, so it neither marks its fields nor takes the focus. */
	function validateStep(target, quiet) {
		var fieldset = form.querySelector('.a3s-step[data-step="' + target + '"]');
		var ok = true;
		fieldset.querySelectorAll("[required]").forEach(function (field) {
			var wrapper = field.closest(".a3s-field");
			var valid = field.type === "checkbox" ? field.checked : field.checkValidity() && field.value.trim();
			if (quiet) {
				ok = ok && !!valid;
				return;
			}
			if (wrapper) {
				wrapper.classList.toggle("a3s-field--error", !valid);
				var existing = wrapper.querySelector(".a3s-field__error");
				if (existing) existing.remove();
				if (!valid) {
					var message = document.createElement("span");
					message.className = "a3s-field__error";
					message.textContent = field.validationMessage || "This is required.";
					wrapper.appendChild(message);
				}
			}
			if (!valid && ok) field.focus();
			ok = ok && valid;
		});
		return ok;
	}

	/* A step can be left forward as its Continue can: not while that is disabled (Enterprise,
	   which is not sold here) nor with a required field missing. */
	function canLeave(target, quiet) {
		var fieldset = form.querySelector('.a3s-step[data-step="' + target + '"]');
		var next = fieldset && fieldset.querySelector("[data-next]");
		if (next && next.disabled) return false;
		return validateStep(target, quiet);
	}

	/* A tab: an earlier step opens at once; a later one when every step before it is complete,
	   else the first that is not opens instead, showing what it is missing. */
	function goToTab(target) {
		if (target <= step) {
			if (target !== step) showStep(target);
			return;
		}
		for (var s = step; s < target; s++) {
			if (!canLeave(s, s !== step)) {
				if (s !== step) showStep(s);
				validateStep(s);
				return;
			}
		}
		saveDraft();
		showStep(target);
	}

	/* --------------------------------------------------------------- pricing */
	function selectedPlan() {
		var checked = form.querySelector('[name="plan_code"]:checked');
		return checked ? checked.value : null;
	}

	function selectedCard() {
		var checked = form.querySelector('[name="plan_code"]:checked');
		return checked ? checked.closest(".a3s-pick") : null;
	}

	function refreshQuote() {
		var plan = selectedPlan();
		var card = selectedCard();
		var isCustom = card && card.dataset.custom === "1";

		document.getElementById("a3s-users").hidden = !!isCustom;
		form.querySelectorAll('[data-next="2"]').forEach(function (btn) {
			btn.disabled = !!isCustom;
		});
		if (isCustom || !plan) {
			renderSummary(null);
			return;
		}

		var users = Number(document.getElementById("a3s-users-input").value || 0);
		var run = ++quoteRun;
		// The server is the single source of truth for price - the form never computes one. Both
		// cycles are asked for: the summary shows the chosen one, and what the other would be.
		var ask = function (which) {
			return call("a3_sola.api.platform.calculate_plan_total",
				{ plan_code: plan, cycle: which, additional_users: users })
				.then(function (response) { return response.message; });
		};
		Promise.all([ask(cycle), ask(cycle === "annual" ? "monthly" : "annual")]).then(function (both) {
			if (run !== quoteRun) return; // a later change has asked again
			quote = both[0];
			other = both[1];
			renderSummary(quote);
			if (step === 4) renderReview();
		}).catch(function (err) {
			if (run !== quoteRun) return;
			quote = other = null;
			renderSummary(null, err && err.message);
		});
	}

	function money(value, currency) {
		try {
			return new Intl.NumberFormat("en-IN", {
				style: "currency", currency: currency || "INR", maximumFractionDigits: 0,
			}).format(value);
		} catch (e) {
			return String(value);
		}
	}

	function per(data) {
		return data.cycle === "annual" ? "year" : "month";
	}

	function line(label, detail, amount, extraClass) {
		return '<div class="a3s-line' + (extraClass ? " " + extraClass : "") + '"><span><strong>' + label +
			"</strong>" + (detail ? "<br><small>" + detail + "</small>" : "") + "</span><span>" + amount + "</span></div>";
	}

	/* The quote as lines: the plan, any additional users, the one-time implementation, then what
	   is due now and what recurs after it. */
	function linesHtml(data) {
		var c = data.currency;
		var html = line(data.plan_name + " plan",
			data.included_users + " users included &middot; billed " + (data.cycle === "annual" ? "yearly" : "monthly"),
			money(data.base_amount, c));
		if (data.additional_users) {
			html += line(data.additional_users + " additional user" + (data.additional_users === 1 ? "" : "s"),
				money(data.additional_user_rate, c) + " &times; " + data.additional_users + " per " + per(data),
				money(data.additional_user_amount, c));
		}
		if (data.implementation_fee_list) {
			html += line("User setup and onboarding",
				data.implementation_fee_waived ? "One-time &middot; waived on annual billing" : "One-time",
				data.implementation_fee_waived
					? "<s>" + money(data.implementation_fee_list, c) + "</s> " + money(0, c)
					: money(data.implementation_fee, c));
		}
		if (data.tax_amount) {
			html += line("GST (" + data.tax_rate + "%)", "", money(data.tax_amount, c));
		}
		html += line("Total due now",
			"Then " + money(data.recurring_total, c) + " a " + per(data) + (data.tax_amount ? ", GST included" : ""),
			money(data.total_amount, c), "a3s-line--total");
		return html;
	}

	/* What the cycle not chosen would come to, so the two can be weighed. */
	function otherText() {
		if (!other || !quote || other.plan_code !== quote.plan_code) return "";
		var c = other.currency;
		var recurring = other.recurring_total;
		if (other.cycle === "annual") {
			// A year on monthly: the first payment (implementation included), then eleven more.
			// Both sides include GST, so the saving is what the customer actually keeps.
			var monthlyYear = quote.total_amount + quote.recurring_total * 11;
			var saving = monthlyYear - other.total_amount;
			return "Annual: " + money(other.total_amount, c) + " now, then " + money(recurring, c) + " a year" +
				(other.implementation_fee_waived ? ", setup and onboarding waived" : "") +
				(saving > 0 ? ". Saves " + money(saving, c) + " over the first year." : ".");
		}
		return "Monthly: " + money(other.total_amount, c) + " now, then " + money(recurring, c) + " a month.";
	}

	function renderSummary(data, error) {
		var lines = document.getElementById("a3s-summary-lines");
		var total = document.getElementById("a3s-summary-total");
		var note = document.getElementById("a3s-summary-note");
		if (!data) {
			var card = selectedCard();
			lines.innerHTML = "";
			total.textContent = "—";
			note.textContent = error || (card && card.dataset.custom === "1"
				? "Enterprise is priced with our team." : "Choose a plan to see what it costs.");
			return;
		}
		lines.innerHTML = linesHtml(data);
		total.textContent = money(data.total_amount, data.currency);
		note.textContent = data.total_users + " users in all. " + otherText();
	}

	function renderReview() {
		var target = document.getElementById("a3s-review-lines");
		target.innerHTML = quote ? linesHtml(quote) : "<p>Choose a plan to see your order.</p>";
	}

	/* ----------------------------------------------------------------- wiring */
	var tabList = document.getElementById("a3s-steps");
	if (tabList) {
		tabList.addEventListener("keydown", function (e) {
			var moves = { ArrowLeft: -1, ArrowRight: 1, Home: -step + 1, End: 4 - step };
			if (!(e.key in moves) || !e.target.closest("[data-tab]")) return;
			e.preventDefault();
			goToTab(Math.min(4, Math.max(1, step + moves[e.key])));
			var current = tabList.querySelector('[data-tab="' + step + '"]');
			if (current) current.focus();
		});
	}

	form.addEventListener("click", function (e) {
		var tab = e.target.closest("[data-tab]");
		if (tab) {
			goToTab(Number(tab.dataset.tab));
			return;
		}
		var next = e.target.closest("[data-next]");
		if (next && !next.disabled) {
			if (validateStep(step)) {
				saveDraft();
				showStep(Number(next.dataset.next));
			}
			return;
		}
		var prev = e.target.closest("[data-prev]");
		if (prev) {
			showStep(Number(prev.dataset.prev));
			return;
		}
		var cycleBtn = e.target.closest("[data-cycle]");
		if (cycleBtn) {
			cycle = cycleBtn.dataset.cycle;
			form.querySelector('[name="billing_cycle"]').value = cycle;
			form.querySelectorAll("[data-cycle]").forEach(function (btn) {
				var active = btn.dataset.cycle === cycle;
				btn.setAttribute("aria-pressed", active ? "true" : "false");
				btn.classList.toggle("is-active", active);
			});
			form.querySelectorAll("[data-price-monthly]").forEach(function (el) {
				el.textContent = cycle === "annual" ? el.dataset.priceAnnual : el.dataset.priceMonthly;
			});
			form.querySelectorAll("[data-suffix]").forEach(function (el) {
				el.textContent = cycle === "annual" ? "/year" : "/month";
			});
			refreshQuote();
			return;
		}
		var stepper = e.target.closest("[data-users]");
		if (stepper) {
			var input = document.getElementById("a3s-users-input");
			var card = selectedCard();
			var max = card ? Number(card.dataset.maxUsers || 0) : 0;
			var included = card ? Number(card.dataset.includedUsers || 0) : 0;
			var value = Math.max(0, Number(input.value || 0) + Number(stepper.dataset.users));
			if (max && included + value > max) value = max - included;
			input.value = value;
			refreshQuote();
		}
	});

	form.addEventListener("change", function (e) {
		if (e.target.name === "plan_code") {
			refreshQuote();
			if (window.a3sTrack) window.a3sTrack("plan_selected", { plan: e.target.value, source: "signup" });
		}
		saveDraft();
	});

	document.getElementById("a3s-users-input").addEventListener("input", refreshQuote);

	form.addEventListener("submit", function (e) {
		e.preventDefault();
		if (!validateStep(4)) return;

		var status = form.querySelector(".a3s-form__status");
		var button = form.querySelector('button[type="submit"]');
		var payload = {};
		new FormData(form).forEach(function (value, key) { payload[key] = value; });
		payload.accepted_terms = form.querySelector("#accepted_terms").checked ? 1 : 0;
		payload.marketing_consent = form.querySelector("#marketing_consent").checked ? 1 : 0;
		payload.billing_cycle = cycle === "annual" ? "Annual" : "Monthly";

		button.disabled = true;
		status.className = "a3s-form__status";
		status.textContent = "Creating your account…";

		call("a3_sola.api.signup.submit_signup", { payload: payload })
			.then(function (response) {
				var result = response.message || {};
				try { sessionStorage.removeItem(STORAGE_KEY); } catch (err) {}
				// The server always says where next; the fallback stays under this page's own base.
				window.location.href = result.next ||
					window.location.pathname.replace(/\/get-started.*$/, "/get-started/check-email");
			})
			.catch(function (err) {
				button.disabled = false;
				status.className = "a3s-form__status is-error";
				status.textContent = (err && err.message) ||
					"We could not complete that. Please check your details and try again.";
			});
	});

	captureAttribution();
	restoreDraft();
	form.querySelectorAll("[data-cycle]").forEach(function (btn) {
		var active = btn.dataset.cycle === cycle;
		btn.setAttribute("aria-pressed", active ? "true" : "false");
		btn.classList.toggle("is-active", active);
	});
	if (cycle === "annual") {
		form.querySelectorAll("[data-price-monthly]").forEach(function (el) {
			el.textContent = el.dataset.priceAnnual;
		});
		form.querySelectorAll("[data-suffix]").forEach(function (el) { el.textContent = "/year"; });
	}
	showStep(1);
	refreshQuote();
})();
