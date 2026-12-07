/* Set up your product catalogue (www/a3solaportal/catalogue-setup, api/catalogue):
   choose what to start with, watch it being copied, then see what to do next. */
(function () {
	"use strict";

	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : (window.csrf_token || "");

	function serverMessage(body) {
		try {
			var msgs = JSON.parse((body && body._server_messages) || "[]");
			if (msgs.length) return String(JSON.parse(msgs[0]).message || "").replace(/<[^>]*>/g, "");
		} catch (e) { /* fall through */ }
		return (body && body.exception) ? String(body.exception).split(":").slice(1).join(":").trim() : "";
	}

	function call(method, args) {
		return fetch("/api/method/" + method, {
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
		if (!el) return;
		el.textContent = text || "";
		el.dataset.tone = tone || "";
		el.hidden = !text;
	}

	function plural(n, one, many) { return n + " " + (n === 1 ? one : many); }

	var root = document.querySelector("[data-onb]");
	if (!root) return;
	var choose = root.querySelector("[data-onb-choose]");
	var form = root.querySelector("[data-onb-form]");
	var status = root.querySelector("[data-onb-status]");
	var progressPanel = root.querySelector("[data-onb-progress]");
	var donePanel = root.querySelector("[data-onb-done]");
	var KINDS = ["items", "bundles", "boms", "packages"];
	var LABELS = { items: "Items", bundles: "Bundles", boms: "BOMs", packages: "Packages" };
	var NAMES = { items: ["item", "items"], bundles: ["bundle", "bundles"], boms: ["BOM", "BOMs"], packages: ["draft package", "draft packages"] };

	function answers() {
		var out = {};
		KINDS.forEach(function (k) {
			var input = form && form.querySelector('input[name="' + k + '"]');
			out[k] = input && input.checked && !input.disabled ? 1 : 0;
		});
		return out;
	}

	/* The summary beside the choices, kept in step with them. */
	function summarise() {
		if (!form) return;
		var list = form.querySelector("[data-onb-summary]");
		var picked = 0;
		list.innerHTML = "";
		KINDS.forEach(function (k) {
			var input = form.querySelector('input[name="' + k + '"]');
			if (!input || input.disabled) return;
			input.closest(".a3s-onb__choice").classList.toggle("is-picked", input.checked);
			var li = document.createElement("li");
			li.className = input.checked ? "is-on" : "is-off";
			var n = parseInt(input.dataset.count, 10) || 0;
			li.innerHTML = '<span class="a3s-onb__mark" aria-hidden="true"></span>';
			var text = document.createElement("span");
			text.textContent = input.checked ? plural(n, NAMES[k][0], NAMES[k][1]) : "No " + NAMES[k][1];
			li.appendChild(text);
			list.appendChild(li);
			if (input.checked) picked++;
		});
		var submit = form.querySelector("[data-onb-submit] span");
		submit.textContent = picked ? submit.dataset.label || submit.textContent : "Start with an empty catalogue";
	}

	function step(n) {
		root.querySelectorAll("[data-onb-step]").forEach(function (li) {
			var at = parseInt(li.dataset.onbStep, 10);
			li.classList.toggle("is-current", at === n);
			li.classList.toggle("is-done", at < n);
		});
	}

	function showProgress(args) {
		step(2);
		if (choose) choose.hidden = true;
		progressPanel.hidden = false;
		var tasks = progressPanel.querySelector("[data-onb-tasks]");
		tasks.innerHTML = "";
		KINDS.forEach(function (k) {
			if (!args[k]) return;
			var li = document.createElement("li");
			li.dataset.kind = k;
			li.innerHTML = '<span class="a3s-onb__mark" aria-hidden="true"></span><span></span>';
			li.lastChild.textContent = LABELS[k];
			tasks.appendChild(li);
		});
		progressPanel.scrollIntoView({ behavior: "smooth", block: "start" });
	}

	function updateProgress(p) {
		var total = p.total || 0, n = p.done || 0;
		var pct = total ? Math.max(3, Math.round(n * 100 / total)) : 3;
		progressPanel.querySelector("[data-onb-fill]").style.width = pct + "%";
		progressPanel.querySelector(".a3s-progress").setAttribute("aria-valuenow", pct);
		progressPanel.querySelector("[data-onb-count]").textContent = total ? n + " of " + total + " copied" : "Getting ready…";
		var reached = false;
		var rows = progressPanel.querySelectorAll("[data-kind]");
		for (var i = rows.length - 1; i >= 0; i--) {
			var row = rows[i];
			var current = row.dataset.kind === p.step;
			row.classList.toggle("is-current", current && !reached);
			row.classList.toggle("is-done", reached);
			if (current) reached = true;
		}
	}

	function showDone(args, res) {
		res = res || {};
		var have = res.have || {};
		step(3);
		if (choose) choose.hidden = true;
		progressPanel.hidden = true;
		var results = donePanel.querySelector("[data-onb-results]");
		results.innerHTML = "";
		var shown = 0;
		KINDS.forEach(function (k) {
			if (!args[k]) return;
			var tile = document.createElement("div");
			tile.className = "a3s-onb__result";
			var value = document.createElement("strong");
			value.textContent = res[k] ? res[k] : "✓";
			var label = document.createElement("span");
			label.textContent = res[k] ? (res[k] === 1 ? NAMES[k][0] : NAMES[k][1]) + " added"
				: LABELS[k] + " already in your catalogue";
			tile.appendChild(value);
			tile.appendChild(label);
			results.appendChild(tile);
			shown++;
		});
		if (!shown) {
			var p = document.createElement("p");
			p.className = "a3s-onb__panel-text";
			p.textContent = "Your catalogue starts empty. Add your own items, bundles and packages whenever you're ready.";
			results.appendChild(p);
		}
		donePanel.querySelector("[data-onb-next-packages]").hidden = !(args.packages || have.packages);
		donePanel.hidden = false;
		donePanel.scrollIntoView({ behavior: "smooth", block: "start" });
	}

	function fail(message, args) {
		step(1);
		progressPanel.hidden = true;
		if (choose) choose.hidden = false;
		setStatus(status, message, "error");
		root.querySelectorAll("[data-onb-submit], [data-onb-skip]").forEach(function (b) {
			b.disabled = false;
			b.classList.remove("is-busy");
		});
	}

	/* The copying runs in the background: ask how it is going every two seconds. */
	function watch(args) {
		call("a3_sola.api.catalogue.progress").then(function (p) {
			p = p || {};
			if (p.state === "done") return showDone(args, p.result);
			if (p.state === "failed") return fail(p.text || "That did not go through. Try again.", args);
			if (p.state === "running") updateProgress(p);
			setTimeout(function () { watch(args); }, 2000);
		}).catch(function () { setTimeout(function () { watch(args); }, 4000); });
	}

	function start(args, button) {
		setStatus(status, "", "");
		if (button) { button.disabled = true; button.classList.add("is-busy"); }
		var nothing = !KINDS.some(function (k) { return args[k]; });
		call("a3_sola.api.catalogue.apply", args).then(function () {
			/* Skipped: nothing to copy or show, so on to the dashboard. */
			if (nothing) { window.location.href = "/a3solaportal/dashboard"; return; }
			showProgress(args);
			updateProgress({});
			watch(args);
		}).catch(function (err) { fail(err.message, args); });
	}

	if (form) {
		var label = form.querySelector("[data-onb-submit] span");
		label.dataset.label = label.textContent;
		form.addEventListener("change", summarise);
		form.addEventListener("submit", function (e) {
			e.preventDefault();
			start(answers(), form.querySelector("[data-onb-submit]"));
		});
		summarise();
	}
	root.querySelectorAll("[data-onb-skip]").forEach(function (b) {
		b.addEventListener("click", function () {
			start({ items: 0, bundles: 0, boms: 0, packages: 0 }, b);
		});
	});

	/* Came back while it was still copying: pick it up again. */
	if (root.dataset.running === "1") {
		var args = form ? answers() : { items: 0, bundles: 0, boms: 0, packages: 0 };
		showProgress(args);
		watch(args);
	}
})();
