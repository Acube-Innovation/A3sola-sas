# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The installation task engine's foundations, and the extension points Projects registers against.

Tasks are configured, not coded. One Installation Stage Template, shared by every company, lists the
tasks; a task that does not apply to a given job is created as Skipped with its reason
recorded - never omitted, because an auditor asking why there is no inspectorate certificate
needs to see the answer on the record.

This module builds and recomputes. Transitions - completing, skipping, blocking, linking a
task to the document that carries it out - live in `a3_sola.api.tasks`.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, date_diff, flt, getdate, today

from a3_sola.api.settings import get_value

MANAGER_ROLES = ("Solar Operations Manager", "System Manager")
EXTERNAL_OWNERS = ("DISCOM", "Inspectorate", "Bank", "Government", "Contractor")
DONE = ("Completed", "Skipped")


# --------------------------------------------------------------- template resolution
def resolve_template(scheme=None, system_type=None, consumer_category=None, company=None):
	"""The task template: one, shared by every company.

	The parameters stay for the callers that pass them. Order: the shared active default
	(no company); else the template Settings names, if it is live and shared or the
	company's; else the company's own active default; else the only active one.
	"""
	shared = frappe.db.get_value("Installation Stage Template", {"is_shared": 1, "is_active": 1}, "name")
	if shared:
		return shared

	preferred = get_value("default_stage_template")
	if preferred:
		live = frappe.db.get_value(
			"Installation Stage Template", preferred, ["is_active", "company"], as_dict=True
		)
		if live and live.is_active and (not live.company or not company or live.company == company):
			return preferred

	filters = {"is_active": 1}
	if company:
		filters["company"] = ["in", [company, ""]]
	default = frappe.get_all(
		"Installation Stage Template", filters={**filters, "is_default": 1}, pluck="name", limit=1
	)
	if default:
		return default[0]

	active = frappe.get_all(
		"Installation Stage Template", filters=filters, pluck="name", order_by="creation asc"
	)
	if not active:
		frappe.throw(
			_("No active Installation Stage Template for {0}. A project cannot be executed without its tasks.").format(
				company or _("this site")
			),
			title=_("Task Template Missing"),
		)
	return active[0]


def stage_applies(row, context):
	"""Does this template row apply to this job?

	Returns (applies, reason). The reason is recorded on skipped stages.
	"""
	rule = row.applicability or "Always"
	if rule == "Always":
		return True, None
	if rule == "Financed Sales Only":
		return bool(context.get("is_financed")), _("Self-funded sale")
	if rule == "Self-Funded Only":
		return not context.get("is_financed"), _("Financed sale")
	if rule == "Subsidised Only":
		return bool(context.get("subsidy_scheme")), _("No subsidy scheme on this project")
	if rule == "Non-Subsidised Only":
		return not context.get("subsidy_scheme"), _("Subsidised project")
	if rule == "Above Capacity Threshold":
		threshold = flt(row.applicability_threshold_kw)
		applies = flt(context.get("capacity_kw")) > threshold
		return applies, _("Capacity {0} kW is at or below the {1} kW threshold").format(
			flt(context.get("capacity_kw")), threshold
		)
	if rule == "Net Meter From DISCOM Only":
		return context.get("net_meter_mode") == "Availed from DISCOM on Rental", _("Net meter purchased by the customer")
	if rule == "Net Meter Purchased Only":
		return context.get("net_meter_mode") not in ("Availed from DISCOM on Rental", "Not Installed"), _(
			"Net meter availed from the DISCOM, or not installed")
	return True, None


def reapply_applicability(installation):
	"""Re-check each task's rule after the job changed (a loan taken or dropped).

	Only tasks not yet started move: a Pending task that no longer applies is Skipped with
	the rule's reason, and a task the rule had skipped comes back Pending. A task skipped
	by hand (another reason), or started, blocked or completed, is left as it is. Returns
	[(task name, "Skipped" | "Pending", reason)] for what changed.
	"""
	if not installation.stage_template or not frappe.db.exists("Installation Stage Template", installation.stage_template):
		return []
	template = frappe.get_cached_doc("Installation Stage Template", installation.stage_template)
	rules = {row.stage_code: row for row in template.stages}
	context = {
		"is_financed": installation.is_financed,
		"subsidy_scheme": installation.subsidy_scheme,
		"capacity_kw": installation.capacity_kw,
		"net_meter_mode": installation.net_meter_mode,
	}
	changed = []
	for row in installation.stages:
		rule = rules.get(row.stage_code)
		if not rule or (rule.applicability or "Always") == "Always":
			continue
		applies, reason = stage_applies(rule, context)
		if not applies and row.status == "Pending":
			row.status, row.skip_reason = "Skipped", reason
			changed.append((row.stage_name, "Skipped", reason))
		elif applies and row.status == "Skipped" and row.skip_reason == reason:
			# Skipped by this rule (a rule names its reason whether or not it applies), not
			# by hand: it applies again.
			row.status, row.skip_reason = "Pending", None
			changed.append((row.stage_name, "Pending", None))
	return changed


def build_stages(installation):
	"""Populate the task rows and the document register from the resolved template.

	Register rows are created for every task, skipped ones included: a skipped task can be
	un-skipped later, and its expected documents should already be waiting for it.
	"""
	template = frappe.get_cached_doc("Installation Stage Template", installation.stage_template)
	context = {
		"is_financed": installation.is_financed,
		"subsidy_scheme": installation.subsidy_scheme,
		"capacity_kw": installation.capacity_kw,
		"net_meter_mode": installation.net_meter_mode,
	}

	installation.set("stages", [])
	installation.set("documents", [])

	rows = sorted(template.stages, key=lambda r: (r.display_order or 0, r.idx))
	for row in rows:
		applies, reason = stage_applies(row, context)
		installation.append(
			"stages",
			{
				"stage_code": row.stage_code,
				"stage_name": row.stage_name,
				"activity_scope": row.activity_scope,
				"owner_type": row.owner_type,
				"responsible_role": row.responsible_role,
				"task_doctype": row.task_doctype,
				"sla_days": row.sla_days,
				"is_mandatory": row.is_mandatory,
				"due_anchor_task": row.due_anchor_task,
				"due_anchor_days": row.due_anchor_days,
				"status": "Pending" if applies else "Skipped",
				"skip_reason": None if applies else reason,
			},
		)
		# The shared template names no checklist; the job's company has its own.
		checklist = row.document_checklist_template or frappe.db.get_value(
			"Document Checklist Template",
			{"stage_code": row.stage_code, "company": installation.company},
			"name",
		)
		if checklist:
			_append_checklist(installation, row.stage_code, checklist)

	plan_dates(installation)
	return installation


#: Task fields that belong to the job, which a person may set on any task row.
TASK_JOB_FIELDS = (
	"status", "assigned_to", "due_date", "actual_start_date", "actual_completion_date",
	"external_reference", "blocked_reason", "remarks",
)
#: What a task added by hand is described by - on a template task these come from the template.
TASK_OWN_FIELDS = ("stage_code", "stage_name", "activity_scope", "owner_type", "responsible_role", "sla_days", "is_mandatory")


def apply_entered_tasks(installation, entered):
	"""Fold tasks typed on the portal's create page into the rows the template just built.

	A template task keeps the template's definition and takes only the job's own fields
	(status, assignee, dates, references); a task added by hand is appended after them.
	The plan is then laid again, so the added tasks take their place in it.
	"""
	by_code = {row.stage_code: row for row in installation.stages}
	for values in entered:
		code = (values.get("stage_code") or "").strip()
		if values.get("__template"):
			row = by_code.get(code)
			if row:
				for field in TASK_JOB_FIELDS:
					if field in values:
						row.set(field, values.get(field) or None)
			continue
		if not code or not values.get("stage_name"):
			frappe.throw(_("Each added task needs a code and a name."), title=_("Task Incomplete"))
		if code in by_code:
			frappe.throw(_("Task code {0} is already used on this project.").format(code), title=_("Duplicate Task"))
		row = installation.append("stages", {
			field: values.get(field) or None for field in TASK_OWN_FIELDS + TASK_JOB_FIELDS
		})
		row.status = row.status or "Pending"
		by_code[code] = row
	plan_dates(installation)


#: Task fields the template owns. A template edit reaches every job's task rows on its next save.
TEMPLATE_ROW_FIELDS = ("stage_name", "activity_scope", "sla_days")


def sync_from_template(installation):
	"""Refresh the template-owned fields of each task row from the job's template.

	Status, assignment, documents and dates belong to the job and are never touched.
	"""
	if installation.stage_template and frappe.db.exists("Installation Stage Template", installation.stage_template):
		template = frappe.get_cached_doc("Installation Stage Template", installation.stage_template)
		by_code = {row.stage_code: row for row in template.stages}
		for row in installation.stages:
			source = by_code.get(row.stage_code)
			if not source:
				continue
			for field in TEMPLATE_ROW_FIELDS:
				if row.get(field) != source.get(field):
					row.set(field, source.get(field))
	for row in installation.stages:
		sla = sla_for(installation, row)
		if sla != int(row.sla_days or 0) and row.status not in DONE and row.actual_start_date:
			# A started task whose SLA changes (Meter Source set to KSEB) is due by the new one.
			row.due_date = add_days(getdate(row.actual_start_date), sla)
		row.sla_days = sla


def sla_for(installation, row):
	"""The task's SLA on this job: the template's, but Meter Purchase takes longer when its
	meter is bought from KSEB - its task's Meter Source (seed_stages.MTR_SLA)."""
	from a3_sola.setup.seed_stages import MTR_SLA

	if row.stage_code == "MTR" and row.task_doctype == "Installation Task" and row.task_document:
		source = frappe.db.get_value("Installation Task", row.task_document, "meter_source")
		if source in MTR_SLA:
			return MTR_SLA[source]
	return int(row.sla_days or 0)


# ------------------------------------------------------------------ when tasks start
#: A task's Starts When on the template (Installation Stage Template Detail.start_trigger).
IN_ORDER = "In order from the project start"
FIRST_PAYMENT = "First payment"
FIRST_OR_ORDER = "First payment, or with the order if self-funded"
HALF_PAYMENT = "50% payment"
AFTER_TASK = "After another task"


def default_trigger(code):
	"""(trigger, after-task code) a task starts by when its template row names none: the
	app's own rule (seed_stages)."""
	from a3_sola.setup.seed_stages import (
		NEXT_AFTER_FORM1, NEXT_AT_HALF, START_AT_HALF, START_ON_ADVANCE, WITH_ORDER_IF_SELF_FUNDED,
	)

	if code in WITH_ORDER_IF_SELF_FUNDED:
		return FIRST_OR_ORDER, None
	if code in START_ON_ADVANCE:
		return FIRST_PAYMENT, None
	if code in START_AT_HALF:
		return HALF_PAYMENT, None
	if code in NEXT_AT_HALF:
		return AFTER_TASK, NEXT_AT_HALF[code][0]
	if code in NEXT_AFTER_FORM1:
		return AFTER_TASK, NEXT_AFTER_FORM1[code][0]
	return IN_ORDER, None


def start_rules(installation):
	"""When the job's tasks start, from its template's Starts When (else default_trigger):
	{"advance": codes started by the first payment, "early": those of them a self-funded job
	starts with the order, "half": codes started at 50% payment, "next": {code: (after,)}}.
	A task on the job but not on the template keeps the app's own rule."""
	template = installation.get("stage_template") if not isinstance(installation, str) else \
		frappe.db.get_value("Solar Installation", installation, "stage_template")
	rows = {}
	if template and frappe.db.exists("Installation Stage Template", template):
		rows = {r.stage_code: r for r in frappe.get_cached_doc("Installation Stage Template", template).stages}
	codes = set(rows)
	if not isinstance(installation, str):
		codes |= {r.stage_code for r in installation.get("stages") or []}
	rules = {"advance": set(), "early": set(), "half": set(), "next": {}}
	for code in codes:
		row = rows.get(code)
		trigger, after = (row.get("start_trigger"), (row.get("start_after_task") or "").strip()) if row else (None, None)
		if not trigger or (trigger == AFTER_TASK and not after):
			trigger, after = default_trigger(code)
		if trigger in (FIRST_PAYMENT, FIRST_OR_ORDER):
			rules["advance"].add(code)
			if trigger == FIRST_OR_ORDER:
				rules["early"].add(code)
		elif trigger == HALF_PAYMENT:
			rules["half"].add(code)
		elif trigger == AFTER_TASK:
			rules["next"][code] = (after,)
	return rules


def half_paid_tasks(installation):
	"""The tasks held until 50% of the project value is in: those started at 50% and those
	that follow one of them, however far down the line. A task that follows one not held
	(Form 2 after the Form 1 fee) is not held either."""
	return _held(start_rules(installation))


def _held(rules):
	held, follows = set(rules["half"]), rules["next"]
	grew = True
	while grew:
		grew = False
		for code, before in follows.items():
			if code not in held and any(b in held for b in before):
				held.add(code)
				grew = True
	return held


def plan_dates(installation):
	"""The plan: each task from the day its work starts, taking its SLA days.

	- the order and the advance, end to end from the job's start;
	- the first payment's work (seed_stages.START_ON_ADVANCE) all from the day it came -
	  until then, from the job's start - but on a job the customer pays, Form 1
	  (WITH_ORDER_IF_SELF_FUNDED) from the job's start, as it starts with the order;
	- the half's work (START_AT_HALF) all from the day half was in - until then, from the
	  day the first payment's work is planned to end;
	- a task that follows another (NEXT_AT_HALF, NEXT_AFTER_FORM1) from that task's planned end.

	A skipped task takes no time and carries no dates. Actual progress moves the plan only
	through those two payment dates; the Due column follows the real start.
	"""
	rules = start_rules(installation)
	START_ON_ADVANCE, START_AT_HALF, NEXT_AT_HALF = rules["advance"], rules["half"], rules["next"]

	start = getdate(installation.get("execution_start_date") or installation.order_date or today())
	early = () if cint(installation.get("is_financed")) else rules["early"]
	rows = [r for r in installation.stages]
	for row in rows:
		if row.status == "Skipped":
			row.planned_start_date = row.planned_date = None

	def lay(row, begin):
		row.planned_start_date = begin
		row.planned_date = add_days(begin, int(row.sla_days or 0))
		return row.planned_date

	live = [r for r in rows if r.status != "Skipped"]
	cursor = start
	for row in live:
		if row.stage_code not in START_ON_ADVANCE and row.stage_code not in START_AT_HALF and row.stage_code not in NEXT_AT_HALF:
			cursor = lay(row, cursor)
	advance = getdate(installation.get("advance_received_on")) if installation.get("advance_received_on") else start
	ends = [lay(r, start if r.stage_code in early else advance) for r in live if r.stage_code in START_ON_ADVANCE]
	half = getdate(installation.get("half_paid_on")) if installation.get("half_paid_on") else max(ends + [advance])
	for row in live:
		if row.stage_code in START_AT_HALF:
			lay(row, half)
	by_code = {r.stage_code: r for r in live}
	held = _held(rules)
	# A task that follows another that itself follows one is laid after it: Form 2's fee after Form 2.
	waiting = dict(NEXT_AT_HALF)
	while waiting:
		ready = [c for c, (before,) in waiting.items() if before not in waiting] or list(waiting)
		for code in ready:
			(before,) = waiting.pop(code)
			row, prior = by_code.get(code), by_code.get(before)
			if row:
				lay(row, getdate(prior.planned_date) if prior and prior.planned_date
					else (half if code in held else advance))


def _append_checklist(installation, stage_code, checklist_template):
	template = frappe.get_cached_doc("Document Checklist Template", checklist_template)
	for item in template.items:
		installation.append(
			"documents",
			{
				"stage_code": stage_code,
				"document_name": item.document_name,
				"document_kind": "Expected",
				"is_mandatory": item.is_mandatory,
				"solar_document_template": item.solar_document_template,
			},
		)


# ------------------------------------------------------------------- recomputation
def recompute(installation):
	"""Derive status, focus task, progress, due dates and overdue flags. Never hand-set.

	Tasks are a set, not a sequence, so the "current stage" is a focus, not a position:
	the first blocked task, else the first in progress, else the first still pending.
	"""
	order_date = getdate(installation.order_date or today())
	installation.days_since_order = date_diff(today(), order_date)
	sync_from_template(installation)
	plan_dates(installation)
	by_code = {row.stage_code: row for row in installation.stages}

	breached = False
	completed_mandatory = 0
	total_mandatory = 0
	first_blocked = first_active = first_pending = first_breached = None

	for row in installation.stages:
		if row.is_mandatory and row.status != "Skipped":
			total_mandatory += 1
			if row.status == "Completed":
				completed_mandatory += 1

		if row.status == "In Progress" and row.actual_start_date:
			row.days_in_stage = date_diff(today(), getdate(row.actual_start_date))
		elif row.status == "Completed" and row.actual_start_date and row.actual_completion_date:
			row.days_in_stage = date_diff(getdate(row.actual_completion_date), getdate(row.actual_start_date))
		elif row.status in ("Pending", "Skipped"):
			row.days_in_stage = 0

		_derive_due_date(row, by_code)
		row.is_sla_breached = (
			1
			if row.status in ("In Progress", "Blocked") and row.due_date and getdate(today()) > getdate(row.due_date)
			else 0
		)
		if row.is_sla_breached:
			breached = True
			first_breached = first_breached or row
		if row.status == "Blocked":
			first_blocked = first_blocked or row
		elif row.status == "In Progress":
			first_active = first_active or row
		elif row.status == "Pending":
			first_pending = first_pending or row

	focus = first_blocked or first_active or first_pending
	installation.is_sla_breached = 1 if breached else 0
	installation.current_stage = focus.stage_name if focus else None
	installation.current_stage_owner_type = focus.owner_type if focus else None
	installation.overall_progress_percent = (
		flt(completed_mandatory * 100.0 / total_mandatory, 2) if total_mandatory else 0
	)

	blocking = first_blocked or first_breached
	installation.blocking_party = blocking.owner_type if blocking else None

	installation.status = _derive_status(installation, focus, bool(first_blocked))
	return installation


def _derive_due_date(row, by_code):
	"""When a task is due.

	An anchored task's window starts when its anchor completes - the thirty days for Form 2
	run from the Form 1 fee, not from the order - and that overrides anything else while the
	task is open. Until then it is expected when its anchor is due. Otherwise the SLA runs from the day the task started, and a due date set
	by hand (assignment) is left alone.
	"""
	if row.due_anchor_task and row.status not in DONE:
		anchor = by_code.get(row.due_anchor_task)
		if anchor and anchor.status == "Completed" and anchor.actual_completion_date:
			row.due_date = add_days(getdate(anchor.actual_completion_date), int(row.due_anchor_days or 0))
			return
		# Until the anchor is done, the task is expected when the anchor is due.
		if anchor and anchor.status not in DONE and anchor.due_date:
			row.due_date = add_days(getdate(anchor.due_date), int(row.due_anchor_days or 0))
			return
	if not row.due_date and row.actual_start_date and row.sla_days:
		row.due_date = add_days(getdate(row.actual_start_date), int(row.sla_days))


def _derive_status(installation, focus, blocked):
	if installation.docstatus == 2:
		return "Cancelled"
	if installation.docstatus == 0:
		return "Draft"

	rows = installation.stages
	open_mandatory = [r for r in rows if r.is_mandatory and r.status not in DONE]
	active = [r for r in rows if r.status in ("In Progress", "Blocked")]
	if not open_mandatory and not active:
		return "Closed"
	if blocked:
		return "Blocked"
	if _stage_status(installation, "DBT") == "Completed":
		return "Subsidy Claimed"
	if _stage_status(installation, "COMM") == "Completed":
		return "Commissioned"
	in_progress = [r for r in rows if r.status == "In Progress"]
	# Only when every task being worked on is somebody else's. "Any external" would hide
	# the internal work that is also waiting on this office.
	if in_progress and all(r.owner_type in EXTERNAL_OWNERS for r in in_progress):
		return "Awaiting External"
	return "In Progress"


def _stage_status(installation, stage_code):
	for row in installation.stages:
		if row.stage_code == stage_code:
			return row.status
	return None


def _get_stage(installation, stage_code):
	for row in installation.stages:
		if row.stage_code == stage_code:
			return row
	frappe.throw(_("Stage {0} is not on installation {1}.").format(stage_code, installation.name))


def start_on_advance(installation):
	"""The customer's first payment - any amount - starts the work it pays for, all today
	(start_rules: First payment). Returns the rows started."""
	installation.advance_received_on = installation.get("advance_received_on") or today()
	return _start(installation, start_rules(installation)["advance"])


def start_form1_early(installation):
	"""On a job the customer pays, Form 1 starts with the order, ahead of the advance
	(start_rules: First payment, or with the order if self-funded). Returns the rows started."""
	if cint(installation.get("is_financed")):
		return []
	return _start(installation, start_rules(installation)["early"])


def _start(installation, codes):
	"""Each of `codes` still pending goes In Progress from today, to the person its template
	names, else its position. Its due date follows from the start (recompute). Returns the rows
	started; their assignees get a to-do from `notify_started` once the job is saved."""
	from a3_sola.api import task_assignees

	named, started = task_assignees.template_users(installation), []
	for row in installation.stages:
		if row.stage_code not in codes or row.status != "Pending":
			continue
		row.status = "In Progress"
		row.actual_start_date = today()
		# Due from today (its SLA), or from its anchor - not a date planned before the money came.
		row.due_date = None
		users = task_assignees.default_people(installation, row, named) or task_assignees.people(installation, row.stage_code)
		if users:
			task_assignees.put(installation, row.stage_code, users)
		started.append(row)
	return started


# ------------------------------------------------------------------ half paid
def paid_share(installation):
	"""What share of the project value Accounts has confirmed received, in percent. A job with
	no project value cannot be measured, so it is not held back (100)."""
	from a3_sola.api import billing

	base = flt(installation.get("gross_contract_value"))
	if not base:
		return 100.0
	phases = billing.payment_phases(installation)
	received = phases["received"] if phases else sum(billing._received(installation, c) for c in billing.PHASE_TASKS)
	return flt(flt(received) * 100 / base, 1)


def half_paid_open(installation):
	"""Whether the work held for half payment may go ahead: half is in, or the job is exempt."""
	from a3_sola.setup.seed_stages import HALF_PAID_PERCENT

	return bool(installation.get("half_payment_exempt")) or paid_share(installation) >= HALF_PAID_PERCENT


def half_paid_lock(installation, code):
	"""Why task `code` cannot start yet, or None: it waits for half the project value and has
	not started, and the job is neither half paid nor exempt."""
	from a3_sola.setup.seed_stages import HALF_PAID_PERCENT

	if code not in half_paid_tasks(installation):
		return None
	row = next((r for r in installation.get("stages") or [] if r.stage_code == code), None)
	if row is None or row.status not in ("Pending", "Skipped") or installation.get("half_payment_exempt"):
		return None
	share = paid_share(installation)
	if share >= HALF_PAID_PERCENT:
		return None
	return _("{0} starts once {1}% of the project value is received (now {2}%). An Operations Manager can "
		"exempt this project.").format(row.stage_name, HALF_PAID_PERCENT, "{0:g}".format(share))


def check_half_paid(installation, code):
	"""Refuse to start task `code` while it waits for half payment (half_paid_lock)."""
	if isinstance(installation, str):
		installation = frappe.get_doc("Solar Installation", installation)
	reason = half_paid_lock(installation, code)
	if reason:
		frappe.throw(reason, frappe.ValidationError, title=_("Waiting for 50% Payment"))


def start_at_half(installation):
	"""Half paid, or exempt: all the half's work starts today (start_rules: 50% payment).
	Returns the rows started."""
	installation.half_paid_on = installation.get("half_paid_on") or today()
	return _start(installation, start_rules(installation)["half"])


def start_next(installation, code):
	"""Task `code` is done: each task that follows it starts today - the serials after the
	supplier's invoice, the payment after installation after its work order - if the half is
	in, or it is not held for the half: Form 2 after the Form 1 fee (start_rules: After another
	task). Returns the rows started."""
	rules = start_rules(installation)
	ready = [nxt for nxt, before in rules["next"].items()
		if code in before and all(_done(installation, b) for b in before)]
	if ready and set(ready) & _held(rules) and not half_paid_open(installation):
		ready = [c for c in ready if c not in _held(rules)]
	return _start(installation, ready)


def _done(installation, code):
	row = next((r for r in installation.get("stages") or [] if r.stage_code == code), None)
	return row is not None and row.status in DONE


@frappe.whitelist(methods=["POST"])
def exempt_half_payment(installation, reason=None):
	"""An Operations Manager lets the job's half-payment work go ahead before half is paid,
	saying why. The work starts as it would at half."""
	_require_manager(_("exempt a project from the 50% payment rule"))
	if not (reason or "").strip():
		frappe.throw(_("Say why this project may go ahead before 50% is paid."), frappe.ValidationError)
	inst = frappe.get_doc("Solar Installation", installation)
	inst.check_permission("write")
	if inst.half_payment_exempt:
		return
	inst.half_payment_exempt = 1
	inst.half_payment_exempt_reason = reason.strip()
	inst.half_payment_exempt_by = frappe.session.user
	inst.half_payment_exempt_on = frappe.utils.now_datetime()
	started = start_at_half(inst)
	_save(inst, _("Exempted from the 50% payment rule by {0}: {1}").format(frappe.session.user, reason.strip()))
	notify_started(inst, started)


def notify_started(installation, rows):
	"""A to-do for each started task's people, due when the task is: in their own list."""
	from frappe.desk.form.assign_to import add as assign_add

	from a3_sola.api import task_assignees

	for row in rows:
		for user in task_assignees.people(installation, row.stage_code):
			try:
				assign_add({"assign_to": [user], "doctype": "Solar Installation", "name": installation.name,
					"description": f"[{row.stage_code}] {row.stage_name}", "date": row.due_date})
			except Exception:
				# The to-do is a convenience; the task's row is the record.
				frappe.clear_last_message()


def _require_manager(action):
	if not set(frappe.get_roles()).intersection(MANAGER_ROLES):
		frappe.throw(
			_("Only {0} may {1}.").format(" or ".join(MANAGER_ROLES), action), frappe.PermissionError
		)


def _save(installation, message):
	recompute(installation)
	installation.flags.ignore_validate_update_after_submit = True
	# A stage moving writes its own row: a job short of a field it was submitted without is
	# put right on the job, not by every task on it failing. (A row linked to a document
	# since deleted is let go of before the links are checked - SolarInstallation._validate_links.)
	installation.flags.ignore_mandatory = True
	installation.save(ignore_permissions=True)
	installation.add_comment("Comment", message)


# ================================================================ EXTENSION POINTS
# Implemented by Phase 3 (Solar Projects). Each delegates into `a3_sola.api.*`; none of
# them posts anything by itself, and all postings are gated inside `api.accounting`.
#
# Do NOT scatter TODO comments elsewhere - these five functions are the contract.
#
# Every one is wrapped: a failure in the money layer must never stop an operations user
# from commissioning a plant or recording a fee. It is logged loudly instead.


def _safely(handler, doc, event):
	try:
		return handler(doc)
	except Exception:
		if frappe.flags.in_test:
			# Graceful degradation is for production. A test that silently passes over a
			# broken money layer is worse than no test at all.
			raise
		frappe.log_error(frappe.get_traceback(), f"a3_sola: {event} failed for {doc.name}")
		frappe.msgprint(
			_("{0} was recorded, but the Projects module could not process it. "
			  "The error is logged; operations are unaffected.").format(_(doc.doctype)),
			title=_("Projects Step Failed"),
			indicator="orange",
		)
		return None


def on_commissioning_submitted(doc):
	"""A Commissioning Report was submitted.

	Creates the Project (with the whole solar context), its billing plan, and the five-year
	O&M contract with its visit calendar - then accrues the O&M provision.

	`doc.solar_installation` already carries warranty_start_date, warranty_end_date and the
	performance ratio at commissioning; the package and serial register hang off it.
	"""
	frappe.logger("a3_sola").info({"event": "on_commissioning_submitted", "doc": doc.name})
	from a3_sola.api import om

	return _safely(om.create_project_from_commissioning, doc, "on_commissioning_submitted")


def on_subsidy_claim_submitted(doc):
	"""A Subsidy Claim was submitted.

	Under "Company Funded Gap" this posts the receivable. Under "Customer Claims Directly"
	the company has funded nothing, so NO ENTRY IS REQUIRED and none is made - that absence
	is deliberate.
	"""
	frappe.logger("a3_sola").info({"event": "on_subsidy_claim_submitted", "doc": doc.name})
	from a3_sola.api import accounting

	return _safely(accounting.post_subsidy_receivable, doc, "on_subsidy_claim_submitted")


def on_subsidy_recovery_recorded(doc):
	"""The customer passed their DBT over. Settles the receivable."""
	frappe.logger("a3_sola").info({"event": "on_subsidy_recovery_recorded", "doc": doc.name})
	from a3_sola.api import accounting

	return _safely(accounting.post_subsidy_recovery, doc, "on_subsidy_recovery_recorded")


def on_statutory_fee_recorded(doc):
	"""A statutory fee was paid. Raises the reimbursement receivable where the company paid.

	A fee the customer paid directly posts nothing - it is recorded for reporting only.
	"""
	frappe.logger("a3_sola").info({"event": "on_statutory_fee_recorded", "doc": doc.name})
	from a3_sola.api import accounting

	result = _safely(accounting.post_statutory_receivable, doc, "on_statutory_fee_recorded")
	_sync_statutory_recovery(doc)
	return result


def on_statutory_refund_received(doc):
	"""A registration refund landed. Settles the receivable, or records that it reached the consumer."""
	frappe.logger("a3_sola").info({"event": "on_statutory_refund_received", "doc": doc.name})
	from a3_sola.api import accounting

	result = _safely(accounting.post_statutory_refund, doc, "on_statutory_refund_received")
	_sync_statutory_recovery(doc)
	return result


def _sync_statutory_recovery(payment):
	"""Keep the Projects-side recovery record in step with the Operations-side payment."""
	project = frappe.db.get_value("Solar Installation", payment.solar_installation, "project")
	if not project:
		return None
	try:
		from a3_sola.api import recovery

		return recovery.sync_from_payment(payment, project)
	except Exception:
		frappe.log_error(frappe.get_traceback(), f"a3_sola: statutory recovery sync {payment.name}")
		return None
