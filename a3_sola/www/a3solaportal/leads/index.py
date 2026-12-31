# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Portal list of Leads, read from ERPNext.

Login required. The rows come from `frappe.get_list`, which applies the same permission
rules the desk does - a user sees exactly the leads they are allowed to, no more. The
search and status filters are applied server-side so the permission boundary is never
widened by the client.
"""

import frappe

from a3_sola.www.a3solaportal import fill_shell, require_login
from a3_sola.www.a3solaportal.collections import initials
from a3_sola.api.leads import lead_route, shown_status, shown_status_filter, shown_status_options, status_slug
from a3_sola.api.outreach import CADENCE_ORDER

#: The follow-up view colours each row by its outreach stage; these are the CSS keys, in the
#: cadence's order: step-1 to step-4, then completed. A stage not in the cadence gets no colour.
STAGE_KEYS = {stage: ("completed" if stage.startswith("Completed") else f"step-{i + 1}")
	for i, stage in enumerate(CADENCE_ORDER)}

no_cache = 1

LIMIT = 100
#: The list's tabs, by whose the lead is: the company's own, or a dealer's (Lead's Dealer).
SCOPES = {"ours": {"a3s_dealer": ["is", "not set"]}, "dealers": {"a3s_dealer": ["is", "set"]}}


def _dealer_options():
	"""The dealers with leads the user may see, by name, each with its number of leads."""
	rows = frappe.get_list("Lead", fields=["a3s_dealer", "count(name) as n"], filters={"a3s_dealer": ["is", "set"]},
		group_by="a3s_dealer", limit_page_length=0)
	names = dict(frappe.get_all("User", filters={"name": ["in", [r.a3s_dealer for r in rows]]},
		fields=["name", "full_name"], as_list=True)) if rows else {}
	return sorted(({"value": r.a3s_dealer, "label": names.get(r.a3s_dealer) or r.a3s_dealer, "count": r.n} for r in rows),
		key=lambda d: d["label"].lower())


def _event_options():
	"""The events with leads the user may see, newest first, with how many."""
	rows = frappe.get_list("Lead", fields=["a3s_event", "count(name) as n"], filters={"a3s_event": ["is", "set"]},
		group_by="a3s_event", limit_page_length=0)
	if not rows:
		return []
	names = {e.name: e for e in frappe.get_all("Solar Event", filters={"name": ["in", [r.a3s_event for r in rows]]},
		fields=["name", "event_name", "start_date"])}
	out = [{"value": r.a3s_event, "label": names[r.a3s_event].event_name if r.a3s_event in names else r.a3s_event, "count": r.n,
		"start": str(names[r.a3s_event].start_date or "") if r.a3s_event in names else ""} for r in rows]
	return sorted(out, key=lambda e: e["start"], reverse=True)


def _count(filters, or_filters):
	"""How many leads the user may see under these filters."""
	rows = frappe.get_list("Lead", fields=["count(name) as n"], filters=filters, or_filters=or_filters,
		limit_page_length=0)
	return rows[0].n if rows else 0


def get_context(context):
	require_login("/a3solaportal/leads")
	fill_shell(
		context,
		active_route="/a3solaportal/leads",
		page_title="Leads",
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"}, {"label": "Leads"}],
	)

	q = (frappe.form_dict.get("q") or "").strip()
	status = (frappe.form_dict.get("status") or "").strip()
	# Follow Up ticked: the Assignment column shows the outreach stage and next follow-up.
	followup = (frappe.form_dict.get("followup") or "") == "1"

	# The statuses the Status column shows (api/leads.shown_status).
	context.status_options = shown_status_options()
	status = status if status in context.status_options else ""
	filters = shown_status_filter(status) if status else {}

	or_filters = None
	if q:
		# A single term matched across the fields a person would search by. `like` with
		# the term as a parameter - never interpolated - so the search box cannot inject.
		like = f"%{q}%"
		or_filters = [
			["lead_name", "like", like],
			["company_name", "like", like],
			["email_id", "like", like],
			["mobile_no", "like", like],
			["name", "like", like],
		]

	# Whose leads: all, the company's own, or the dealers' - so staff can see and help with a
	# dealer's leads, whose work is the dealer's first. A dealer sees only his own, so no tabs.
	from a3_sola.api.partner_scope import is_partner

	has_dealer = frappe.get_meta("Lead").has_field("a3s_dealer")
	context.show_scope = bool(has_dealer and not is_partner())
	scope = (frappe.form_dict.get("scope") or "").strip()
	scope = scope if context.show_scope and scope in SCOPES else ""
	context.scope = scope
	if context.show_scope:
		context.scope_counts = {key: _count({**filters, **cond}, or_filters) for key, cond in SCOPES.items()}
		context.scope_counts[""] = _count(filters, or_filters)
		filters.update(SCOPES.get(scope, {}))
	# Dealer leads, narrowed to one dealer: those with leads the user may see, by name, with how many.
	context.dealer_options, context.dealer_filter = [], ""
	if scope == "dealers":
		context.dealer_options = _dealer_options()
		dealer = (frappe.form_dict.get("dealer") or "").strip()
		if any(d["value"] == dealer for d in context.dealer_options):
			context.dealer_filter = dealer
			filters["a3s_dealer"] = dealer

	# One event's registrations (Solar Event): from the event page, or chosen here.
	context.event_options = _event_options()
	event = (frappe.form_dict.get("event") or "").strip()
	context.event_filter = event if any(e["value"] == event for e in context.event_options) else ""
	if context.event_filter:
		filters["a3s_event"] = context.event_filter

	# The follow-up view's legend filters by stage: one click shows that stage's leads only.
	# The counts on the legend are taken before the stage is applied, so each shows how many
	# leads it would list; a stage not in the cadence is ignored.
	context.stage_filter = ""
	context.stage_legend = []
	if followup:
		stage = (frappe.form_dict.get("stage") or "").strip()
		context.stage_filter = stage if stage in STAGE_KEYS else ""
		context.stage_legend = [{"label": label, "key": key, "count": _count({**filters, "outreach_stage": label}, or_filters)}
			for label, key in STAGE_KEYS.items()]
		if context.stage_filter:
			filters["outreach_stage"] = context.stage_filter

	leads = lead_rows(filters, or_filters)

	context.leads = leads
	context.total = len(leads)
	context.limit = LIMIT
	context.q = q
	context.status_filter = status
	context.followup_view = followup
	# A list runs the full width of the page.
	context.main_wide = True
	# Leads from a Google Sheet (api/lead_import): added, or updated, as the person may.
	context.can_import = bool(frappe.has_permission("Lead", "create") or frappe.has_permission("Lead", "write"))
	context.can_import_add = bool(frappe.has_permission("Lead", "create"))
	context.can_import_update = bool(frappe.has_permission("Lead", "write"))
	if context.can_import:
		from a3_sola.api.lead_import import campaign_choices, may_save_sheet, saved_sheets

		# The campaign the imported leads go in: one there is, or a new one.
		context.import_campaigns = campaign_choices()
		context.can_make_campaign = bool(frappe.has_permission("Campaign", "create"))
		# The sheets leads come in on (A3 Sola Settings), each read with one click; kept by who may.
		context.lead_sheets = saved_sheets()
		context.can_save_sheet = may_save_sheet()
	return context


def lead_rows(filters=None, or_filters=None, limit=LIMIT):
	"""Leads as the list shows them, one dict per row: name, place, contact, status, solar
	details, who raised it and who it now sits with. Read with `frappe.get_list`, so the
	caller's own permissions decide which leads come back. The project page shows its lead
	as one of these rows, through the same template the list uses."""
	# The solar columns are custom fields; ask only for the ones this site has installed
	# so the list still renders on a site where the fixtures have not run yet.
	meta = frappe.get_meta("Lead")
	extra = [f for f in ("city", "state", "subsidy_scheme", "approx_capacity_kw", "outreach_stage", "next_followup_date",
		"followup_status", "a3s_dealer", "solar_lead_status", "a3s_callback_at") if meta.has_field(f)]

	leads = frappe.get_list(
		"Lead",
		fields=[
			"name", "lead_name", "company_name", "image",
			"email_id", "mobile_no", "status", "creation", "owner", "a3s_created_at_event",
		] + extra,
		filters=filters,
		or_filters=or_filters,
		order_by="creation desc",
		limit_page_length=limit,
	)
	# Subsidy Scheme is a link to a series-named record; the person wants the scheme's
	# name, not its id, so resolve every scheme on the page in one query.
	scheme_ids = {l.get("subsidy_scheme") for l in leads if l.get("subsidy_scheme")}
	scheme_names = {}
	if scheme_ids:
		scheme_names = dict(
			frappe.get_all("Subsidy Scheme", filters={"name": ["in", list(scheme_ids)]},
			               fields=["name", "scheme_name"], as_list=True)
		)

	for lead in leads:
		lead["display"] = lead.get("lead_name") or lead.get("company_name") or lead["name"]
		lead["initials"] = initials(lead["display"])
		lead["route"] = lead_route(lead["name"])
		lead["shown_status"] = shown_status(lead)
		lead["status_slug"] = status_slug(lead["shown_status"])
		# "City, State" under the name; "Scheme, 3 kW" above the status. Either half may
		# be missing, so each line is joined from whatever is present.
		lead["place"] = [p for p in (lead.get("city"), lead.get("state")) if p]
		size = frappe.utils.flt(lead.get("approx_capacity_kw"))
		lead["size_kw"] = "{0:g} kW".format(size) if size else ""
		scheme = lead.get("subsidy_scheme")
		lead["scheme_name"] = scheme_names.get(scheme) or scheme or ""
		lead["solar"] = [p for p in (lead["scheme_name"], lead["size_kw"]) if p]
		lead["created"] = frappe.utils.format_date(lead.get("creation"), "medium")
		# The follow-up view: where the lead is on the cadence, and when it is next followed up.
		lead["next_followup"] = frappe.utils.format_date(lead.get("next_followup_date"), "medium") if lead.get("next_followup_date") else ""
		if lead.get("a3s_callback_at"):
			lead["next_followup"] = frappe.utils.format_datetime(lead["a3s_callback_at"], "d MMM, h:mm a")
		lead["followup_due"] = lead.get("followup_status") == "FOLLOW UP DUE"
		lead["stage_key"] = STAGE_KEYS.get(lead.get("outreach_stage") or "", "")

	_add_assignment(leads)
	# A dealer's lead names its dealer, so staff see whose it is first.
	dealers = {l.get("a3s_dealer") for l in leads if l.get("a3s_dealer")}
	dealer_names = dict(frappe.get_all("User", filters={"name": ["in", list(dealers)]}, fields=["name", "full_name"],
		as_list=True)) if dealers else {}
	for lead in leads:
		lead["dealer_name"] = dealer_names.get(lead.get("a3s_dealer")) or lead.get("a3s_dealer") or ""
	return leads


def _add_assignment(leads):
	"""Who raised each lead and who it now sits with.

	Both halves in one column, because the question a person asks of a list is "whose is
	this and how long has it been waiting" - which is two facts, not two columns. The
	names and the assignments are fetched once for the whole page rather than per row.
	"""
	if not leads:
		return

	owners = {l.get("owner") for l in leads if l.get("owner")}
	names = dict(
		frappe.get_all("User", filters={"name": ("in", list(owners))},
		               fields=["name", "full_name"], as_list=True)
	) if owners else {}

	# The newest open assignment per lead, in one query rather than one per row.
	todos = frappe.get_all(
		"ToDo",
		filters={"reference_type": "Lead", "reference_name": ("in", [l["name"] for l in leads]),
		         "status": ("!=", "Cancelled")},
		fields=["name", "reference_name", "allocated_to", "description", "creation"],
		order_by="creation asc",
		limit_page_length=0,
		ignore_permissions=True,
	)
	latest = {}
	for row in todos:
		latest[row.reference_name] = row  # ascending, so the last one written wins
	assignee_ids = {r.allocated_to for r in latest.values() if r.allocated_to}
	if assignee_ids:
		names.update(dict(
			frappe.get_all("User", filters={"name": ("in", list(assignee_ids))},
			               fields=["name", "full_name"], as_list=True)
		))

	# A lead an event's QR registration made was created by the event, not its lead owner.
	events = {l.get("a3s_created_at_event") for l in leads if l.get("a3s_created_at_event")}
	event_names = dict(frappe.get_all("Solar Event", filters={"name": ("in", list(events))},
		fields=["name", "event_name"], as_list=True)) if events else {}

	today = frappe.utils.today()
	for lead in leads:
		event = lead.get("a3s_created_at_event")
		lead["created_by"] = (event_names.get(event) or event) if event else \
			names.get(lead.get("owner")) or lead.get("owner") or "—"
		days = frappe.utils.date_diff(today, lead.get("creation"))
		lead["age_days"] = max(frappe.utils.cint(days), 0)
		row = latest.get(lead["name"])
		if row:
			lead["assigned_to"] = names.get(row.allocated_to) or row.allocated_to or ""
			lead["assigned_on"] = frappe.utils.format_date(row.creation, "medium")
			lead["assigned_for"] = frappe.utils.strip_html(row.description or "").strip()
			lead["assigned_todo"] = row.name
		else:
			lead["assigned_to"] = ""
			lead["assigned_todo"] = ""
