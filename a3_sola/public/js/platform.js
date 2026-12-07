/* Copyright (c) 2026, Acube Innovations and contributors
 * For license information, please see license.txt
 *
 * a3 sola public site behaviour. Vanilla, no dependencies, no CDN.
 * Everything here degrades: with JS off the page still reads and every link still works.
 */
(function () {
	"use strict";

	var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

	/* ------------------------------------------------------------ analytics */
	function track(event, payload) {
		window.dataLayer = window.dataLayer || [];
		window.dataLayer.push(Object.assign({ event: event }, payload || {}));
	}
	window.a3sTrack = track;

	/* ------------------------------------------------------------ server calls */
	/* The public pages' frappe.call. Resolves with Frappe's response ({message: ...});
	   rejects with an Error carrying the server's own message, as text. */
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

	window.a3sCall = function (method, args) {
		var token = window.frappe && window.frappe.csrf_token;
		return fetch("/api/method/" + method, {
			method: "POST",
			credentials: "same-origin",
			headers: {
				"Content-Type": "application/json",
				"Accept": "application/json",
				"X-Frappe-CSRF-Token": token && token !== "None" ? token : "",
			},
			body: JSON.stringify(args || {}),
		}).then(function (response) {
			return response.json().catch(function () { return {}; }).then(function (data) {
				if (response.ok && !data.exc_type) return data;
				throw new Error(serverMessage(data) || "Something went wrong. Please try again.");
			});
		});
	};

	/* --------------------------------------------------------- sticky header */
	function stickyHeader() {
		var header = document.getElementById("a3s-header");
		if (!header) return;
		var apply = function () {
			header.classList.toggle("is-scrolled", window.scrollY > 40);
		};
		apply();
		window.addEventListener("scroll", apply, { passive: true });
	}

	/* -------------------------------------------------------------- mobile nav */
	function mobileNav() {
		var burger = document.getElementById("a3s-burger");
		var panel = document.getElementById("a3s-mobile-nav");
		var backdrop = document.getElementById("a3s-backdrop");
		if (!burger || !panel) return;

		var lastFocused = null;

		function focusable() {
			return panel.querySelectorAll("a[href], button:not([disabled])");
		}

		function open() {
			lastFocused = document.activeElement;
			panel.hidden = false;
			if (backdrop) backdrop.hidden = false;
			// Next frame, so the transition actually runs from the closed position.
			requestAnimationFrame(function () {
				panel.classList.add("is-open");
				if (backdrop) backdrop.classList.add("is-open");
			});
			burger.setAttribute("aria-expanded", "true");
			burger.setAttribute("aria-label", "Close menu");
			document.body.style.overflow = "hidden";
			var first = focusable()[0];
			if (first) first.focus();
		}

		function close() {
			panel.classList.remove("is-open");
			if (backdrop) backdrop.classList.remove("is-open");
			burger.setAttribute("aria-expanded", "false");
			burger.setAttribute("aria-label", "Open menu");
			document.body.style.overflow = "";
			window.setTimeout(function () {
				panel.hidden = true;
				if (backdrop) backdrop.hidden = true;
			}, reduceMotion ? 0 : 250);
			if (lastFocused) lastFocused.focus();
		}

		burger.addEventListener("click", function () {
			if (burger.getAttribute("aria-expanded") === "true") close();
			else open();
		});
		if (backdrop) backdrop.addEventListener("click", close);
		panel.addEventListener("click", function (e) {
			if (e.target.tagName === "A") close();
		});

		document.addEventListener("keydown", function (e) {
			if (burger.getAttribute("aria-expanded") !== "true") return;
			if (e.key === "Escape") {
				close();
				return;
			}
			// Trap focus: a menu you can tab out of behind a backdrop is a trap of its own.
			if (e.key !== "Tab") return;
			var items = focusable();
			if (!items.length) return;
			var first = items[0];
			var last = items[items.length - 1];
			if (e.shiftKey && document.activeElement === first) {
				e.preventDefault();
				last.focus();
			} else if (!e.shiftKey && document.activeElement === last) {
				e.preventDefault();
				first.focus();
			}
		});
	}

	/* ------------------------------------------------------------ scroll reveal */
	function reveal() {
		var items = document.querySelectorAll(".a3s-reveal");
		if (!items.length) return;
		if (reduceMotion || !("IntersectionObserver" in window)) {
			items.forEach(function (el) { el.classList.add("is-visible"); });
			return;
		}
		var observer = new IntersectionObserver(function (entries) {
			entries.forEach(function (entry) {
				if (!entry.isIntersecting) return;
				entry.target.classList.add("is-visible");
				observer.unobserve(entry.target);
			});
		}, { rootMargin: "0px 0px -10% 0px", threshold: 0.05 });
		items.forEach(function (el) { observer.observe(el); });
	}

	/* ---------------------------------------------------------- anchor scrolling */
	function anchors() {
		var header = document.getElementById("a3s-header");
		document.addEventListener("click", function (e) {
			var link = e.target.closest('a[href^="#"]');
			if (!link) return;
			var id = link.getAttribute("href").slice(1);
			if (!id) return;
			var target = document.getElementById(id);
			if (!target) return;
			e.preventDefault();
			var offset = (header ? header.offsetHeight : 0) + 16;
			var top = target.getBoundingClientRect().top + window.scrollY - offset;
			window.scrollTo({ top: top, behavior: reduceMotion ? "auto" : "smooth" });
			history.replaceState(null, "", "#" + id);
		});
	}

	/* ------------------------------------------------------------- pricing cycle */
	function pricingToggle() {
		var toggles = document.querySelectorAll("[data-cycle-toggle]");
		if (!toggles.length) return;

		function apply(cycle) {
			document.querySelectorAll("[data-cycle-toggle] button").forEach(function (btn) {
				var active = btn.dataset.cycle === cycle;
				btn.classList.toggle("is-active", active);
				btn.setAttribute("aria-pressed", active ? "true" : "false");
			});
			// Prices, sub-lines and the comparison table all switch together.
			document.querySelectorAll("[data-price-monthly]").forEach(function (el) {
				el.textContent = cycle === "annual"
					? el.dataset.priceAnnual
					: el.dataset.priceMonthly;
			});
			document.querySelectorAll("[data-suffix]").forEach(function (el) {
				el.textContent = cycle === "annual" ? "/year" : "/month";
			});
			document.querySelectorAll("[data-subline-monthly]").forEach(function (el) {
				el.textContent = cycle === "annual"
					? el.dataset.sublineAnnual
					: el.dataset.sublineMonthly;
			});
			document.querySelectorAll("[data-impl-monthly]").forEach(function (el) {
				el.textContent = cycle === "annual"
					? el.dataset.implAnnual
					: el.dataset.implMonthly;
			});
			// Every CTA carries the selected cycle through to the signup form. Only the query
			// changes: the path stays as the server wrote it, under the site's base (/a3sola).
			document.querySelectorAll("a[data-cta-plan]").forEach(function (link) {
				var url = new URL(link.getAttribute("href"), window.location.href);
				url.searchParams.set("package", link.dataset.ctaPlan);
				url.searchParams.set("cycle", cycle);
				link.href = url.pathname + url.search;
			});
			document.documentElement.setAttribute("data-billing-cycle", cycle);
			track("pricing_toggle", { cycle: cycle });
		}

		toggles.forEach(function (group) {
			group.addEventListener("click", function (e) {
				var btn = e.target.closest("button[data-cycle]");
				if (btn) apply(btn.dataset.cycle);
			});
		});

		var params = new URLSearchParams(window.location.search);
		apply(params.get("cycle") === "annual" ? "annual" : "monthly");
	}

	/* --------------------------------------------------------------- accordion */
	function accordion() {
		document.querySelectorAll("[data-accordion] button").forEach(function (btn) {
			btn.addEventListener("click", function () {
				var expanded = btn.getAttribute("aria-expanded") === "true";
				btn.setAttribute("aria-expanded", expanded ? "false" : "true");
				var panel = document.getElementById(btn.getAttribute("aria-controls"));
				if (panel) panel.hidden = expanded;
			});
		});
	}

	/* ------------------------------------------------------- declared analytics */
	function declaredEvents() {
		document.querySelectorAll("[data-analytics]").forEach(function (el) {
			el.addEventListener("click", function () {
				track(el.dataset.analytics, {
					source: el.dataset.analyticsSource || null,
					plan: el.dataset.ctaPlan || null
				});
			});
		});
	}

	/* ------------------------------------------------------------ demo form */
	/* The "Request a demo" form on the homepage. Answers from the AI-assisted demo
	 * (ai_demo.js) arrive through sessionStorage and fill the form in. */
	function demoForm() {
		var form = document.getElementById("a3s-demo-form");
		if (!form) return;
		var status = form.querySelector(".a3s-form__status");
		var button = form.querySelector('button[type="submit"]');
		var planCode = "";

		try {
			var handed = JSON.parse(sessionStorage.getItem("a3s-ai-demo") || "null");
			if (handed) {
				var volume = form.querySelector('[name="approximate_monthly_installations"]');
				if (volume && handed.volume) volume.value = handed.volume;
				var message = form.querySelector('[name="message"]');
				if (message && handed.message && !message.value) message.value = handed.message;
				planCode = handed.plan_code || "";
			}
		} catch (e) { /* no storage, or a stale value: the form still works */ }

		function setStatus(text, tone) {
			if (!status) return;
			status.textContent = text || "";
			status.classList.toggle("is-error", tone === "error");
			status.classList.toggle("is-success", tone === "ok");
		}

		form.addEventListener("submit", function (e) {
			e.preventDefault();
			var missing = Array.prototype.filter.call(form.querySelectorAll("[required]"), function (el) {
				return !String(el.value || "").trim();
			});
			if (missing.length) {
				setStatus("Please fill in " + missing.map(function (el) {
					var label = form.querySelector('label[for="' + el.id + '"]');
					return label ? label.textContent.replace("*", "").trim().toLowerCase() : el.name;
				}).join(", ") + ".", "error");
				missing[0].focus();
				return;
			}
			var payload = {};
			new FormData(form).forEach(function (value, key) { payload[key] = value; });
			payload.plan_code = planCode;
			payload.source = planCode ? "ai-demo" : "website";
			payload.landing_page = window.location.href;
			payload.referrer_url = document.referrer;
			new URLSearchParams(window.location.search).forEach(function (value, key) {
				if (/^utm_/.test(key)) payload[key] = value;
			});

			button.disabled = true;
			setStatus("Sending…");
			window.a3sCall("a3_sola.api.signup.submit_demo_request", { payload: payload }).then(function (data) {
				var out = data.message || {};
				try { sessionStorage.removeItem("a3s-ai-demo"); } catch (err) { /* ignore */ }
				if (out.next) { window.location.href = out.next; return; }
				form.reset();
				setStatus(out.message || "Thanks - we will be in touch shortly.", "ok");
				button.disabled = false;
			}).catch(function (err) {
				setStatus(err.message || "That did not go through. Try again.", "error");
				button.disabled = false;
			});
		});
	}

	function init() {
		stickyHeader();
		mobileNav();
		reveal();
		anchors();
		pricingToggle();
		accordion();
		declaredEvents();
		demoForm();
	}

	if (document.readyState === "loading") {
		document.addEventListener("DOMContentLoaded", init);
	} else {
		init();
	}
})();
