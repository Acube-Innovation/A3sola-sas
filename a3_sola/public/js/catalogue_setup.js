/* Set up your product catalogue (www/a3solaportal/catalogue-setup, api/catalogue). */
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
		el.textContent = text || "";
		el.dataset.tone = tone || "";
		el.hidden = !text;
	}

	function plural(n, one, many) { return n + " " + (n === 1 ? one : many); }

	var form = document.querySelector("[data-cs-form]");
	if (!form) return;
	var btn = form.querySelector("[data-cs-submit]");
	var status = form.querySelector("[data-cs-status]");
	var done = document.querySelector("[data-cs-done]");

	function answer(name) {
		var picked = form.querySelector('input[name="' + name + '"]:checked');
		return picked && picked.value === "1" ? 1 : 0;
	}

	function showDone(args, res) {
		res = res || {};
		var have = res.have || {};
		var lines = [];
		if (args.items) {
			lines.push(res.items ? plural(res.items, "item copied into your catalogue", "items copied into your catalogue")
				: "The ready-made items are already in your catalogue");
		}
		if (args.bundles) {
			lines.push(res.bundles ? plural(res.bundles, "bundle copied", "bundles copied")
				: "The ready-made bundles are already in your catalogue");
		}
		if (args.boms) {
			lines.push(res.boms ? plural(res.boms, "BOM copied", "BOMs copied")
				: "The ready-made BOMs are already in your catalogue");
		}
		if (args.packages) {
			lines.push(res.packages ? plural(res.packages, "package added as a draft", "packages added as drafts")
				: "Your " + plural(have.packages || 0, "package is", "packages are") + " already here");
		}
		if (!lines.length) lines.push("Nothing added. Your catalogue starts empty: add your own items from Items.");
		var list = done.querySelector("[data-cs-list]");
		list.innerHTML = "";
		lines.forEach(function (text) {
			var li = document.createElement("li");
			li.textContent = text;
			list.appendChild(li);
		});
		done.querySelector("[data-cs-next]").textContent =
			"Everything is yours to change, and nothing has a price yet. Put in your selling price on each item, and on each package before you make it Active.";
		done.querySelector("[data-cs-packages]").hidden = !args.packages;
		form.hidden = true;
		done.hidden = false;
		done.scrollIntoView({ behavior: "smooth", block: "start" });
	}

	function fail(message) {
		setStatus(status, message, "error");
		btn.disabled = false;
		btn.classList.remove("is-busy");
	}

	/* The copying runs in the background: ask how it is going every two seconds. */
	function watch(args) {
		call("a3_sola.api.catalogue.progress").then(function (p) {
			p = p || {};
			if (p.state === "done") return showDone(args, p.result);
			if (p.state === "failed") return fail(p.text || "That did not go through. Try again.");
			if (p.text) setStatus(status, /…$/.test(p.text) ? p.text : p.text + "…", "");
			setTimeout(function () { watch(args); }, 2000);
		}).catch(function () { setTimeout(function () { watch(args); }, 4000); });
	}

	function busy() {
		btn.disabled = true;
		btn.classList.add("is-busy");
		setStatus(status, "Setting up your catalogue… this can take a few minutes.", "");
	}

	form.addEventListener("submit", function (e) {
		e.preventDefault();
		var args = { items: answer("items"), bundles: answer("bundles"), boms: answer("boms"), packages: answer("packages") };
		busy();
		call("a3_sola.api.catalogue.apply", args).then(function () { watch(args); }).catch(function (err) { fail(err.message); });
	});

	/* Came back while it was still copying: pick it up again. */
	if (form.dataset.running === "1") {
		busy();
		watch({ items: answer("items"), bundles: answer("bundles"), boms: answer("boms"), packages: answer("packages") });
	}
})();
