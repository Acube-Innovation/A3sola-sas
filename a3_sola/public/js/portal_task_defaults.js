/* Copyright (c) 2026, Acube Innovations and contributors
 * For license information, please see license.txt
 *
 * Administration > Task Assignees (www/a3solaportal/task-assignees, api/task_defaults): each
 * task's default position, person, when it starts and its SLA days. A changed row is marked; Save posts the rows
 * and reloads. Find filters the rows by name or code. Assign to (person) offers only the people
 * who hold the row's position (everyone when it has none).
 */
(function () {
	"use strict";

	var body = document.querySelector("[data-taskdef-rows]");
	if (!body) return;
	var save = document.querySelector("[data-taskdef-save]");
	var status = document.querySelector("[data-taskdef-status]");
	var find = document.querySelector("[data-taskdef-find]");
	var count = document.querySelector("[data-taskdef-count]");
	var total = document.querySelector("[data-taskdef-total]");
	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : "";
	var rows = Array.prototype.slice.call(body.querySelectorAll("tr[data-row]"));
	var holdersEl = document.querySelector("[data-taskdef-positions]");
	var holders = {};
	try { holders = JSON.parse(holdersEl ? holdersEl.textContent : "{}") || {}; } catch (err) { holders = {}; }
	var firstPick = body.querySelector('[data-field="default_user"]');
	// Every person once, in the page's order: [value, label].
	var everyone = firstPick ? Array.prototype.slice.call(firstPick.options, 1).map(function (o) { return [o.value, o.text]; }) : [];

	/* Fill a row's person list with those who hold its position. `keep` keeps a saved person
	 * who no longer holds it, marked, so a row is not changed just by opening the page. */
	function fillPeople(tr, keep) {
		var position = tr.querySelector('[data-field="default_assignee"]').value;
		var pick = tr.querySelector('[data-field="default_user"]');
		var current = pick.value;
		var allowed = position && holders[position] ? holders[position] : null;
		var list = allowed ? everyone.filter(function (p) { return allowed.indexOf(p[0]) !== -1; }) : everyone;
		var keepCurrent = current && list.every(function (p) { return p[0] !== current; }) && keep;
		while (pick.options.length > 1) pick.remove(1);
		pick.options[0].text = allowed && !list.length ? "By position (no " + position + " yet)" : "By position";
		list.forEach(function (p) { pick.add(new Option(p[1], p[0])); });
		if (keepCurrent) {
			var label = (everyone.filter(function (p) { return p[0] === current; })[0] || [current, current])[1];
			pick.add(new Option(label + " (not a " + position + ")", current));
		}
		pick.value = list.some(function (p) { return p[0] === current; }) || keepCurrent ? current : "";
	}
	rows.forEach(function (tr) { fillPeople(tr, true); });

	function valuesOf(tr) {
		var v = { name: tr.dataset.row };
		Array.prototype.forEach.call(tr.querySelectorAll("[data-field]"), function (el) { v[el.dataset.field] = el.value; });
		v.sla_days = String(parseInt(v.sla_days, 10) || 0);
		return v;
	}
	var saved = {};
	rows.forEach(function (tr) { saved[tr.dataset.row] = JSON.stringify(valuesOf(tr)); });

	function setStatus(text, tone) {
		status.textContent = text || "";
		status.dataset.tone = tone || "";
		status.hidden = !text;
	}
	function changedRows() {
		return rows.filter(function (tr) { return JSON.stringify(valuesOf(tr)) !== saved[tr.dataset.row]; });
	}
	function refresh() {
		var changed = changedRows();
		rows.forEach(function (tr) { tr.classList.toggle("is-changed", changed.indexOf(tr) !== -1); });
		save.disabled = !changed.length;
		if (total) {
			var sum = rows.reduce(function (s, tr) { return s + (parseInt(valuesOf(tr).sla_days, 10) || 0); }, 0);
			var span = plannedDays();
			total.textContent = span + " days";
			total.title = "Adding every task's days would give " + sum + "; tasks that start together count once.";
		}
		var shown = rows.filter(function (tr) { return !tr.hidden; }).length;
		if (count) count.textContent = (shown === rows.length ? rows.length + " tasks" : shown + " of " + rows.length + " tasks") +
			(changed.length ? " · " + changed.length + " changed" : "");
	}

	/* The planned project length, laid out as a project's plan is (api/stages.plan_dates), with
	 * the payments on time: "In order" tasks one after another from day 0; first-payment tasks
	 * all from day 0; 50% payment tasks all from the end of the longest first-payment task; a
	 * task after another from that task's end. The latest end is the length. */
	function plannedDays() {
		var byCode = {}, ends = {}, cursor = 0, firstEnd = 0;
		var list = rows.map(function (tr) {
			var v = valuesOf(tr);
			var r = { code: tr.dataset.code, trigger: v.start_trigger || "", after: v.start_after_task || "", sla: parseInt(v.sla_days, 10) || 0 };
			byCode[r.code] = r;
			return r;
		});
		function isFirst(t) { return t.indexOf("First payment") === 0; }
		list.forEach(function (r) {
			if (isFirst(r.trigger)) { ends[r.code] = r.sla; firstEnd = Math.max(firstEnd, r.sla); }
			else if (r.trigger !== "50% payment" && !(r.trigger === "After another task" && r.after)) { cursor += r.sla; ends[r.code] = cursor; }
		});
		function end(r, seen) {
			if (r.code in ends) return ends[r.code];
			var begin = firstEnd;
			if (r.trigger === "After another task") {
				var prior = byCode[r.after];
				if (prior && !seen[prior.code]) { seen[r.code] = 1; begin = end(prior, seen); }
			}
			return (ends[r.code] = begin + r.sla);
		}
		return list.reduce(function (m, r) { return Math.max(m, end(r, {})); }, 0);
	}

	body.addEventListener("change", function (e) {
		if (e.target.dataset.field === "default_assignee") fillPeople(e.target.closest("tr"), false);
		if (e.target.dataset.field === "start_trigger") {
			var after = e.target.closest("td").querySelector(".a3s-taskdef__after");
			after.hidden = e.target.value !== "After another task";
			if (!after.hidden) after.querySelector("select").focus();
		}
		setStatus("");
		refresh();
	});
	body.addEventListener("input", function (e) { if (e.target.dataset.field === "sla_days") refresh(); });
	if (find) find.addEventListener("input", function () {
		var q = find.value.trim().toLowerCase();
		rows.forEach(function (tr) { tr.hidden = !!q && tr.dataset.find.indexOf(q) === -1; });
		refresh();
	});
	window.addEventListener("beforeunload", function (e) {
		if (changedRows().length) { e.preventDefault(); e.returnValue = ""; }
	});

	save.addEventListener("click", function () {
		var changed = changedRows();
		var bad = changed.filter(function (tr) {
			var n = parseInt(tr.querySelector('[data-field="sla_days"]').value, 10);
			return isNaN(n) || n < 0 || n > 365;
		});
		if (bad.length) {
			setStatus("SLA days must be a whole number from 0 to 365.", "error");
			bad[0].querySelector('[data-field="sla_days"]').focus();
			return;
		}
		var orphan = changed.filter(function (tr) {
			return tr.querySelector('[data-field="start_trigger"]').value === "After another task" &&
				!tr.querySelector('[data-field="start_after_task"]').value;
		});
		if (orphan.length) {
			setStatus("Choose the task it starts after.", "error");
			orphan[0].querySelector('[data-field="start_after_task"]').focus();
			return;
		}
		save.disabled = true;
		setStatus("Saving…");
		var form = new FormData();
		form.append("rows", JSON.stringify(changed.map(valuesOf)));
		fetch("/api/method/a3_sola.api.task_defaults.save", { method: "POST", credentials: "same-origin", body: form,
			headers: { "X-Frappe-CSRF-Token": csrf, Accept: "application/json" } })
			.then(function (r) {
				return r.json().catch(function () { return {}; }).then(function (data) {
					if (!r.ok) {
						var msg = "";
						try { msg = JSON.parse(JSON.parse(data._server_messages || "[]")[0] || "{}").message || ""; } catch (err) { /* none */ }
						throw new Error(r.status === 403 ? "Only an administrator can change task assignees." : (msg || "That did not save. Try again."));
					}
					return data.message || {};
				});
			})
			.then(function (res) {
				rows.forEach(function (tr) { saved[tr.dataset.row] = JSON.stringify(valuesOf(tr)); });
				setStatus("Saved " + (res.changed || 0) + " task" + (res.changed === 1 ? "" : "s") + ". New projects take them from now on.", "ok");
				refresh();
			})
			.catch(function (err) { setStatus(err.message, "error"); refresh(); });
	});

	refresh();
})();
