# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""How long KSEB holds a job's Form 1 and Form 2, and the daily warning before either lapses.

Form 1 is valid for a month from the day the section's feasibility report is issued (the FRM1
task's "Feasibility Received On"): Form 2 must be in before then. Until that date is entered
Form 1 has no countdown. Form 2 is valid for six
months from the day it is submitted (its FRM2 task completed): Form 3 must be in before then.
A form that lapses has to be filed again, so the job is warned every day from a set number of
days before - 20 for Form 1, 30 for Form 2, both in A3 Sola Settings - until the next form
is in.

The dates live on the installation (form2_due_on, form3_due_on), recomputed whenever a form
task moves and again each morning. The warning reaches people three ways: a to-do in My work
and an email for the next form's people and the project manager (`daily_alerts`), a banner on
the job and its form tasks (`banners`), and the dashboard's "Forms expiring" card for sales
co-ordinators, project managers and dealers (`expiring`).
"""

import frappe
from frappe import _
from frappe.utils import add_months, cint, formatdate, getdate, today

from a3_sola.api.settings import get_int

#: One entry per form whose validity is watched, in the order the job meets them.
FORMS = (
	frappe._dict(
		key="form1", label="Form 1", next_label="Form 2", next_code="FRM2", field="form2_due_on",
		months="form1_validity_months", default_months=1, alert="form1_alert_days", default_alert=20,
		# A to-do's text starts with this; My work opens the next form's task from it.
		todo="Form 1 validity:",
	),
	frappe._dict(
		key="form2", label="Form 2", next_label="Form 3", next_code="KFORMS", field="form3_due_on",
		months="form2_validity_months", default_months=6, alert="form2_alert_days", default_alert=30,
		todo="Form 2 validity:",
	),
)
#: The task codes whose pages carry the banner: the forms themselves and their fees.
FORM_TASKS = ("FRM1", "F1PAY", "FRM2", "F2PAY", "KFORMS")
#: Who sees the dashboard card: sales co-ordinators, project managers and dealers, and the
#: managers above them. A dealer sees only his own jobs (api/partner_scope).
CARD_ROLES = ("Solar Sales Coordinator", "Solar Project Manager", "Solar Dealer", "Solar CRM Manager", "System Manager")
#: Fewer days left than this, or lapsed, and the warning is red rather than amber.
URGENT_DAYS = 7
OPEN = ["not in", ["Closed", "Cancelled"]]


def months_of(form):
	return get_int(form.months) or form.default_months


def alert_days(form):
	return get_int(form.alert) or form.default_alert


def task_for_todo(text):
	"""The task a validity to-do belongs to, by its text: Form 2's for Form 1's warning."""
	for form in FORMS:
		if (text or "").startswith(form.todo):
			return form.next_code
	return None


# ------------------------------------------------------------------ the dates
def _row(installation, code):
	return frappe.db.get_value(
		"Installation Stage Log",
		{"parent": installation, "parenttype": "Solar Installation", "stage_code": code},
		["status", "actual_completion_date", "assigned_to"], as_dict=True,
	)


def _done(row):
	return bool(row and row.status in ("Completed", "Skipped"))


def form1_starts_on(installation):
	"""The day Form 1's month starts: the date of the section's feasibility report, as the
	FRM1 task records it, or None while it has not come."""
	received = frappe.get_all(
		"Installation Task",
		filters={"solar_installation": installation, "task_code": "FRM1", "docstatus": ["<", 2],
			"feasibility_received_on": ["is", "set"]},
		pluck="feasibility_received_on", order_by="feasibility_received_on desc", limit=1,
	)
	return getdate(received[0]) if received else None


def form2_submitted_on(installation):
	row = _row(installation, "FRM2")
	return getdate(row.actual_completion_date) if _done(row) and row.actual_completion_date else None


def due_dates(installation):
	"""{field: date or None}: when each form lapses, from the day it was submitted."""
	starts = {"form1": form1_starts_on(installation), "form2": form2_submitted_on(installation)}
	return {form.field: add_months(starts[form.key], months_of(form)) if starts[form.key] else None for form in FORMS}


def refresh(installation, *_args):
	"""Write the job's lapse dates where they have changed. Safe to call from any hook."""
	name = installation if isinstance(installation, str) else installation.name
	if not name or not frappe.db.exists("Solar Installation", name):
		return
	current = frappe.db.get_value("Solar Installation", name, [f.field for f in FORMS], as_dict=True) or {}
	for field, due in due_dates(name).items():
		if (getdate(current.get(field)) if current.get(field) else None) != due:
			frappe.db.set_value("Solar Installation", name, field, due, update_modified=False)


def refresh_from_task(doc, method=None):
	"""Installation Task on_update: the Form 1 task's feasibility date moves Form 1's lapse date."""
	if doc.get("task_code") == "FRM1" and doc.get("solar_installation"):
		refresh(doc.solar_installation)


# ------------------------------------------------------------------ the warnings
def status(installation):
	"""The job's forms still running: [{form, next, due, days, urgent, alerting, text}]."""
	values = frappe.db.get_value("Solar Installation", installation, [f.field for f in FORMS], as_dict=True) or {}
	out = []
	for form in FORMS:
		due = values.get(form.field)
		if not due or _done(_row(installation, form.next_code)):
			continue
		days = (getdate(due) - getdate(today())).days
		out.append(frappe._dict(
			form=form, label=form.label, next=form.next_label, next_code=form.next_code,
			due=getdate(due), days=days, urgent=days <= URGENT_DAYS,
			alerting=days <= alert_days(form), text=describe(form, due, days),
		))
	return out


def describe(form, due, days):
	"""'Form 1 expires in 20 days, on 12-12-2026. Submit Form 2 before then.'"""
	when = formatdate(due)
	if days > 1:
		head = _("{0} expires in {1} days, on {2}.").format(form.label, days, when)
	elif days == 1:
		head = _("{0} expires tomorrow, {1}.").format(form.label, when)
	elif days == 0:
		head = _("{0} expires today, {1}.").format(form.label, when)
	else:
		head = _("{0} expired {1} day(s) ago, on {2}.").format(form.label, -days, when)
	tail = _("Submit {0} before then.").format(form.next_label) if days >= 0 else _(
		"It may have to be submitted again before {0}.").format(form.next_label)
	return f"{head} {tail}"


def banners(installation, task_code=None):
	"""The banner lines for a job's page, or for one of its form tasks' pages. A task page
	shows only its own form's line; any other task's page shows none."""
	if not installation:
		return []
	if task_code and task_code not in FORM_TASKS:
		return []
	rows = status(installation)
	if task_code:
		mine = {"FRM1": "form1", "F1PAY": "form1", "FRM2": "form1", "F2PAY": "form2", "KFORMS": "form2"}[task_code]
		rows = [r for r in rows if r.form.key == mine]
	return [{"text": r.text, "tone": "danger" if r.urgent else ("warn" if r.alerting else "info")} for r in rows]


def may_see_card(user=None):
	return bool(set(frappe.get_roles(user or frappe.session.user)) & set(CARD_ROLES))


def expiring(user=None, limit=20):
	"""The dashboard card: the user's jobs with a form inside its warning window or lapsed,
	soonest first. Jobs are read with the user's own permissions: his company's, and a
	dealer's own only."""
	from a3_sola.api import partner_scope

	user = user or frappe.session.user
	if not may_see_card(user):
		return None
	horizon = max(alert_days(f) for f in FORMS)
	edge = frappe.utils.add_days(today(), horizon)
	jobs = frappe.get_list(
		"Solar Installation",
		filters={"docstatus": 1, "status": OPEN},
		or_filters=[[f.field, "<=", edge] for f in FORMS],
		fields=["name", "consumer_name"], limit_page_length=200,
	)
	out = []
	for job in jobs:
		for row in status(job.name):
			if row.alerting:
				url = "/a3solaportal/projects/{0}".format(frappe.utils.quote(job.name))
				out.append({
					"installation": job.name, "customer": job.consumer_name or job.name,
					"form": row.label, "next": row.next, "due": row.due, "days": row.days,
					"urgent": row.urgent, "text": row.text,
					"url": url,
					# None for a dealer the task is kept from.
					"next_url": "{0}/tasks/{1}".format(url, row.next_code)
						if partner_scope.may_open_task(job.name, row.next_code, user) else None,
				})
	out.sort(key=lambda r: r["days"])
	return out[:limit]


def daily_alerts():
	"""Each morning: one to-do and one email per job, per form in its warning window, for
	the next form's people and the project manager. Yesterday's to-do is closed, so My work
	holds today's count, not a pile."""
	sent = 0
	for company in frappe.get_all("Company", pluck="name"):
		for job in frappe.get_all(
			"Solar Installation",
			filters={"company": company, "docstatus": 1, "status": OPEN},
			fields=["name", "consumer_name", "project_manager"],
		):
			refresh(job.name)
			for row in status(job.name):
				if row.alerting:
					sent += _alert(job, row)
	frappe.logger("a3_sola").info({"event": "form_validity_alerts", "sent": sent})
	return sent


def _recipients(job, row):
	from a3_sola.api import task_assignees

	inst = frappe.get_doc("Solar Installation", job.name)
	people = list(task_assignees.people(inst, row.next_code))
	stage = _row(job.name, row.next_code)
	people += [stage.assigned_to if stage else None, job.project_manager]
	seen = []
	for user in people:
		if user and user not in seen and user not in ("Administrator", "Guest") \
				and frappe.db.get_value("User", user, "enabled"):
			seen.append(user)
	return seen


def _alert(job, row):
	text = "{0} {1}".format(row.form.todo, row.text)
	# Yesterday's warning gives way to today's.
	for old in frappe.get_all("ToDo", filters={
			"reference_type": "Solar Installation", "reference_name": job.name, "status": "Open",
			"description": ["like", f"{row.form.todo}%"]}, fields=["name", "date"]):
		if old.date and getdate(old.date) == getdate(today()):
			return 0  # already warned today
		frappe.db.set_value("ToDo", old.name, "status", "Closed", update_modified=False)
	people = _recipients(job, row)
	for user in people:
		frappe.get_doc({
			"doctype": "ToDo", "allocated_to": user, "date": today(),
			"priority": "High" if row.urgent else "Medium", "description": text,
			"reference_type": "Solar Installation", "reference_name": job.name,
		}).insert(ignore_permissions=True)
	emails = [frappe.db.get_value("User", u, "email") for u in people]
	emails = [e for e in emails if e]
	if emails:
		subject = _("{0}: {1} expires {2}").format(job.consumer_name or job.name, row.label,
			_("today") if row.days == 0 else (_("in {0} days").format(row.days) if row.days > 0 else _("— lapsed")))
		url = frappe.utils.get_url("/a3solaportal/projects/{0}/tasks/{1}".format(frappe.utils.quote(job.name), row.next_code))
		try:
			frappe.sendmail(
				recipients=emails, subject=subject,
				message="<p>{0}</p><p>{1}: {2}</p><p><a href=\"{3}\">{4}</a></p>".format(
					frappe.utils.escape_html(row.text), _("Job"), frappe.utils.escape_html(job.name),
					url, _("Open the {0} task").format(row.next)),
				reference_doctype="Solar Installation", reference_name=job.name,
			)
		except Exception:
			# The to-do is the record; a mail server down must not stop the other jobs' warnings.
			frappe.log_error(title="a3_sola: form validity email failed")
	return 1 if people else 0
